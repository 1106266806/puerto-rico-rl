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
    original = json.loads(read("freeze.json"))
    require(original["commit"] == "89061861446cad8716bebc6308e8f80581f3d57a", "original")
    allowed = {
        "scripts/r40_ops.py",
        "scripts/r40_session.py",
        "scripts/r40_freeze.py",
        "scripts/r40_gate.py",
        "tests/test_r40.py",
    }
    changed = set(git("diff", "--name-only", original["commit"], head).splitlines())
    require(changed == allowed, "maintenance scope")
    import ast

    def science(source: str) -> str:
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "lease":
                node.body = []
        return ast.dump(tree)

    path = "scripts/r40_session.py"
    require(
        science(git("show", original["commit"] + ":" + path))
        == science(Path(path).read_text(encoding="utf8")),
        "session scientific body",
    )
    for name, digest in proof["sources"].items():
        if name not in allowed:
            require(sha(Path(name).read_bytes()) == digest, "science changed")
    for layer in ("driver", "observer"):
        exit_record = json.loads(read("ops/p01/" + layer + "/closed.json"))
        require(exit_record["empty"] and exit_record["exit_code"] == 1, "exit evidence")
    require(b"PermissionError" in read("ops/p01/driver/stderr.log"), "incident")
    proof = json.loads(read("faults/lease01.json"))
    require(proof["verified"] and proof["rows"] == 2000, "requalification")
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
    payload.update(predecessor=sha(read("freeze.json")), cause="lease-read-share-delete", round=1)
    pair("freeze-lease01.json", encode(payload))
    pair(
        "ops/" + revision + "/binding.json",
        encode(dict(revision=revision, identity=sha(read("freeze-lease01.json")))),
    )
