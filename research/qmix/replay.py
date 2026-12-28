"""Offline audit from saved micro actions. No policies, sampling or new seeds."""

from __future__ import annotations

import csv
import gzip
import json
import time
from typing import Any

import psutil
from run import END, OUT, ROOT, G, check, encode, h, once, plans

from puerto_rico.core.replay import state_hash
from puerto_rico.core.scoring import large_building_bonus
from puerto_rico.rl.env import PuertoRicoEnv


class AuditEnv(PuertoRicoEnv):
    """As in r40_game, compute the full hash only at the terminal state."""

    def _metadata(self) -> dict[str, Any]:
        return {}


def audit() -> None:
    dest = ROOT / "reports/evidence/qmix1228"
    total = 0
    with (dest / "games.csv").open(encoding="utf-8-sig", newline="") as stream:
        for i, (p, row) in enumerate(zip(plans(), csv.DictReader(stream), strict=True), 1):
            check(
                psutil.virtual_memory().available >= 4.5 * G and time.time() < END - 10, "resource"
            )
            raw = (OUT / (p["uid"] + ".json.gz")).read_bytes()
            check(h(raw) == row["sha256"] and int(row["seed"]) == p["seed"], "csv hash")
            rec = json.loads(gzip.decompress(raw))
            env = AuditEnv()
            env.reset(seed=p["seed"])
            if env.state is None:
                raise ValueError("reset")
            for a in rec["actions"]:
                env.step(a)
            check(
                env.terminated
                and not env.truncated
                and state_hash(env.state) == rec["terminal"] == row["terminal"],
                p["uid"],
            )
            for j, player in enumerate(env.state.players):
                score = env.final_scores[j]
                chips = player.secret_vp
                bonus = large_building_bonus(player)
                values = [
                    score,
                    chips,
                    score - chips - bonus,
                    bonus,
                    player.doubloons + player.total_goods,
                ]
                check(
                    values
                    == rec["board"][j]
                    == [
                        int(row[f"s{j}_{k}"])
                        for k in ("total", "chips", "buildings", "bonus", "tie_break")
                    ],
                    "score",
                )
                check(row[f"s{j}_player"] == p["seats"][j], "seat")
            total += len(rec["actions"])
            if i % 50 == 0:
                print(i, total, flush=True)
    once(
        dest / "replay.json",
        encode(
            dict(games=i, actions=total, boards=4 * i, csv=h((dest / "games.csv").read_bytes()))
        ),
    )


if __name__ == "__main__":
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    audit()
