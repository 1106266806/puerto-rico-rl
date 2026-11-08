"""Instance-local, typed write journal around the unchanged frozen E6 VM."""

from __future__ import annotations

import copy
from contextlib import AbstractContextManager
from types import MethodType

from puerto_rico.rl import expert_pool_p2_state as typed

INTENT = "strcomputer_immediate_choice"
WORLD = {"intbuildings_manned", "intplantations", "intmanned_quarries", "intmanning_player"}
PHASE = {
    "intcomputer_phase",
    "strcomputer_buy_building_priorities",
    "strcomputer_choose_plantation_priorities",
    "strcomputer_manning_priorities",
    "strcomputer_role_priorities",
}
SYNC = {
    "intgovernor",
    "intturn_number",
    "intquarries_left",
    "intcolonists_left",
    "intcolonists_on_ship",
    "intvictory_points",
    "introles",
    "intplantations_free",
    "inttrader_contents",
    "intship_contents",
    "intmoney",
    "intplantation_spaces_left",
    "intmanned_quarries",
    "intplantations",
    "intbuilding_spaces_left",
    "intbuildings",
    "intbuildings_manned",
    "intgoods",
    "intnext_production",
}


class EffectAudit(AbstractContextManager):
    """Instrument only owned persistent refs; aliases retain the same objects."""

    def __init__(self, bot, codec=typed):
        self.bot = bot
        self.codec = codec
        self.engine = bot.policy.engine
        self.runtime = typed._runtime(bot)
        self.journal, self.stack, self.replacements = [], [], []
        self.stage, self.synced = "decision", None

    def write(self, path, before, after):
        name = path[1] if path[0] == "global" else None
        source = self.stack[-1] if self.stack else "adapter"
        if self.stage == "sync" and name in SYNC:
            category = "sync"
        elif source == "computer_phase_update" and name in PHASE:
            category = "phase"
        elif source == "record_next_production" and name == "intnext_production":
            category = "derived"
        elif name == INTENT and source in {
            "strcomputer_selects_role",
            "strcomputer_buys_building",
            "strcomputer_selects_plantation",
        }:
            category = "intent"
        elif name in WORLD and (source == "reallocate_colonists" or source == "adapter"):
            category = "simulation"
        else:
            category = "unknown"
        self.journal.append(
            dict(
                path=path,
                source=source,
                stage=self.stage,
                category=category,
                before=typed._pack(before, self.runtime),
                after=typed._pack(after, self.runtime),
            )
        )
        if category == "unknown":
            raise ValueError(f"UNCLASSIFIED_TEACHER_EFFECT: {source} {path}")

    def _ref(self, ref, path):
        original = type(ref)
        audit = self

        class AuditedRef(original):
            def __setattr__(item, key, value):
                if key == "value":
                    before = item.value
                    super().__setattr__(key, value)
                    audit.write(path, before, item.value)
                else:
                    super().__setattr__(key, value)

        ref.__class__ = AuditedRef
        self.replacements.append((ref, original))

    def _cells(self, cells, prefix):
        original, audit = type(cells), self

        class AuditedCells(original):
            def assign(item, key, kind, value):
                before = item.raw(key)[1] if key in item else None
                super().assign(key, kind, value)
                audit.write((*prefix, key), before, value)

            def __delitem__(item, key):
                raise ValueError("UNCLASSIFIED_TEACHER_EFFECT: cell deletion")

        cells.__class__ = AuditedCells
        self.replacements.append((cells, original))

    def __enter__(self):
        for name, item in self.engine.globals.items():
            if isinstance(item, self.runtime.Array):
                if hasattr(item.data, "assign"):
                    self._cells(item.data, ("global", name))
                else:
                    for index, ref in item.data.items():
                        self._ref(ref, ("global", name, index))
            else:
                self._ref(item, ("global", name))
        self._cells(self.engine.cells, ("cell",))
        self.functions = self.engine.functions

        def wrap(name, function):
            def call(engine, args):
                self.stack.append(name)
                try:
                    return function(engine, args)
                finally:
                    self.stack.pop()

            return call

        self.engine.functions = {k: wrap(k, v) for k, v in self.functions.items()}
        policy = self.bot.policy
        self.had_sync = "synchronize" in policy.__dict__
        self.old_sync = policy.synchronize

        def synchronize(instance, view, actor):
            self.stage = "sync"
            try:
                self.old_sync(view, actor)
            finally:
                self.stage = "decision"
            self.synced = self.codec.capture(self.bot)

        policy.synchronize = MethodType(synchronize, policy)
        return self

    def __exit__(self, *args):
        if args[0] is not None:
            self.bot._e6_effect_failure = dict(
                error=repr(args[1]),
                journal=copy.deepcopy(self.journal),
                synced=copy.deepcopy(self.synced),
                post=self.codec.capture(self.bot),
            )
        self.engine.functions = self.functions
        if self.had_sync:
            self.bot.policy.synchronize = self.old_sync
        else:
            del self.bot.policy.synchronize
        for item, original in reversed(self.replacements):
            item.__class__ = original
        return False


def rejected(pre, synced, post, journal, kind):
    """Reconcile rejection without replaying an E6 call or restoring its RNG."""
    result = copy.deepcopy(post)
    globals_ = result["vm"]["globals"]
    intent = pre["vm"]["globals"][INTENT]
    consumed = kind in {"choose_plantation_or_quarry", "choose_building_or_pass"}
    for row in journal:
        if row["category"] == "intent" and row["after"] == ("str", ""):
            consumed = True
    globals_[INTENT] = copy.deepcopy(intent)
    if consumed:
        globals_[INTENT]["data"] = ("str", "")
    simulated = {r["path"][1] for r in journal if r["category"] == "simulation"}
    if simulated:
        simulated.add("intnext_production")
    for name in simulated:
        globals_[name] = copy.deepcopy(synced["vm"]["globals"][name])
    result["vm"]["queue"] = ("list", [])
    result["queue_decision"] = None
    return result
