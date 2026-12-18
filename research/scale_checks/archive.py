"""After process exit, sign dual byte inventory, index and resumable heads."""

from __future__ import annotations

import json
import sys

import psutil

from land_ops import DIRS, WIN, encode, guard, native, pair, read, require, sha


def archive(tag: str, stage: str) -> None:
    guard()
    info = json.loads(read("complete/all.json"))
    require(info == dict(n=9984, added=21849 if stage == "resume" else 69888), "full")
    require(json.loads(read("proof/ready.json"))["count"] == 9984, "audit")
    require(bool(json.loads(read("analysis/result.json"))["tests"]), "analysis")
    d, f = DIRS
    for layer in ["driver", "observer"]:
        x = json.loads(read(f"ops/{tag}/{layer}/closed.json"))
        require(x["empty"] and x["exit_code"] == 0, "completion")
        for pid, created in x["population"].items():
            try:
                require(abs(psutil.Process(int(pid)).create_time() - created) > 0.001, "survivor")
            except psutil.NoSuchProcess:
                pass
    with native.exclusive(d / "controller.lock"), native.exclusive(d / "science.lock"):
        files: dict = {}
        for root in (d, f):
            for p in root.rglob("*"):
                if not p.is_file() or p.suffix in (".lock", ".lck", ".part"):
                    continue
                k = p.relative_to(root).as_posix()
                if k in files or k.startswith(("sealjob/", "sealed/", "delivery/")):
                    continue
                if len(files) % 500 == 0:
                    guard()
                if k.startswith("checks/") and not (f / k).exists():
                    pair(k, p.read_bytes())
                raw = read(k)
                files[k] = [len(raw), sha(raw)]
        count = sum(k.startswith("eval/") and k.endswith(".ref") for k in files)
        require(count == info["added"], "eval receipts")
        batches = sum(k.startswith("train/") and k.endswith(".ref") for k in files)
        require(batches == (0 if stage == "resume" else 2304), "train receipts")
        manifest = pair("sealed/manifest.json", encode(files))
        require(sha(read("sealed/manifest.json")) == manifest, "manifest")
        receipt = dict(
            window=WIN,
            files=len(files),
            receipts=count,
            batches=batches,
            manifest=manifest,
            locked=sha(read("locked.json")),
            result=sha(read("analysis/result.json")),
            registration=sha(read("registration.json")),
            exit=tag,
        )
        pair("sealed/complete.json", encode(receipt))
        print(receipt, flush=True)


if __name__ == "__main__":
    archive(sys.argv[1], sys.argv[2])
