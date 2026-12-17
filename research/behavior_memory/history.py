"""Public opportunity ledger v1. Only completed rounds reach the projection."""

from dataclasses import dataclass

from puerto_rico.core.enums import BuildingKind, Good, Role

KINDS = ("role_chosen", "building_built", "goods_produced", "colonists_allocated", "goods_shipped")
LABELS = ("choice", "forced", "skip", "none", "unknown")
VOCAB = tuple(map(str, (*Role, *BuildingKind, *Good)))
WIDTH = len(LABELS) + len(VOCAB) + 2


@dataclass(frozen=True)
class Opportunity:
    round_no: int
    serial: int
    player: int
    kind: str
    # None indicates incomplete public evidence, zero indicates no opportunity.
    alternatives: int | None
    pass_legal: bool = False
    passed: bool = False
    quantities: tuple[tuple[str, int], ...] = ()
    mandatory: bool = False

    def vector(self) -> tuple[int, ...]:
        if self.kind not in KINDS or self.player not in range(4) or self.serial < 0:
            raise ValueError("public key")
        n = self.alternatives
        if n is not None and (type(n) is not int or n < 0):
            raise ValueError("alternatives")
        if self.pass_legal and (not n or self.mandatory or self.kind in (KINDS[0], KINDS[4])):
            raise ValueError("pass not available")
        if self.passed and not self.pass_legal:
            raise ValueError("illegal pass")
        if (not n or self.passed) and self.quantities:
            raise ValueError("absent action")
        if self.mandatory and not n:
            raise ValueError("missing obligation")
        mode = (
            "unknown"
            if n is None
            else "none"
            if not n
            else "forced"
            if n == 1 or self.mandatory or self.kind == KINDS[4]
            else "skip"
            if self.passed
            else "choice"
        )
        v = [0] * WIDTH
        v[LABELS.index(mode)] = 1
        v[-1] = int(self.passed)
        vocab = (Role, BuildingKind, Good, None, Good)[KINDS.index(self.kind)]
        for name, q in self.quantities:
            if type(q) is not int or q <= 0:
                raise ValueError("quantity")
            if vocab is None:
                if name != "workers":
                    raise ValueError("aggregate workers only")
                v[-2] += q
            else:
                vocab(name)
                v[len(LABELS) + VOCAB.index(name)] += q
        return tuple(v)


class History:
    def __init__(self) -> None:
        self.current = 1
        self.pending: dict[int, Opportunity] = {}
        self.rows: tuple[tuple[int, ...], ...] = ()

    def add(self, event: Opportunity) -> None:
        event.vector()
        if event.round_no != self.current or self.pending.get(event.serial, event) != event:
            raise ValueError("stale or conflicting opportunity")
        self.pending[event.serial] = event

    def close(self, expected: int) -> None:
        if expected < 0 or sorted(self.pending) != list(range(expected)):
            raise ValueError("public stream gap")
        frame: list[int] = []
        for seat in range(4):
            for kind in KINDS:
                cells = [
                    e.vector() for e in self.pending.values() if e.player == seat and e.kind == kind
                ]
                frame.extend(
                    map(
                        sum,
                        zip(
                            *(cells or [Opportunity(self.current, 0, seat, kind, None).vector()]),
                            strict=True,
                        ),
                    )
                )
        self.rows = (*self.rows[-1:], tuple(frame))
        self.current += 1
        self.pending.clear()

    def features(self, viewer: int) -> tuple[tuple[int, ...], ...]:
        if viewer not in range(4):
            raise ValueError("viewer")
        stride = len(KINDS) * WIDTH
        return tuple(
            (int(bool(row)), *(row if row else (0,) * stride))
            for original in (*reversed(self.rows), *([()] * (2 - len(self.rows))))
            for i in range(4)
            for k in [((viewer + i) % 4) * stride]
            for row in [original[k : k + stride]]
        )
