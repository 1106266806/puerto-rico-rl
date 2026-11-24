"""Measured-reserve continuation with read-only verification of the original pilot."""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

from experiment_ops.core import Deadline, checked, copy_verified, publish, read, sha, within
from experiment_ops.native import controller_lock
from f21_mixed_repair_continuation.native_bound import run

from finite_search import short_dev as dev
from finite_search.runtime import resources
from finite_search.short_qualify import ARTIFACTS, BACKUP, DEADLINE, _inputs, _manifest

REVISION = "revision02"
START_RESERVE = 10 * dev.GIB
PARENT_MANIFEST = "9d327deb5efaf6bb1ee0a3fa8fc39d4d609464bfdd21737f42d023081a653d33"
PILOT_WITNESS = "389f09ac06b2d953d38cc51dd485996b70bd34cc18e740c5e882b968d0eb386a"
PROBE_PATH = Path("F:/puertorico/runs/midterm_pre_20261127/search_rss_probe_20261124.json")
PROBE_SHA = "95f690ae1869741aab266149cfbfe95f899c4fd68c46c896c5da6ba062c5c0f2"
PILOT_CASE = dev.CASES[0].key
PILOT_PAYLOADS = {
    f"games/{PILOT_CASE}/0": "23066a601dea87244c5e989528b743be4f7dbbafc9eef48894b8a6ebb2540cb5",
    f"games/{PILOT_CASE}/1": "b4c79b89e4a98c0efbdc2defcf057ba12d99fbc28f58b8eabc1c19cf3baa3a90",
    f"pairs/{PILOT_CASE}": "cf5daddde6ad5e04edbecb609f051b0e456a0864471b1fd4fcaa238262d77137",
}


def _pilot(root: Path) -> dict[str, Any]:
    primary, backup = ARTIFACTS / dev.PROTOCOL, BACKUP / dev.PROTOCOL
    for base in (primary, backup):
        checked(base / "control/manifest.json", PARENT_MANIFEST)
        checked(base / "control/pilot_exit_witness.json", PILOT_WITNESS)
    witness = read(primary / "control/pilot_exit_witness.json")
    if witness["status"] != "PASS" or witness["native_wall_seconds"] >= dev.PAIR_SECONDS:
        raise ValueError("the initial pilot did not pass the original phase gate")
    prior = read(primary / "control/manifest.json")
    prior["binding"] = PARENT_MANIFEST
    for name, fingerprint in prior["source_sha256"].items():
        checked(within(root, name), fingerprint)
    actual_pairs = list((primary / "main/pairs").glob("*/receipt.json"))
    if [p.parent.name for p in actual_pairs] != [PILOT_CASE]:
        raise ValueError("original progress changed after independent pilot verification")
    return prior


def _adopt(prior: dict[str, Any], m: dict[str, Any]) -> None:
    lease = Deadline(DEADLINE, 60)
    for key, footprint in PILOT_PAYLOADS.items():
        data = dev._existing(prior, key)
        checked(Path(prior["primary"]) / "main" / key / "data.json", footprint)
        if data is None:
            raise ValueError(f"missing verified pilot prerequisite: {key}")
        if dev._existing(m, key) is None:
            dev._save(m, key, data, lease)
        checked(Path(m["primary"]) / "main" / key / "data.json", footprint)


def _launch(git_commit: str, new_pairs: int) -> None:
    root = Path(__file__).resolve().parents[1]
    dev._qualified(root)
    plan = _manifest(root, git_commit)
    document = "docs/f21-short-search-paired-dev-overlap-revision.md"
    original = "docs/f21-short-search-paired-dev.md"
    plan["source_sha256"].update({doc: sha(root / doc) for doc in (original, document)})
    original_control = ARTIFACTS / dev.PROTOCOL / "control"
    primary = ARTIFACTS / dev.PROTOCOL / REVISION
    backup = BACKUP / dev.PROTOCOL / REVISION
    with controller_lock(original_control), controller_lock(primary / "control"):
        prior = _pilot(root)
        checked(PROBE_PATH, PROBE_SHA)
        plan.update(
            {
                field: prior[field]
                for field in (
                    "protocol",
                    "qualification_hashes",
                    "cases",
                    "seeds",
                    "profile",
                    "pair_max_seconds",
                    "runtime_reserve_bytes",
                )
            }
        )
        plan.update(
            primary=str(primary),
            backup=str(backup),
            engineering_revision=REVISION,
            start_reserve_bytes=START_RESERVE,
            prior_manifest_sha256=PARENT_MANIFEST,
            pilot_exit_witness_sha256=PILOT_WITNESS,
            cold_rss_probe_sha256=PROBE_SHA,
            inherited_payloads=PILOT_PAYLOADS,
        )
        manifest = primary / "control/manifest.json"
        publish(manifest, plan)
        plan["binding"] = copy_verified(manifest, backup / "control/manifest.json")
        for evidence in (primary, backup):
            copy_verified(PROBE_PATH, evidence / "control/cold_ram_probe.json")
        _inputs(primary / "restored")
        _adopt(prior, plan)
        print(
            {"manifest": str(manifest), "sha256": plan["binding"], "inherited_pairs": 1}, flush=True
        )
        os.environ["PYTHONPATH"] = os.pathsep.join((str(root / "src"), str(root)))
        rows = []
        for ordinal, case in enumerate(dev.CASES):
            key = f"pairs/{case.key}"
            pair = dev._existing(plan, key)
            if pair is None:
                if not new_pairs:
                    break
                budget = dev.PAIR_SECONDS + dev.RECLAIM_SECONDS
                available = resources()["available"]
                disks_ok = all(
                    shutil.disk_usage(d).free >= 10 * dev.GIB for d in ("C:/", "D:/", "F:/")
                )
                if time.time() + budget >= DEADLINE or available < START_RESERVE or not disks_ok:
                    print({"deferred_pair": case.key, "available_bytes": available}, flush=True)
                    break
                cutoff = time.time() + dev.PAIR_SECONDS
                result = run(
                    [
                        sys.executable,
                        "-B",
                        "-m",
                        "finite_search.short_dev",
                        "--worker",
                        str(manifest),
                        plan["binding"],
                        str(cutoff),
                        str(ordinal),
                    ],
                    root,
                    primary / "native",
                    cutoff,
                    dev.PAIR_SECONDS,
                )
                record = primary / "control" / (Path(result["directory"]).name + ".json")
                publish(record, result)
                copy_verified(record, backup / "control" / record.name)
                if result["exit_code"] != 0:
                    raise RuntimeError(f"paired worker failed: {result['directory']}")
                pair = dev._existing(plan, key)
                if pair is None:
                    raise RuntimeError(f"worker exited without committed pair: {key}")
                new_pairs -= 1
            rows.append(pair)
            print(
                {"committed_pairs": len(rows), "total_pairs": len(dev.CASES), "case": case.key},
                flush=True,
            )
        if len(rows) == len(dev.CASES):
            summary = dev._summarize(plan, rows)
            summary.update(inherited_pairs=1, newly_completed_pairs=len(rows) - 1)
            old = dev._existing(plan, "summary")
            if old is None:
                dev._save(plan, "summary", summary, Deadline(DEADLINE, 60))
            elif old != summary:
                raise ValueError("summary conflicts with verified pairs")
            print(summary, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--max-new-pairs", type=int, default=len(dev.CASES) - 1)
    args = parser.parse_args()
    if not 0 <= args.max_new_pairs < len(dev.CASES):
        parser.error("invalid max-new-pairs")
    _launch(args.commit, args.max_new_pairs)


if __name__ == "__main__":
    main()
