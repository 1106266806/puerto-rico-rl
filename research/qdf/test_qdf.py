"""No game dispatch. Exercise the full design with synthetic four-way ties and tiebreaks."""

import csv
import tempfile
from pathlib import Path

from common import check, schedule
from statistics_qdf import stats


def test_design() -> None:
    plan = schedule()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "seats.csv"
        with path.open("w", newline="") as f:
            w = csv.writer(f)
            w.writerow(
                "uid model group seat governor seed rank vp tie chips face bonus share".split()
            )
            for batch in plan["formal"]:
                for p in batch:
                    for i, x in enumerate(p["seats"]):
                        top = x in ("Q", "D0")
                        w.writerow(
                            [
                                p["uid"],
                                x,
                                p["group"],
                                i,
                                p["governor"],
                                p["seed"],
                                1 if top else 3,
                                40,
                                int(top),
                                20,
                                15,
                                5,
                                0.5 if top else 0,
                            ]
                        )
        result = stats(path, 100)
        check(result["overall"]["pairs"]["D0-Q"]["counts"] == [0, 3072, 0], "tie")
        check(result["overall"]["pairs"]["F0-Q"]["passes"], "separation")
        check(abs(result["equal"]["models"]["Q"]["share"] - 0.5) < 1e-10, "share")
        check(result["G1"]["models"]["C10"]["last"] == 1, "last")


if __name__ == "__main__":
    test_design()
    print("schedule, tiebreaks, split, strata, intervals OK")
