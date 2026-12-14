"""Read-only audit of immutable training units, queue remainder and native exits."""

import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIMARY = Path("D:/PuertoRicoArtifacts")
BACKUP = ROOT / "PuertoRicoArtifactBackup"
SCALE = "N08Y_ROLE_DATA_SCALE_01"
CONTROLS = {
    "FINAL_PROJECT_20261214_CONFIRM_01": "noon",
    "FINAL_PROJECT_20261214_N09_SETTLER_CAPACITY": "noon",
    SCALE: "control",
}


def audit(path, sidecar=True):
    a, b = PRIMARY / path, BACKUP / path
    raw = b.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if a.samefile(b) or hashlib.sha256(a.read_bytes()).hexdigest() != digest:
        raise ValueError("dual copies")
    if sidecar and any(Path(str(f) + ".sha256").read_text().strip() != digest for f in (a, b)):
        raise ValueError("sidecar mismatch")
    return digest, raw


def inventory():
    receipts = []
    for name, stage in CONTROLS.items():
        for path in sorted((BACKUP / name / stage / "launches").iterdir()):
            rel = path.relative_to(BACKUP)
            _, raw = audit(rel / "exit.json")
            row = json.loads(raw)
            if row["survivors"] or row["output_sha256"] != audit(rel / "output.log", False)[0]:
                raise ValueError("exit audit")
            receipts.append(
                dict(
                    path=rel.as_posix(),
                    exit=row["exit_code"],
                    survivors=[],
                    started=row["started"],
                    finished=row["finished"],
                    output=row["output_sha256"],
                )
            )
        if receipts[-1]["exit"] != 0:
            raise ValueError("final launch failed")
    base = Path(SCALE)
    digest, raw = audit(base / "control/freeze.json.gz")
    freeze = json.loads(gzip.decompress(raw))
    done = []
    pending = []
    forks = 0
    for spec in freeze["specs"]["train_add"]:
        path = base / "train_add" / spec["table"] / f"{spec['index']:03d}-{spec['seat']}.json.gz"
        if not (BACKUP / path).exists() and not (PRIMARY / path).exists():
            pending.append(path.as_posix())
            continue
        h, raw = audit(path)
        case = json.loads(gzip.decompress(raw))
        if (
            case["commit"] != freeze["commit"]
            or case["spec"] != spec
            or not case["source"]["replay_verified"]
        ):
            raise ValueError("unregistered root")
        keys = [a for a, _ in case["root"]["legal"]]
        if len(case["worlds"]) != 4:
            raise ValueError("world count")
        for w in case["worlds"]:
            if [r["action"] for r in w["forks"]] != keys:
                raise ValueError("missing role")
            forks += len(keys)
        done.append((path.as_posix(), h))
    levels = {}
    total = 0
    for n in (1, 2, 4):
        path = base / f"level{n}"
        files = list((BACKUP / path).rglob("*.pt"))
        for f in files:
            audit(f.relative_to(BACKUP))
        total += len(files) * 128
        if (BACKUP / path / "trained.json.gz").exists():
            if len(files) != 96:
                raise ValueError("incomplete checkpoints")
            _, raw = audit(path / "trained.json.gz")
            summary = json.loads(gzip.decompress(raw))
            for row in summary["ends"]:
                if row["sha256"] != audit(base / row["path"])[0]:
                    raise ValueError("model drift")
            levels[n] = summary
        if (BACKUP / path / "nested.json.gz").exists():
            _, raw = audit(path / "nested.json.gz")
            if (
                json.loads(gzip.decompress(raw))["appended"]
                != audit(path / "shared-dataset.json.gz")[0]
            ):
                raise ValueError("nested data")
    return dict(
        receipts=receipts,
        freeze=digest,
        roots=len(done),
        forks=forks,
        updates=total,
        inventory_sha256=hashlib.sha256(json.dumps(done).encode()).hexdigest(),
        pending=len(pending),
        next_path=pending[:1],
        levels=levels,
    )


if __name__ == "__main__":
    data = inventory()
    print({k: v for k, v in data.items() if k not in ("receipts", "levels")})
    (ROOT / "reports/evidence/report296_inventory.json").write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
