"""Frozen on-policy calibration and public-state probes, with no extra RNG."""

import hashlib
from typing import Any

import numpy as np


class EvaluationTrace:
    def __init__(self) -> None:
        self.start = True
        self.seen: set[tuple[str, str]] = set()
        self.rows: list[dict[str, Any]] = []
        self.probes: dict[Any, Any] = {}

    def record(self, data: dict[str, Any]) -> None:
        lane = data["lane"]
        frame = data["frame"]
        rnd = lane.env.state.round_index
        stage = "1-6" if rnd <= 6 else "7-12" if rnd <= 12 else "13+"
        key = (frame["decision"], stage)
        if data["model"] is not None:
            if self.start and key not in self.seen:
                self.seen.add(key)
                self.rows.append(
                    dict(
                        decision=key[0],
                        stage=stage,
                        round=rnd,
                        value=float(data["predicted_value"][0]),
                        forced=int(frame["mask"].sum()) == 1,
                    )
                )
            if (
                data["condition"] in ("P0", "P1", "P2")
                and data["mode"] == "sample"
                and int(frame["mask"].sum()) > 1
            ):
                identity = (
                    str(data["scenario"]) + str(len(lane.actions)) + str(frame["decision"])
                ).encode()
                digest = hashlib.sha256(identity).hexdigest()
                cell = self.probes.setdefault(key, {})
                cell[digest] = {
                    k: np.array(frame[k], copy=True) for k in ("entities", "padding", "mask")
                }
                if len(cell) > 32:
                    del cell[max(cell)]

    def finish(self, game: dict[str, Any]) -> dict[str, Any]:
        self.probes = {str(k): v for k, v in self.probes.items()}
        game["critic_calibration"] = self.rows
        game["public_probes"] = self.probes
        return game
