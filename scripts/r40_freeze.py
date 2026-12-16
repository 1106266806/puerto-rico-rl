"""Validate the frozen execution tree and evidence before creating a production pool."""

import json
import subprocess
from pathlib import Path

from r40_ops import DIRS, DISPATCH, DRAIN, HARD, encode, pair, read
from r40_plan import RUN, WINDOW, require, sha


def git(*argv: str) -> str:
    return subprocess.check_output(["git", *argv], timeout=60, text=True).strip()


def freeze(revision: str) -> None:
    branch = git("branch", "--show-current")
    require(branch == "codex/next-generation-ai", "branch")
    require(
        git("remote", "get-url", "origin") == "https://github.com/1106266806/puerto-rico-rl.git",
        "remote",
    )
    head = git("rev-parse", "HEAD")
    git("merge-base", "--is-ancestor", "f0fdc80", head)
    require(not git("diff", "HEAD", "--name-only"), "tracked changes")
    sources = {}
    for p in Path("scripts").glob("r40_*.py"):
        name = p.as_posix()
        require(git("rev-parse", "HEAD:" + name) == git("hash-object", name), "uncommitted " + name)
        sources[name] = sha(p.read_bytes())
    for layer in ("driver", "observer"):
        closed = json.loads(read("ops/q01/" + layer + "/closed.json"))
        require(
            closed["empty"] and closed["exit_code"] == 0 and closed["launch_gib"] <= 15,
            "qualification",
        )
    require(json.loads(read("engineering/q01/verified.json"))["count"] == 124, "engineering")
    require(
        sha(read("inputs/manifest.json"))
        == "bcdf0650f888bbac60441534c2da3b5b3574c8d80b115688fdb00a3bc80a255e",
        "inputs",
    )
    proof = json.loads(read("faults/accepted.json"))
    require(proof["verified"] and proof["rows"] == 2000, "fault tests and rows")
    for file, digest in proof["sources"].items():
        require(sha(Path(file).read_bytes()) == digest, "gate changed " + file)
    payload = dict(
        protocol=RUN,
        window=WINDOW,
        commit=head,
        sources=sources,
        dispatch=DISPATCH,
        drain=DRAIN,
        hard=HARD,
        branch=branch,
        allowed=["data-only resume after verified exit", "isolated report maintenance"],
        roots=list(map(str, DIRS)),
        lock="controller.lock",
        pending="ops/pending",
        max_per_cause=10,
    )
    pair("freeze.json", encode(payload))
    pair(
        "ops/" + revision + "/binding.json",
        encode(dict(revision=revision, identity=sha(read("freeze.json")))),
    )
