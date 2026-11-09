"""Summarize saved JSON only; never load models, replay games, or write assets."""

import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path

PRIMARY = Path("D:/PuertoRicoArtifacts/E6_GUIDANCE_ENTRY_DIAG_01")
BACKUP = Path("F:/PuertoRicoArtifactBackup/E6_GUIDANCE_ENTRY_DIAG_01")
KINDS = ("choose_role", "choose_building_or_pass", "choose_good_or_pass", "colonist_allocation")
checked = {}


def read(relative):
    raw = (PRIMARY / relative).read_bytes()
    if raw != (BACKUP / relative).read_bytes():
        raise ValueError(f"D/F mismatch: {relative}")
    checked[str(relative)] = hashlib.sha256(raw).hexdigest()
    return json.loads(raw)


def maximum_matching(rows, parent):
    """Independent augmenting matching: unique scene per parent, retain failed slots."""
    slots = [(kind, seat, repeat) for kind in KINDS for seat in range(4) for repeat in range(2)]
    edges = {
        slot: sorted(
            {
                r["scene_group"]
                for r in rows
                if (r["parent"], r["kind"], r["seat"]) == (parent, *slot[:2])
            }
        )
        for slot in slots
    }
    assigned = {}

    def augment(slot, visited):
        for group in edges[slot]:
            if group in visited:
                continue
            visited.add(group)
            if group not in assigned or augment(assigned[group], visited):
                assigned[group] = slot
                return True
        return False

    return sum(augment(slot, set()) for slot in slots)


def main():
    selection = read(Path("guidance/selection.json"))
    seal = read(Path("control/seal.json"))
    result = read(Path("d0/result.json"))
    audit = read(Path("d0/data_audit.json"))
    metrics = {step: read(Path(f"d0/metrics/{step:03}.json")) for step in range(0, 301, 10)}
    steps = [read(p.relative_to(PRIMARY)) for p in sorted((PRIMARY / "d0/steps").glob("*.json"))]
    receipts = [read(Path(f"guidance/collection/attempt00/{i:03}.json")) for i in range(384)]
    if len(steps) != 300 or any(r["status"] != "PASS" for r in receipts):
        raise ValueError("Incomplete expected records")
    roots = [r for receipt in receipts for r in receipt["roots"]]
    if len(roots) != selection["candidates"] or len({r["uid"] for r in roots}) != len(roots):
        raise ValueError("Candidate count/identity mismatch")
    counts = Counter((r["parent"], r["kind"]) for r in roots)
    coverage = {
        str(p): {
            "candidates": {k: counts[p, k] for k in KINDS},
            "maximum_matching": maximum_matching(roots, p),
            "sale_scenes_by_seat": {
                str(s): sorted(
                    {
                        r["scene_group"]
                        for r in roots
                        if (r["parent"], r["kind"], r["seat"]) == (p, "choose_good_or_pass", s)
                    }
                )
                for s in range(4)
            },
        }
        for p in range(3)
    }
    exposure = Counter(uid for s in steps for uid in s["uids"])
    if sum(exposure.values()) != 19200 or len(exposure) != 128:
        raise ValueError("D0 exposure mismatch")
    by_uid = {r["uid"]: r for r in audit["records"]}
    loss_contribution = {
        k: v["ce"] * v["semantic_rows"] / 128 for k, v in metrics[300]["by_kind"].items()
    }
    output = {
        "source": str(PRIMARY),
        "backup": str(BACKUP),
        "scope": (
            "JSON D/F comparison and arithmetic only; no binary payload validation or inference"
        ),
        "selection": selection,
        "seal": seal,
        "d0_status": {k: result[k] for k in ("status", "fit", "actual_reservations", "update")},
        "curve": {str(u): m["overall"] for u, m in metrics.items()},
        "start_by_kind": metrics[0]["by_kind"],
        "end_by_kind": metrics[300]["by_kind"],
        "end_semantic_weighted_ce_contribution": loss_contribution,
        "exposure": {
            "total": sum(exposure.values()),
            "min": min(exposure.values()),
            "median": statistics.median(exposure.values()),
            "max": max(exposure.values()),
            "by_kind": dict(
                Counter(
                    {
                        k: sum(v for uid, v in exposure.items() if by_uid[uid]["kind"] == k)
                        for k in audit["class_counts"]
                    }
                )
            ),
        },
        "gradient": {
            "clipped_steps": sum(s["clip_coefficient"] < 1 for s in steps),
            "preclip_norm_median": statistics.median(s["norm"] for s in steps),
            "clip_coefficient_min_median_max": [
                min(s["clip_coefficient"] for s in steps),
                statistics.median(s["clip_coefficient"] for s in steps),
                max(s["clip_coefficient"] for s in steps),
            ],
        },
        "coverage": coverage,
        "checked_json_files": len(checked),
        "json_sha256": checked,
    }
    destination = Path(__file__).with_name("analysis.json")
    destination.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: output[k]
                for k in (
                    "coverage",
                    "exposure",
                    "gradient",
                    "checked_json_files",
                    "end_semantic_weighted_ce_contribution",
                )
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
