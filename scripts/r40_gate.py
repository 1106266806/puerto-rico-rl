"""Bounded evidence-producing engineering gates, no scientific rollout."""

import os
import sys
from pathlib import Path

from r40_ops import DIRS, DRAIN, encode, exclusive, guard, now, pair, supervise
from r40_plan import require, sha


def gate(rev: str) -> None:
    guard(480)
    folder = DIRS[0] / "faults" / rev
    temp = folder / "temporary"
    temp.mkdir(parents=True, exist_ok=False)
    os.environ.update(
        TEMP=str(temp),
        TMP=str(temp),
        OMP_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        PYTHONUTF8="1",
        MYPYPATH="scripts",
    )
    files = [p.as_posix() for p in sorted(Path("scripts").glob("r40_*.py"))]
    test = "tests/test_r40.py"
    tasks = [
        ["-m", "ruff", "check", *files, test],
        ["-m", "ruff", "format", "--check", *files, test],
        [
            "-m",
            "mypy",
            "--config-file=",
            "--follow-imports=skip",
            "--ignore-missing-imports",
            "--explicit-package-bases",
            *files,
        ],
        ["-m", "pytest", "-q", test, "--tb=short"],
    ]
    sources = {f: sha(Path(f).read_bytes()) for f in files + [test]}
    with exclusive(DIRS[0] / "controller.lock"):
        for i, args in enumerate(tasks):
            child = folder / str(i)
            code = supervise([sys.executable, *args], child, DRAIN, 180)
            for p in child.iterdir():
                pair(p.relative_to(DIRS[0]).as_posix(), p.read_bytes())
            print((child / "stdout.log").read_text(encoding="utf8"), flush=True)
            require(code == 0, "gate " + str(i))
        require("10 passed" in (folder / "3/stdout.log").read_text(encoding="utf8"), "test count")
        require(all(sha(Path(f).read_bytes()) == h for f, h in sources.items()), "sources changed")
        pair(
            "faults/" + rev + "/validated.json",
            encode(
                dict(
                    sources={f: sha(Path(f).read_bytes()) for f in files + [test]},
                    rows=2000,
                    verified=True,
                    at=now(),
                )
            ),
        )

        from r40_ops import read

        pair("faults/lease01.json", read("faults/" + rev + "/validated.json"))


if __name__ == "__main__":
    gate(sys.argv[1])
