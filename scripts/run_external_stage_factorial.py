"""Frozen, single-worker, native-guarded comparison with verified backups."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from experiment_ops.core import checked, copy_verified, publish, read, sha
from experiment_ops.native import controller_lock, run

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from scripts.external_stage_eval import task

ROOT = Path("D:/PuertoRicoArtifacts/EXTERNAL_STAGE_FACTORIAL_01")
BACKUP = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup/EXTERNAL_STAGE_FACTORIAL_01")


def freeze(cutoff: float) -> None:
    config = read(Path("runs/native_candidate/stage_config.json"))
    for path, fingerprint in config["assets"].items():
        checked(Path(path), fingerprint)
    config["cutoff"] = cutoff
    config["search_depth"] = 40
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    additions = [str(p).replace("\\", "/") for p in Path("scripts").glob("external_stage*.py")]
    additions += [
        "scripts/external_stage_policy.py",
        "scripts/run_external_stage_factorial.py",
        "scripts/external_tag/NativeSearchBridge.java",
        "tests/unit/test_external_stage_model.py",
        "docs/external-stage-factorial.md",
        "prompts/131_EXTERNAL_STAGE_AND_BUDGET_AUDIT_PROMPT.md",
    ]
    closure = sorted(set(config["source_files"]) | set(additions))
    for relative in closure:
        data = Path(relative).read_bytes()
        committed = subprocess.check_output(["git", "show", f"{commit}:{relative}"])
        if data.replace(b"\r\n", b"\n") != committed.replace(b"\r\n", b"\n"):
            raise RuntimeError(f"source differs from commit: {relative}")
        copy_verified(Path(relative), ROOT / "source" / relative)
        copy_verified(ROOT / "source" / relative, BACKUP / "source" / relative)
        copy_verified(BACKUP / "source" / relative, ROOT / "restore" / "source" / relative)
    config["source_files"] = {p: sha(Path(p)) for p in closure}
    config["commit"] = commit
    for source in Path(config["candidate_classes"]).glob("*.class"):
        target = ROOT / "classes" / source.name
        copy_verified(source, target)
        copy_verified(target, BACKUP / "classes" / source.name)
        copy_verified(BACKUP / "classes" / source.name, ROOT / "restore" / "classes" / source.name)
        config["assets"][str(target)] = sha(target)
        config["assets"][str(BACKUP / "classes" / source.name)] = sha(target)
    for name in ("constants.py", "components.py", "player.py", "engine.py", "env.py"):
        source = Path(config["competition_reference"]) / "puerto_rico" / name
        target = ROOT / "reference" / "puerto_rico" / name
        copy_verified(source, target)
        copy_verified(target, BACKUP / "reference" / "puerto_rico" / name)
        config["assets"][str(target)] = sha(target)
        config["assets"][str(BACKUP / "reference" / "puerto_rico" / name)] = sha(target)
    config["candidate_classes"] = str(ROOT / "classes")
    config["competition_reference"] = str(ROOT / "reference")
    prior_files = list(Path(config["prior_results"]).glob("[0-3]_[01].json"))
    if len(prior_files) != 8:
        raise ValueError("prior eight-game evidence is incomplete")
    for source in prior_files:
        target = ROOT / "prior_scored" / source.name
        copy_verified(source, target)
        copy_verified(target, BACKUP / "prior_scored" / source.name)
        config["assets"][str(target)] = sha(target)
        config["assets"][str(BACKUP / "prior_scored" / source.name)] = sha(target)
    config["prior_results"] = str(ROOT / "prior_scored")
    for phase, seconds in (("engineering", 0.3), ("scored", 0.3)):
        config["seconds"] = seconds
        publish(ROOT / (phase + "_config.json"), config)
        copy_verified(ROOT / (phase + "_config.json"), BACKUP / (phase + "_config.json"))
    publish(
        ROOT / "freeze_receipt.json",
        {
            "commit": commit,
            "sources": len(closure),
            "assets": len(config["assets"]),
            "new_source_and_classes_restore_verified": True,
            "cutoff": cutoff,
        },
    )
    copy_verified(ROOT / "freeze_receipt.json", BACKUP / "freeze_receipt.json")


def execute(phase: str) -> None:
    config_path = ROOT / (phase + "_config.json")
    config = read(config_path)
    cutoff = config["cutoff"]
    if phase == "scored":
        for index in (1, 5):
            receipt = read(ROOT / "engineering" / f"{index:02d}.receipt.json")
            checked(Path(receipt["output"]), receipt["sha256"])
    jobs = [1, 5] if phase == "engineering" else list(range(18))
    for index in jobs:
        if time.time() + 430 >= cutoff:
            print("DISPATCH_CUTOFF", flush=True)
            return
        name = f"{index:02d}"
        output = ROOT / phase / (name + ".json")
        if output.exists():
            raise FileExistsError(output)
        command = [
            sys.executable,
            "scripts/external_stage_eval.py",
            str(config_path),
            "--index",
            str(index),
            "--cutoff",
            str(cutoff),
            "--output",
            str(output),
        ]
        if phase == "engineering":
            command.append("--engineering")
        result = run(command, Path.cwd(), ROOT / "native", cutoff, maximum=420)
        publish(ROOT / phase / (name + ".execution.json"), result)
        if result["exit_code"] != 0 or not output.exists():
            raise RuntimeError(f"game failed; inspect native receipt: {result}")
        data = read(output)
        expected = task(index, phase == "engineering")
        expected["order"] = list(expected["order"])
        if any(data[k] != value for k, value in expected.items()):
            raise RuntimeError("returned game identity differs from frozen schedule")
        if (
            data["config_sha256"]
            != hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()
        ):
            raise RuntimeError("returned game config identity differs")
        replay = new_game(seed=data["seed"])
        for payload in data["actions"]:
            apply_action(replay, action_from_dict(payload))
        if not replay.game_over or state_hash(replay) != data["state_hash"]:
            raise RuntimeError("parent replay validation failed")
        if {str(k): v for k, v in replay.final_scores.items()} != data["scores"]:
            raise RuntimeError("parent score validation failed")
        copy_verified(output, BACKUP / phase / output.name)
        receipt = {
            "output": str(output),
            "sha256": sha(output),
            "config_sha256": sha(config_path),
            "commit": config["commit"],
            "native_execution": result,
            "parent_replay_verified": True,
        }
        publish(ROOT / phase / (name + ".receipt.json"), receipt)
        copy_verified(
            ROOT / phase / (name + ".receipt.json"), BACKUP / phase / (name + ".receipt.json")
        )
        print(
            json.dumps(
                {
                    "index": index,
                    "target": data["target"],
                    "repaired": data["repaired"],
                    "seconds": data["seconds"],
                    "scores": data["scores"],
                    "elapsed_seconds": data["elapsed_seconds"],
                }
            ),
            flush=True,
        )
    for path in (ROOT / "native").rglob("*"):
        if path.is_file():
            copy_verified(path, BACKUP / path.relative_to(ROOT))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("freeze", "engineering", "scored"))
    parser.add_argument("--cutoff", help="Required at freeze: newly authorized ISO timestamp")
    args = parser.parse_args()
    os.environ["PYTHONPATH"] = "src;."
    os.environ["PYTHONUTF8"] = "1"
    if args.phase == "freeze":
        if not args.cutoff:
            parser.error("freeze requires an explicitly authorized new cutoff")
        cutoff = datetime.fromisoformat(args.cutoff).timestamp()
        if cutoff <= time.time():
            raise ValueError("expired window")
        freeze(cutoff)
    else:
        with controller_lock(ROOT):
            execute(args.phase)


if __name__ == "__main__":
    main()
