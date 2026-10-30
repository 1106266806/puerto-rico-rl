"""Frozen, single-worker, native-guarded comparison with verified backups."""

from __future__ import annotations

import argparse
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

ROOT = Path("D:/PuertoRicoArtifacts/EXTERNAL_NATIVE_COMPARE_01")
BACKUP = Path("C:/Users/Lenovo/PuertoRicoArtifactBackup/EXTERNAL_NATIVE_COMPARE_01")
CUTOFF = datetime.fromisoformat("2026-10-30T14:00:00+08:00").timestamp()


def freeze() -> None:
    config = read(Path("runs/native_candidate/config.json"))
    for path, fingerprint in config["assets"].items():
        checked(Path(path), fingerprint)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    additions = [str(p).replace("\\", "/") for p in Path("scripts").glob("external_native*.py")]
    additions += [
        "scripts/external_timed_policy.py",
        "scripts/run_external_native_comparison.py",
        "scripts/external_tag/NativeSearchBridge.java",
        "tests/unit/test_external_native_actions.py",
        "docs/external-native-comparison.md",
        "prompts/130_NATIVE_ACTION_EQUIVALENCE_PROMPT.md",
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
    for phase, seconds in (("engineering", 0.05), ("scored", 0.3)):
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
            "cutoff": CUTOFF,
        },
    )
    copy_verified(ROOT / "freeze_receipt.json", BACKUP / "freeze_receipt.json")


def execute(phase: str) -> None:
    config_path = ROOT / (phase + "_config.json")
    config = read(config_path)
    if phase == "scored":
        for native in (False, True):
            receipt = read(ROOT / "engineering" / f"0_{int(native)}.receipt.json")
            checked(Path(receipt["output"]), receipt["sha256"])
    jobs = [
        (pair, native)
        for pair in range(1 if phase == "engineering" else 4)
        for native in ((False, True) if pair % 2 == 0 else (True, False))
    ]
    for pair, native in jobs:
        if time.time() + 190 >= CUTOFF:
            print("DISPATCH_CUTOFF", flush=True)
            return
        name = f"{pair}_{int(native)}"
        output = ROOT / phase / (name + ".json")
        if output.exists():
            raise FileExistsError(output)
        command = [
            sys.executable,
            "scripts/external_native_eval.py",
            str(config_path),
            "--pair",
            str(pair),
            "--cutoff",
            str(CUTOFF),
            "--output",
            str(output),
        ]
        if native:
            command.append("--native")
        if phase == "engineering":
            command.append("--engineering")
        result = run(command, Path.cwd(), ROOT / "native", CUTOFF, maximum=180)
        publish(ROOT / phase / (name + ".execution.json"), result)
        if result["exit_code"] != 0 or not output.exists():
            raise RuntimeError(f"game failed; inspect native receipt: {result}")
        data = read(output)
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
                    "pair": pair,
                    "native": native,
                    "scores": data["scores"],
                    "seconds": data["elapsed_seconds"],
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
    args = parser.parse_args()
    os.environ["PYTHONPATH"] = "src;."
    os.environ["PYTHONUTF8"] = "1"
    if args.phase == "freeze":
        freeze()
    else:
        with controller_lock(ROOT):
            execute(args.phase)


if __name__ == "__main__":
    main()
