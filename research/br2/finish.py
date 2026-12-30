# ruff: noqa: E402, I001
import sys
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "br"))
from time import sleep

from control import avail, floor, paused, watch

from land_ops import DIRS, STOP, get, native, now, require, save


def finish():
    require(get("complete.json")["eval"] == 4608, "evaluation")
    minimum = floor(1, get("reviewproof.json")["peak"])
    while not paused():
        samples = []
        for i in range(11):
            if i:
                sleep(1)
            samples.append(avail())
        if min(samples) >= minimum:
            break
        sleep(20)
    require(now() < STOP and not paused(), "review deadline")
    save("audit/end.json", watch("review/complete", "reviewall", min(1800, STOP - now())))


if __name__ == "__main__":
    native.ORIGIN = get("window.json")["origin"]
    with native.exclusive(DIRS[0] / "controller.lock"):
        finish()
