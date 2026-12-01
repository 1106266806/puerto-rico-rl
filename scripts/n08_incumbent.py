"""Resolve the already-qualified incumbent for N08's matched supplement."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from experiment_ops.core import Refused, io, within

import n06_role_router_summary as n06_summary
import n07_policy_games as n07
import n07_policy_summary as n07_summary

CORE_SUMMARY_PATH = Path("evidence/n08-ensemble-core-summary.json")
INCUMBENT_SELECTION_PATH = Path("evidence/incumbent-selection.json")
NATIVE_EXIT_PATH = Path("evidence/native-exit.json")
MANIFEST_PATH = Path("evidence/execution-manifest.json")
TABLES = ("T_S", "T_X", "T_E", "T_E6")
SEED_COUNT = 48
SEATS = (0, 1, 2, 3)
CORE_CONTEXTS = len(TABLES) * SEED_COUNT * len(SEATS)
N07_DEV_BLOCKS = len(TABLES) * n07_summary.SEED_COUNT

Roots = tuple[Path, Path]
Document = dict[str, Any]


def _dual(roots: Roots, relative: Path, expected: str | None = None) -> tuple[Document, str]:
    primary, backup = (within(root, relative.as_posix()) for root in roots)
    pair = primary, backup
    if not all(io(path).is_file() for path in pair):
        raise Refused(f"complete mirrored evidence required: {relative}")
    return n07.n05.dual_read(pair, expected)


def _clean_exit(roots: Roots) -> tuple[Document, str]:
    row, fingerprint = _dual(roots, NATIVE_EXIT_PATH)
    if row.get("status") != "PASS" or row.get("survivors") != [] or row.get("unknown") != []:
        raise Refused("retained historical policy requires a clean, observed native exit")
    return row, fingerprint


def _inventory_matches(
    rows: Sequence[Mapping[str, Any]], expected: Mapping[tuple[str, int], int]
) -> bool:
    return (
        len(rows) == len(expected)
        and {(row["table"], row["seed_index"]): row["seed"] for row in rows} == expected
    )


def _load_core(roots: Roots, relative: Path, expected: str | None) -> tuple[Document, str]:
    import n08_ensemble_games as n08
    from n08_ensemble_summary import select_core

    core, core_sha = _dual(roots, relative, expected)
    if core["selection"]["core_candidate"] not in ("Y", "V"):
        raise Refused("N08 historical comparison requires an accepted CORE Y or V")
    if (
        core["protocol"] != n08.PROTOCOL
        or core["games"] != CORE_CONTEXTS * 3
        or core["paired_triplets"] != CORE_CONTEXTS
        or core["table_seed_blocks"] != len(TABLES) * SEED_COUNT
        or core["selection"]["supplement"]["status"] != "pending_frozen_incumbent"
        or core["selection"] != select_core(core["by_table"], core["product_macro"])
        or not _inventory_matches(
            core["inventory"],
            {
                (table, index): n08.schedule(table, index, 0)["seed"]
                for table in TABLES
                for index in range(SEED_COUNT)
            },
        )
    ):
        raise Refused("N08 historical comparison requires the complete registered CORE result")
    manifest, _ = _dual(roots, MANIFEST_PATH, core["execution_manifest_sha256"])
    qualification, _ = _dual(roots, n08.QUALIFICATION_PATH, core["qualification_sha256"])
    if (
        manifest["status"] != "PASS"
        or manifest["protocol"] != core["protocol"]
        or manifest["source_commit"] != core["source_commit"]
        or manifest["checkpoint_sha256"] != core["checkpoint_sha256"]
        or manifest["checkpoint_sha256"]["s0M"] != n07.n03.n02.M_SHA
        or qualification["status"] != "PASS"
        or qualification["source_commit"] != core["source_commit"]
        or qualification["execution_manifest_sha256"] != core["execution_manifest_sha256"]
    ):
        raise Refused("N08 CORE differs from its execution or qualification evidence")
    n08.verify_qualification(
        qualification, n08.Context(manifest, core["execution_manifest_sha256"]), replay=False
    )
    return core, core_sha


def _bind_core_admission(roots: Roots, core: Document, n06: Document, n06_exit_sha: str) -> None:
    import n08_ensemble_games as n08

    admission, _ = _dual(roots, n08.ADMISSION_PATH, core["production_admission_sha256"])
    if (
        admission["status"] != "PASS"
        or admission["protocol"] != core["protocol"]
        or admission["source_commit"] != core["source_commit"]
        or admission["execution_manifest_sha256"] != core["execution_manifest_sha256"]
        or admission["n06_exit_sha256"] != n06_exit_sha
        or admission["n06_source_commit"] != n06["source_commit"]
        or admission["n06_execution_manifest_sha256"] != n06["execution_manifest_sha256"]
    ):
        raise Refused("N08 historical source differs from its formal CORE admission")


def _finished_n06() -> tuple[Document, str, str]:
    historical = n07.n06
    exit_row, exit_sha = _clean_exit(historical.ROOTS)
    summary, summary_sha = _dual(historical.ROOTS, n06_summary.SUMMARY_PATH)
    if (
        summary["protocol"] != historical.PROTOCOL
        or summary["source_commit"] != exit_row["source_commit"]
        or summary["games"] != 3840
        or summary["quartets"] != 960
        or summary["table_seed_blocks"] != 240
        or not _inventory_matches(
            summary["inventory"],
            {
                (table, index): seed
                for table in n06_summary.TABLES
                for index, seed in enumerate(historical.SEEDS)
            },
        )
    ):
        raise Refused("N08 historical comparison requires the complete N06 DEV result")
    qualification, _ = _dual(
        historical.ROOTS, Path("evidence/qualification.json"), summary["qualification_sha256"]
    )
    if (
        qualification["status"] != "PASS"
        or qualification["source_commit"] != summary["source_commit"]
        or qualification["execution_manifest_sha256"] != summary["execution_manifest_sha256"]
    ):
        raise Refused("N06 selection differs from its qualification evidence")
    decision = n06_summary.decide_candidate(summary["by_table"], summary["product_macro"])
    if summary["selection"] != decision:
        raise Refused("N06 selection fails its registered gates")
    return summary, summary_sha, exit_sha


def _finished_n07(
    n06: Document, n06_sha: str, n06_exit_sha: str
) -> tuple[n07.Context, Document, str, str]:
    exit_row, exit_sha = _clean_exit(n07.ROOTS)
    totals = exit_row.get("domain_totals", {})
    train, dev = totals.get("train", {}), totals.get("dev", {})
    n06_candidate = n06["selection"]["selected_candidate"]
    expected_arms = (*n07.DEV_ARMS, "H") if n06_candidate is not None else n07.DEV_ARMS
    expected_games = N07_DEV_BLOCKS * len(SEATS) * len(expected_arms)
    if (
        exit_row.get("phase") != "all"
        or exit_row.get("generations") != 24
        or train.get("complete_double_blocks") != 144
        or train.get("actual_complete_games") != 2880
        or dev.get("complete_double_blocks") != N07_DEV_BLOCKS
        or dev.get("actual_complete_games") != expected_games
    ):
        raise Refused("N08 historical comparison requires full N07 training, DEV and native exit")

    summary, summary_sha = _dual(n07.ROOTS, n07_summary.SUMMARY_PATH)
    if (
        summary["protocol"] != n07.PROTOCOL
        or summary["source_commit"] != exit_row["source_commit"]
        or summary["games"] != expected_games
        or summary["paired_scenes"] != N07_DEV_BLOCKS * len(SEATS)
        or summary["table_seed_blocks"] != N07_DEV_BLOCKS
        or summary["seed_blocks"] != n07_summary.SEED_COUNT
        or tuple(summary["arms"]) != expected_arms
        or summary["H_N06_arm"] != n06_candidate
        or not _inventory_matches(
            summary["inventory"],
            {
                (table, index): seed
                for table in n07_summary.TABLES
                for index, seed in enumerate(n07.DEV_SEEDS)
            },
        )
    ):
        raise Refused("N08 historical comparison requires the complete registered N07 DEV result")
    decision = n07_summary.decide_candidate(
        summary["by_table"], summary["product_macro"], n06_candidate is not None
    )
    if summary["selection"] != decision:
        raise Refused("N07 selection fails its registered gates")

    context = n07.load_context(require_dev=True)
    if context.dev_plan is None or context.centers is None:
        raise Refused("N07 complete selection is missing its frozen DEV inputs")
    if (
        context.execution["source_commit"] != summary["source_commit"]
        or context.execution_manifest_sha256 != summary["execution_manifest_sha256"]
        or context.dev_plan_sha256 != summary["dev_plan_sha256"]
        or context.centers_sha256 != summary["centers_sha256"]
        or {arm: list(theta) for arm, theta in context.centers.items()} != summary["frozen_centers"]
        or context.dev_plan["n06_summary_sha256"] != n06_sha
        or context.dev_plan["n06_exit_sha256"] != n06_exit_sha
        or n07.qualification_digest(context) != summary["qualification_sha256"]
    ):
        raise Refused("N07 DEV summary differs from the frozen model, centers or N06 provenance")
    return context, summary, summary_sha, exit_sha


@dataclass(frozen=True)
class Incumbent:
    """Frozen N08 supplement identity and its fresh per-game N07 ledger factory."""

    selected: str
    _record: Document
    _context: n07.Context

    @property
    def core_summary_sha256(self) -> str:
        return self._record["core_summary_sha256"]

    @property
    def supplement_plan(self) -> Document:
        return deepcopy(self._record["supplement_plan"])

    def binding(self) -> Document:
        """Return the exact record the sole dispatcher can mirror."""
        return deepcopy(self._record)

    def check_scope(self, spec: Mapping[str, Any]) -> None:
        """Bind a supplementary game to its identical production CORE context."""
        import n08_ensemble_games as n08

        if self.selected == "A":
            raise Refused("the original s0M is already present as CORE arm A")
        table, index, seat = (spec[key] for key in ("table", "index", "seat"))
        if (
            table not in TABLES
            or type(index) is not int
            or index not in range(SEED_COUNT)
            or type(seat) is not int
            or seat not in SEATS
            or spec != n08.schedule(table, index, seat)
        ):
            raise Refused("N08 H requires one of the 768 exact CORE seed, table and seat contexts")

    def new_ledger(self) -> n07.Ledger:
        """Use the existing scientific choice implementation with fresh routing state."""
        if self.selected == "A":
            raise Refused("the original s0M is already present as CORE arm A")
        if self.selected == "M":
            assert self._context.centers is not None
            condition = n07.Condition("theta", self._context.centers["M"])
        else:
            condition = n07.Condition("N06", None, self.selected)
        return n07.Ledger(condition, self._context)


def load_incumbent(
    *,
    core_roots: Roots,
    core_summary_relative: Path = CORE_SUMMARY_PATH,
    core_summary_sha256: str | None = None,
) -> Incumbent:
    """Resolve H only from the completed, independently mirrored experiment chain."""
    try:
        core, core_sha = _load_core(core_roots, Path(core_summary_relative), core_summary_sha256)
        n06, n06_sha, n06_exit_sha = _finished_n06()
        _bind_core_admission(core_roots, core, n06, n06_exit_sha)
        context, n07_result, n07_sha, n07_exit_sha = _finished_n07(n06, n06_sha, n06_exit_sha)
        n06_candidate = n06["selection"]["selected_candidate"]
        n07_candidate = n07_result["selection"]["selected_candidate"]
        selected = n06_candidate if n07_candidate == "H" else n07_candidate
        if selected not in ("A", "M", "F", "L"):
            raise Refused("N07 final selection is not a registered incumbent")
        assert context.dev_plan is not None and context.centers is not None
        needs_h = selected != "A"
        record = {
            "schema": 1,
            "status": "PASS",
            "protocol": core["protocol"],
            "source_commit": core["source_commit"],
            "core_candidate": core["selection"]["core_candidate"],
            "core_summary_sha256": core_sha,
            "selected_incumbent": selected,
            "supplement_plan": {
                "status": "registered_matched_h" if needs_h else "reuse_core_a",
                "arm": "H" if needs_h else "A",
                "selected_incumbent": selected,
                "games": CORE_CONTEXTS if needs_h else 0,
                "contexts": CORE_CONTEXTS,
                "seed_count": SEED_COUNT,
                "tables": list(TABLES),
                "focal_seats": list(SEATS),
            },
            "provenance": {
                "n08_execution_manifest_sha256": core["execution_manifest_sha256"],
                "n08_qualification_sha256": core["qualification_sha256"],
                "n08_production_admission_sha256": core["production_admission_sha256"],
                "s0m_checkpoint_sha256": context.execution["s0m_checkpoint_sha256"],
                "n06": {
                    "selected_candidate": n06_candidate,
                    "source_commit": n06["source_commit"],
                    "summary_sha256": n06_sha,
                    "native_exit_sha256": n06_exit_sha,
                    "execution_manifest_sha256": n06["execution_manifest_sha256"],
                    "router_model_sha256": n06["router_model_sha256"],
                    "fixed_selection_sha256": n06["fixed_selection_sha256"],
                    "fit_receipt_sha256": n06["fit_receipt_sha256"],
                    "qualification_sha256": n06["qualification_sha256"],
                },
                "n07": {
                    "selected_candidate": n07_candidate,
                    "source_commit": n07_result["source_commit"],
                    "summary_sha256": n07_sha,
                    "native_exit_sha256": n07_exit_sha,
                    "execution_manifest_sha256": context.execution_manifest_sha256,
                    "dev_plan_sha256": context.dev_plan_sha256,
                    "centers_sha256": context.centers_sha256,
                    "qualification_sha256": n07_result["qualification_sha256"],
                },
                "inference": {
                    "kind": "raw" if selected == "A" else "theta" if selected == "M" else "N06",
                    "theta": list(context.centers["M"]) if selected == "M" else None,
                    "n06_arm": selected if selected in ("F", "L") else None,
                },
            },
        }
    except (KeyError, TypeError, ValueError, OSError) as exc:
        raise Refused("N08 incumbent provenance is incomplete or inconsistent") from exc
    return Incumbent(selected, record, context)


def load_frozen_incumbent(
    *,
    core_roots: Roots,
    core_summary_relative: Path = CORE_SUMMARY_PATH,
    expected_selection_sha256: str | None = None,
) -> tuple[Incumbent, str]:
    """Verify the dispatcher's frozen H declaration before any H game or replay."""
    frozen, fingerprint = _dual(core_roots, INCUMBENT_SELECTION_PATH, expected_selection_sha256)
    incumbent = load_incumbent(
        core_roots=core_roots,
        core_summary_relative=core_summary_relative,
        core_summary_sha256=frozen.get("core_summary_sha256"),
    )
    if incumbent.binding() != frozen:
        raise Refused("N08 frozen supplement differs from its exact CORE, N06 or N07 identity")
    return incumbent, fingerprint
