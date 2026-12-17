"""Post-exit archival only. Never dispatch games or optimizer steps."""

import json

import psutil
from verify import order

from land_ops import ARMS, DIRS, SEAL, encode, fetch, native, now, pair, read, require, sha, unpack


def exited(folder: str) -> dict:
    x = json.loads(read(folder + "/closed.json"))
    require(x["empty"], folder)
    for pid, birth in x["population"].items():
        try:
            require(abs(psutil.Process(int(pid)).create_time() - birth) > 0.001, "survivor")
        except psutil.NoSuchProcess:
            pass
    return x


def inventory() -> dict:
    d, f = DIRS
    files = {}
    for root in (d, f):
        for p in root.rglob("*"):
            if not p.is_file() or p.suffix in {".lck", ".lock", ".part"}:
                continue
            key = p.relative_to(root).as_posix()
            if key in files or key.startswith(("finish", "sealed/")):
                continue
            require(now() < SEAL, "archive deadline")
            if not (f / key).exists() and key.startswith(
                ("verify", "curves", "self", "diagnostic", "analysisjob", "audit")
            ):
                pair(key, p.read_bytes())
            files[key] = sha(read(key))
    return files


def positions(files: dict) -> dict:
    import torch

    from land_model import Branch

    heads: dict = {}
    count = 0
    for j, a, k in order():
        key = f"train/{j}/{a}/{k:03}"
        if key + ".ref" not in files:
            break
        require("independent/" + key + ".json" in files, "training review")
        heads[f"{j}{a}"] = key
        count += 1
    require(sum(s.startswith("train/") and s.endswith(".ref") for s in files) == count, "gap")
    cold = {}
    for name, key in heads.items():
        g = fetch(key)
        path, digest = g["model"]
        require(files[path] == digest, "endpoint")
        c = unpack(read(path))
        net = Branch()
        net.load_state_dict(c["model"], strict=True)
        old = [p for n, p in net.named_parameters() if n != "memory.weight"]
        opt = torch.optim.AdamW(old)
        opt.add_param_group(dict(params=list(net.memory.parameters())))
        opt.load_state_dict(c["optimizer"])
        require(
            c["cursor"] == 4096 + g["t"] * 16 and c["arm"] == g["arm"] and c["rep"] == g["j"],
            "resume",
        )
        for p in net.parameters():
            st = opt.state[p]
            expected = c["land_steps"] if p is net.memory.weight else c["steps"]
            require(
                int(st["step"]) == expected
                and st["exp_avg"].shape == p.shape == st["exp_avg_sq"].shape,
                "opt",
            )
        cold[name] = [key, digest, c["cursor"], c["steps"]]
    plans = json.loads(read("schedule.json"))["plans"]
    totals = {}
    nxt = None
    matched = 0
    for b in ("DEV", *"ABCD", "HELD", "E6"):
        totals[b] = dict.fromkeys(ARMS, 0)
        for i in range(len(plans[b])):
            prefix = f"eval/{b}/{i:04}"
            full = True
            for arm in ARMS:
                ref = f"{prefix}/{arm}.ref"
                if ref in files:
                    totals[b][arm] += 1
                    ticket = json.loads(read(ref))
                    require(
                        ticket["key"] == ref[:-4]
                        and files["objects/" + ticket["sha"] + ".gz"] == ticket["sha"],
                        "receipt",
                    )
                else:
                    full = False
                    nxt = nxt or ref
            if full and "independent/" + prefix + ".json" in files:
                matched += 1
    return dict(
        train=count,
        heads=cold,
        eval=totals,
        verified_groups=matched,
        next_train=[list(x) for x in order()[count : count + 1]],
        next_eval=nxt,
    )


if __name__ == "__main__":
    with native.exclusive(DIRS[0] / "controller.lock"), native.exclusive(DIRS[0] / "science.lock"):
        exits = {s: exited("ops/p01/" + s) for s in ("driver", "observer")}
        files = inventory()
        result = positions(files)
        result.update(
            exits=exits, files=len(files), manifest=pair("sealed/manifest.json", encode(files))
        )
        pair("sealed/resume.json", encode(result))
        require(json.loads(read("sealed/resume.json")) == result, "readback")
        print("sealed", len(files), result["train"], result["verified_groups"])
