"""Build a separate v2 human-play bundle from a completely qualified DEV winner."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from experiment_ops.core import checked, copy_verified, encoded, publish_bytes, sha, within

from scripts import run_qualified_playable as launch

PROJECT = Path("F:/puertorico/runs/final_project_20261214")
ARTIFACT_ROOTS = Path("D:/PuertoRicoArtifacts"), Path("F:/puertorico/PuertoRicoArtifactBackup")
BASELINE_ARTIFACT = "FINAL_PROJECT_20261214_PLAYABLE_V2_S0M"
BASELINE_ZIP = "Puerto-Rico-v2-s0M-DEV.zip"
BASELINE_ZIP_SHA = "9c5de4066f9cad183f118066fecfd97b50f27ed13db191957c568b4258c1c0a6"
BASELINE_MANIFEST_SHA = "1a83a0f67a0c724e10424570eaa58b3478e6f5355b21aac6c56cd14eac8a976e"
BASELINE_CMD = "Start-Puerto-Rico-s0M.cmd"
CONFIG_SHA = "a5003f1a2c493c092ea424dff423b423a3fca77cb6280defb0391ea239984437"
WEIGHT_SHA = {
    "s0M": "f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639",
    "s1M": "7f386ef58341033cbbcd2a08719cb7d22334092ba8d84ddb253a986f5b4ad3d5",
    "s2M": "69ea691e43e0da612f0c3cd603b4343fc0649ac97b96c978b93becc7dc5f9e4c",
}
WEIGHT_DIR = "EXPERT_POOL_P0P1_01/inputs"
MANIFEST = "evidence/execution-manifest.json"
QUALIFICATION = "evidence/qualification.json"
CLOSED = "evidence/native-exit.json"
TABLES = ("T_S", "T_X", "T_E", "T_E6")
CORE_N08 = "evidence/n08-ensemble-core-summary.json"
N08_INCUMBENT = "evidence/incumbent-selection.json"
N09_ADMISSION = "evidence/production-admission.json"
N09_BASE = "evidence/incumbent-selection.json"
N10_TABLES = ("T_S", "T_X")
N10_CENTERS_SHA = "4fe716f486bec886f4ecb88c9aa31bad18778bc0b57d5c0da9613449df771320"
N10_THETA = ("-13/20", "13/5", "39/20", "0", "-143/40", "39/20", "-91/20", "-39/20")
N10_N07_SUMMARY = "evidence/n07-raw-summary.json"
N10_N07_EXIT = "evidence/n07-native-exit.json"
N10_N07_EXECUTION = "evidence/n07-execution-manifest.json"
N10_N07_DEV_PLAN = "evidence/n07-dev-plan.json"
N10_CENTERS = "evidence/centers.json"
HexSha = str
Document = dict[str, Any]
Roots = tuple[Path, Path]


@dataclass(frozen=True)
class Study:
    protocol: str
    artifact: str
    checkout: Path
    summary: str
    members: tuple[str, ...]
    policy_sources: tuple[str, ...]


N07 = Study(
    "pr-final-20261202-public-policy-search-n7",
    "FINAL_PROJECT_20261214_N07_PUBLIC_POLICY_SEARCH",
    Path("F:/CodexWorktrees/puertorico-final-n07-policy-search/puertorico"),
    "evidence/n07-policy-summary.json",
    ("s0M",),
    (
        "scripts/n07_public_policy.py",
        "scripts/n03_builder_gate.py",
        "scripts/n05_role_economy_policy.py",
    ),
)
N08 = Study(
    "pr-final-20261202-policy-ensemble-n8",
    "FINAL_PROJECT_20261214_N08_POLICY_ENSEMBLE",
    Path("F:/CodexWorktrees/puertorico-final-n08-ensemble/puertorico"),
    "evidence/n08-ensemble-final-summary.json",
    tuple(WEIGHT_SHA),
    ("scripts/n08_ensemble_policy.py",),
)
N09 = Study(
    "pr-final-20261202-settler-capacity-n9",
    "FINAL_PROJECT_20261214_N09_SETTLER_CAPACITY",
    Path("F:/CodexWorktrees/puertorico-final-n09-settler-capacity/puertorico"),
    "evidence/n09-settler-summary.json",
    ("s0M",),
    ("scripts/n09_settler_policy.py", "experiment_ops/core.py", *N07.policy_sources),
)
N10 = Study(
    "pr-final-20261202-economic-confirm-n10",
    "FINAL_PROJECT_20261214_N10_ECONOMIC_CONFIRM",
    Path("F:/CodexWorktrees/puertorico-final-n10-economic-confirm/puertorico"),
    "evidence/n10-economic-summary.json",
    N07.members,
    N07.policy_sources,
)
STUDIES = {"N07_M": N07, "N08_Y": N08, "N08_V": N08, "N09_P": N09, "N10_M": N10}


def roots_for(name: str) -> Roots:
    return ARTIFACT_ROOTS[0] / name, ARTIFACT_ROOTS[1] / name


def fingerprint(data: bytes) -> HexSha:
    return hashlib.sha256(data).hexdigest()


def pair(roots: Roots, relative: str, expected: HexSha | None = None) -> tuple[Path, HexSha]:
    left, right = (within(root, relative) for root in roots)
    actual = expected if expected is not None else sha(left)
    checked(left, actual)
    checked(right, actual)
    if left.samefile(right):
        raise ValueError(f"Evidence requires independent D and F files: {relative}")
    return right, actual


def paired_json(
    roots: Roots, relative: str, expected: HexSha | None = None
) -> tuple[Document, HexSha]:
    path, digest = pair(roots, relative, expected)
    data = path.read_bytes()
    if fingerprint(data) != digest:
        raise ValueError(f"Evidence changed during read: {relative}")
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError(f"Expected structured evidence: {relative}")
    return value, digest


def git(source: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(source), *args], timeout=60)


def verify_closed(row: Document, commit: str) -> None:
    if (
        row.get("status") != "PASS"
        or row.get("source_commit") != commit
        or row.get("survivors")
        or row.get("unknown")
        or any(set(bucket) - {"ABSENT", "PID_REUSED"} for bucket in row.get("counts", []))
    ):
        raise ValueError(
            "The development study needs a passing native exit with no surviving workers"
        )


def exact_domain(row: Document, domain: str, blocks: int, games: int) -> None:
    totals = row["domain_totals"][domain]
    if (totals["complete_double_blocks"], totals["actual_complete_games"]) != (blocks, games):
        raise ValueError(f"The native exit does not confirm complete {domain} results")


def check_inventory(
    rows: list[Document], domain: str, count: int, *, prefix: str, tables: tuple[str, ...] = TABLES
) -> None:
    expected = {(table, i) for table in tables for i in range(count)}
    actual = {(row["table"], row["seed_index"]) for row in rows}
    if len(rows) != len(expected) or actual != expected:
        raise ValueError(f"Missing or duplicate complete {domain} seed blocks")
    for row in rows:
        table, index = row["table"], row["seed_index"]
        seed = int(fingerprint(f"{prefix}/{index}".encode("ascii"))[:15], 16)
        if (
            row["file"] != f"{domain}/{table}/seed{index:02d}.json.gz"
            or (domain == "dev" and row["seed"] != seed)
            or ("seed" in row and row["seed"] != seed)
        ):
            raise ValueError(f"Unexpected {domain} seed/block identity")


def verify_blocks(roots: Roots, rows: list[Document]) -> None:
    for row in rows:
        relative = row["file"]
        payload, _ = pair(roots, relative, row["compressed_sha256"])
        proof, _ = paired_json(
            roots, f"evidence/blocks/{relative.removesuffix('.gz')}", row["receipt_sha256"]
        )
        for key in ("compressed_sha256", "decompressed_sha256"):
            if row[key] != proof[key] or re.fullmatch(r"[0-9a-f]{64}", row[key]) is None:
                raise ValueError(f"Payload integrity proof differs: {relative}")
        if fingerprint(gzip.decompress(payload.read_bytes())) != row["decompressed_sha256"]:
            raise ValueError(f"Uncompressed evidence bytes differ: {relative}")


def validate_n07(summary: Document, closed: Document) -> int:
    arms = summary["arms"]
    if arms not in (["A", "M", "E0", "E1", "E2"], ["A", "M", "E0", "E1", "E2", "H"]):
        raise ValueError("N07 DEV arms are incomplete")
    games = 512 * len(arms)
    decision = summary["selection"]
    if (
        (
            summary["games"],
            summary["paired_scenes"],
            summary["table_seed_blocks"],
            summary["seed_blocks"],
        )
        != (games, 512, 128, 32)
        or decision["selected_candidate"] != "M"
        or decision["M_passed_all_required_gates"] is not True
        or decision["baseline_passed"] is not True
        or any(decision[key]["passed"] is not True for key in ("primary", "retention", "product"))
        or (len(arms) == 5 and decision["incumbent_direct_comparison"] is not None)
        or (
            len(arms) == 6
            and (decision["incumbent_direct_comparison"] or {}).get("passed") is not True
        )
        or closed["phase"] != "all"
        or closed["generations"] != 24
    ):
        raise ValueError("N07 M needs every frozen training, DEV and incumbent gate")
    exact_domain(closed, "train", 144, 2880)
    exact_domain(closed, "dev", 128, games)
    check_inventory(summary["inventory"], "dev", 32, prefix=f"{N07.protocol}/dev")
    return games


def validate_n10(summary: Document, closed: Document) -> int:
    selection = summary["selection"]
    if (
        summary["protocol"] != N10.protocol
        or summary["arms"] != ["A", "M"]
        or tuple(summary["frozen_theta"]) != N10_THETA
        or summary["centers_sha256"] != N10_CENTERS_SHA
        or summary["s0m_checkpoint_sha256"] != WEIGHT_SHA["s0M"]
        or (
            summary["games"],
            summary["paired_scenes"],
            summary["table_seed_blocks"],
            summary["seed_blocks"],
        )
        != (1536, 768, 192, 96)
        or selection["selected_candidate"] != "M"
        or selection["M_passed_all_required_gates"] is not True
        or any(selection[key]["passed"] is not True for key in ("primary", "retention", "product"))
    ):
        raise ValueError(
            "N10 M requires its complete independent DEV qualification and frozen median"
        )
    verify_closed(closed, summary["source_commit"])
    if closed["phase"] != "all" or closed.get("unknown") != [] or closed.get("survivors") != []:
        raise ValueError("N10 must have a complete native exit")
    exact_domain(closed, "dev", 192, 1536)
    check_inventory(summary["inventory"], "dev", 96, prefix=N10.protocol, tables=N10_TABLES)
    return 1536


def validate_n08(arm: str, final: Document, core: Document, incumbent: Document) -> int:
    supplement = final["supplement_games"]
    if (
        (core["games"], core["paired_triplets"], core["table_seed_blocks"]) != (2304, 768, 192)
        or core["protocol"] != N08.protocol
        or core["source_commit"] != final["source_commit"]
        or core["selection"]["core_candidate"] != arm
        or final["core_candidate"] != arm
        or core["selection"]["candidates"][arm]["passed"] is not True
        or final["selected_candidate"] != arm
        or final["replacement_passed"] is not True
        or incumbent["core_candidate"] != arm
        or incumbent["core_summary_sha256"] != final["core_summary_sha256"]
        or incumbent["selected_incumbent"] != final["selected_incumbent"]
    ):
        raise ValueError("N08 needs a complete CORE winner and passing final incumbent comparison")
    check_inventory(core["inventory"], "dev", 48, prefix=N08.protocol)
    plan = incumbent["supplement_plan"]
    if supplement == 0:
        if (
            final["incumbent"],
            final["selected_incumbent"],
            plan["arm"],
            plan["games"],
            plan["status"],
        ) != ("A", "A", "A", 0, "reuse_core_a"):
            raise ValueError("N08 may reuse CORE A only when it is the frozen incumbent")
    elif (
        supplement == 768
        and final["incumbent"] == "H"
        and final["selected_incumbent"] in ("F", "L", "M")
        and (plan["arm"], plan["games"], plan["status"]) == ("H", 768, "registered_matched_h")
        and (final["paired_scenes"], final["table_seed_blocks"]) == (768, 192)
        and final["mixed_positive_lower_95"] is True
        and final["candidate_product_no_higher_than_H"] is True
    ):
        check_inventory(final["supplement_inventory"], "supplement", 48, prefix=N08.protocol)
    else:
        raise ValueError("N08 comparisons against H require all 768 paired games and both gates")
    return 2304 + supplement


def validate_n09(
    summary: Document, closed: Document, admission: Document, incumbent: Document
) -> str:
    decision = summary["selection"]
    base = incumbent["selected_incumbent"]
    if (
        (
            summary["games"],
            summary["paired_scenes"],
            summary["table_seed_blocks"],
            summary["seed_blocks"],
        )
        != (1536, 768, 192, 48)
        or summary["arms"] != ["A", "P"]
        or decision["selected_candidate"] != "P"
        or decision["P_passed_all_required_gates"] is not True
        or any(decision[key]["passed"] is not True for key in ("primary", "retention", "product"))
        or closed["phase"] != "all"
    ):
        raise ValueError("N09 P needs every frozen candidate gate and complete closure")
    if (
        base not in ("A", "M", "Y", "V")
        or (base != "M") != (incumbent["theta"] is None)
        or (admission["selected_incumbent"], summary["selected_incumbent"]) != (base, base)
        or (admission["status"], incumbent["status"]) != ("PASS", "PASS")
        or (admission["protocol"], incumbent["protocol"]) != (N09.protocol, N09.protocol)
        or admission["source_commit"] != summary["source_commit"]
        or any(
            admission[key] != summary[key]
            for key in (
                "execution_manifest_sha256",
                "qualification_sha256",
                "incumbent_selection_sha256",
            )
        )
    ):
        raise ValueError("N09 production and released policy must share one verified frozen base")
    exact_domain(closed, "dev", 192, 1536)
    check_inventory(summary["inventory"], "dev", 48, prefix=N09.protocol)
    return base


def n09_n07_provenance(incumbent: Document) -> tuple[list[str] | None, dict[str, Any]]:
    upstream = incumbent["n07"]
    base = incumbent["selected_incumbent"]
    roots = roots_for(N07.artifact)
    summary, _ = paired_json(roots, N07.summary, upstream["summary_sha256"])
    closed, _ = paired_json(roots, CLOSED, upstream["native_exit_sha256"])
    verify_closed(closed, upstream["source_commit"])
    execution, _ = paired_json(roots, MANIFEST, summary["execution_manifest_sha256"])
    if (
        summary["protocol"] != N07.protocol
        or execution["protocol"] != N07.protocol
        or execution["status"] != "PASS"
        or (summary["source_commit"], execution["source_commit"])
        != (upstream["source_commit"],) * 2
        or summary["selection"]["selected_candidate"] != upstream["candidate"]
        or (base in ("A", "M") and upstream["candidate"] != base)
        or summary["centers_sha256"] != upstream["centers_sha256"]
        or closed["phase"] != "all"
        or closed["generations"] != 24
    ):
        raise ValueError("N09 base depends on the exact closed N07 coefficients and kernel lineage")
    exact_domain(closed, "train", 144, 2880)
    exact_domain(closed, "dev", 128, summary["games"])
    if base != "M":
        return None, execution["sources"]
    validate_n07(summary, closed)
    theta, _ = read_theta(roots, summary, upstream["source_commit"])
    if incumbent["theta"] != theta:
        raise ValueError("N09 base contains different coefficients from its frozen N07 M")
    return theta, execution["sources"]


def verify_n09_ensemble_base(incumbent: Document) -> None:
    upstream = incumbent["n08"]
    roots = roots_for(N08.artifact)
    core, _ = paired_json(roots, CORE_N08, upstream["core_summary_sha256"])
    final, _ = paired_json(roots, N08.summary, upstream["final_summary_sha256"])
    closed, _ = paired_json(roots, CLOSED, upstream["native_exit_sha256"])
    verified_base, _ = paired_json(roots, N08_INCUMBENT, final["incumbent_selection_sha256"])
    base = incumbent["selected_incumbent"]
    verify_closed(closed, upstream["source_commit"])
    if (
        final["protocol"] != N08.protocol
        or (final["source_commit"], core["source_commit"]) != (upstream["source_commit"],) * 2
        or final["core_summary_sha256"] != upstream["core_summary_sha256"]
        or upstream["core_candidate"] != base
        or closed["phase"] != "all"
    ):
        raise ValueError("N09 ensemble base does not bind to a closed N08 replacement")
    validate_n08(base, final, core, verified_base)
    exact_domain(closed, "dev", 192, 2304)
    supplemental = final["supplement_games"]
    exact_domain(closed, "supplement", supplemental // 4, supplemental)


def n09_policy_source(
    study: Study, commit: str, relative: str, sources: Document, prior_sources: Document
) -> tuple[bytes, str]:
    blob = git(study.checkout, "show", f"{commit}:{relative}")
    checkout = within(study.checkout, relative).read_bytes()
    if checkout.replace(b"\r\n", b"\n") != blob:
        raise ValueError(f"N09 packaged source differs from the admitted Git object: {relative}")
    if relative == "experiment_ops/core.py" and relative not in sources:
        return blob, fingerprint(blob)
    recorded = sources[relative] if relative in sources else prior_sources[relative]
    expected = recorded["sha256"] if isinstance(recorded, dict) else recorded
    for data in (checkout, blob, blob.replace(b"\n", b"\r\n")):
        if fingerprint(data) == expected:
            return data, expected
    raise ValueError(f"N09 packaged source differs from the frozen dependency checksum: {relative}")


def read_theta(roots: Roots, summary: Document, commit: str) -> tuple[list[str], HexSha]:
    centers, centers_sha = paired_json(roots, "search/centers.json", summary["centers_sha256"])
    dev_plan, _ = paired_json(roots, "evidence/dev-plan.json", summary["dev_plan_sha256"])
    if (
        centers["source_commit"] != commit
        or centers["protocol"] != N07.protocol
        or (centers["generation_count"], centers["game_count"]) != (24, 2880)
        or set(centers["centers"]) != {"r0", "r1", "r2"}
        or dev_plan["source_commit"] != commit
        or dev_plan["status"] != "PASS"
        or dev_plan["centers_sha256"] != centers_sha
        or dev_plan["arms"] != summary["arms"]
    ):
        raise ValueError("N07 median is not bound to the exact complete training and DEV plan")
    for replica in range(3):
        previous = None
        center = ["0"] * 8
        for generation in range(8):
            scope = f"search/r{replica}/g{generation}"
            receipt, receipt_sha = paired_json(roots, f"{scope}/receipt.json")
            plan, _ = paired_json(roots, f"{scope}/plan.json", receipt["plan_sha256"])
            if (
                receipt["source_commit"] != commit
                or plan["source_commit"] != commit
                or receipt["previous_receipt_sha256"] != previous
                or plan["previous_receipt_sha256"] != previous
                or receipt["center_before"] != center
                or receipt["game_count"] != 120
                or (receipt["replica"], receipt["generation"], len(receipt["rows"]))
                != (replica, generation, 120)
            ):
                raise ValueError("N07 generation lineage is broken or incomplete")
            verify_trained_generation(roots, receipt)
            center = receipt["center_after"]
            previous = receipt_sha
        if (
            previous != centers["final_receipt_sha256"][f"r{replica}"]
            or center != centers["centers"][f"r{replica}"]
        ):
            raise ValueError("N07 center does not bind the terminal generation")
    vectors = tuple(tuple(Fraction(v) for v in centers["centers"][f"r{i}"]) for i in range(3))
    median = [str(sorted(col)[1]) for col in zip(*vectors, strict=True)]
    if (
        len(median) != 8
        or any(abs(value) > 8 for vector in vectors for value in vector)
        or median != centers["median"]
        or median != summary["frozen_centers"]["M"]
        or median != dev_plan["vectors"]["M"]
        or any(
            list(map(str, vector)) != summary["frozen_centers"][f"E{i}"]
            for i, vector in enumerate(vectors)
        )
    ):
        raise ValueError("N07 candidate coefficients differ from the exact coordinate median")
    return median, centers_sha


def verify_trained_generation(roots: Roots, receipt: Document) -> None:
    replica, generation = receipt["replica"], receipt["generation"]
    tables, arms = ("T_S", "T_X"), ("parent", "p0", "m0", "p1", "m1")
    expected = {
        (table, i, seat, arm)
        for table in tables
        for i in range(3)
        for seat in range(4)
        for arm in arms
    }
    found = set()
    checked_blocks = {}
    for row in receipt["rows"]:
        table, index, seat, arm = row["table"], row["seed_index"], row["seat"], row["arm"]
        key = table, index, seat, arm
        if key not in expected or key in found:
            raise ValueError("N07 generation has extra or duplicate game slots")
        found.add(key)
        seed = int(
            fingerprint(f"{N07.protocol}/train/{replica}/{generation}/{index}".encode("ascii"))[
                :15
            ],
            16,
        )
        relative = f"train/r{replica}/g{generation}/{table}/seed{index:02d}.json.gz"
        if (
            row["block_path"] != relative
            or row["seed"] != seed
            or row["plan_sha256"] != receipt["plan_sha256"]
        ):
            raise ValueError("N07 training row is outside the exact scoped seed and plan")
        hashes = (row["block_sha256"], row["block_raw_sha256"])
        if relative in checked_blocks:
            if checked_blocks[relative] != hashes:
                raise ValueError("N07 generation rows disagree on their complete block")
        else:
            payload, _ = pair(roots, relative, hashes[0])
            if fingerprint(gzip.decompress(payload.read_bytes())) != hashes[1]:
                raise ValueError("N07 training block differs after decompression")
            checked_blocks[relative] = hashes
    if found != expected:
        raise ValueError("N07 generation game slots are incomplete")


def n10_frozen_median(
    summary: Document, execution: Document
) -> tuple[list[str], Document, dict[str, bytes]]:
    upstream = execution["n07"]
    expected = {
        "source_commit": summary["n07_source_commit"],
        "centers_sha256": N10_CENTERS_SHA,
        "summary_sha256": summary["n07_summary_sha256"],
        "native_exit_sha256": summary["n07_native_exit_sha256"],
    }
    if any(upstream[key] != value for key, value in expected.items()):
        raise ValueError("N10 result and execution disagree on the N07 source binding")
    roots = roots_for(N07.artifact)
    old, _ = paired_json(roots, N07.summary, upstream["summary_sha256"])
    closed, _ = paired_json(roots, CLOSED, upstream["native_exit_sha256"])
    original_execution, _ = paired_json(roots, MANIFEST, upstream["execution_manifest_sha256"])
    old_commit = upstream["source_commit"]
    verify_closed(closed, old_commit)
    if (
        (old["protocol"], original_execution["protocol"]) != (N07.protocol, N07.protocol)
        or (old["source_commit"], original_execution["source_commit"]) != (old_commit, old_commit)
        or original_execution["status"] != "PASS"
        or original_execution["s0m_checkpoint_sha256"] != WEIGHT_SHA["s0M"]
        or old["centers_sha256"] != N10_CENTERS_SHA
        or old["execution_manifest_sha256"] != upstream["execution_manifest_sha256"]
        or old["dev_plan_sha256"] != upstream["dev_plan_sha256"]
        or tuple(old["frozen_centers"]["M"]) != N10_THETA
        or old["selection"]["selected_candidate"] != "A"
        or (old["games"], old["paired_scenes"], old["table_seed_blocks"]) != (2560, 512, 128)
        or (closed["phase"], closed["generations"]) != ("all", 24)
    ):
        raise ValueError("N10 requires the exact closed N07 study with its original A decision")
    exact_domain(closed, "train", 144, 2880)
    exact_domain(closed, "dev", 128, 2560)
    theta, centers_sha = read_theta(roots, old, old_commit)
    if tuple(theta) != N10_THETA or centers_sha != N10_CENTERS_SHA:
        raise ValueError("N10 inference coefficients differ from the frozen N07 median")
    paths = {
        N10_N07_SUMMARY: (N07.summary, upstream["summary_sha256"]),
        N10_N07_EXIT: (CLOSED, upstream["native_exit_sha256"]),
        N10_N07_EXECUTION: (MANIFEST, upstream["execution_manifest_sha256"]),
        N10_N07_DEV_PLAN: ("evidence/dev-plan.json", upstream["dev_plan_sha256"]),
        N10_CENTERS: ("search/centers.json", N10_CENTERS_SHA),
    }
    return (
        theta,
        original_execution,
        {
            alias: pair(roots, original, fingerprint)[0].read_bytes()
            for alias, (original, fingerprint) in paths.items()
        },
    )


def n10_policy_source(
    commit: str, relative: str, original_execution: Document
) -> tuple[bytes, str]:
    old_commit = original_execution["source_commit"]
    raw = original_execution["sources"][relative]
    expected = raw["sha256"] if isinstance(raw, dict) else raw
    source = within(N07.checkout, relative).read_bytes()
    old_blob = git(N07.checkout, "show", f"{old_commit}:{relative}")
    if (
        fingerprint(source) != expected
        or source.replace(b"\r\n", b"\n") != old_blob
        or git(N10.checkout, "show", f"{commit}:{relative}") != old_blob
    ):
        raise ValueError(f"N10 policy does not match the immutable N07 kernel: {relative}")
    return source, expected


@dataclass(frozen=True)
class Approved:
    descriptor: Document
    inputs: dict[str, bytes]
    native_exit_sha256: HexSha
    execution_manifest_sha256: HexSha
    total_games: int


def qualify(candidate: str, summary_sha: HexSha, native_exit_sha: HexSha) -> Approved:
    study = STUDIES[candidate]
    roots = roots_for(study.artifact)
    summary, _ = paired_json(roots, study.summary, summary_sha)
    closed, _ = paired_json(roots, CLOSED, native_exit_sha)
    commit = summary["source_commit"]
    if summary["protocol"] != study.protocol or re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        raise ValueError("Selection summary is outside the registered research study")
    verify_closed(closed, commit)
    theta = None
    extra = {}
    source_binding = summary
    base = None
    prior_sources = {}
    original_execution = None
    members, policy_files = study.members, study.policy_sources
    if candidate == "N07_M":
        games = validate_n07(summary, closed)
        theta, centers_sha = read_theta(roots, summary, commit)
        extra["evidence/centers.json"] = pair(roots, "search/centers.json", centers_sha)[
            0
        ].read_bytes()
    elif candidate == "N09_P":
        admission, _ = paired_json(roots, N09_ADMISSION, summary["production_admission_sha256"])
        incumbent, _ = paired_json(roots, N09_BASE, summary["incumbent_selection_sha256"])
        base = validate_n09(summary, closed, admission, incumbent)
        theta, prior_sources = n09_n07_provenance(incumbent)
        if base in ("Y", "V"):
            verify_n09_ensemble_base(incumbent)
            members, policy_files = N08.members, (*policy_files, *N08.policy_sources)
        games = summary["games"]
        if summary["checkpoint_sha256"] != {name: WEIGHT_SHA[name] for name in members}:
            raise ValueError("N09 summary model inventory differs from its admitted base policy")
        extra[N09_ADMISSION] = pair(roots, N09_ADMISSION, summary["production_admission_sha256"])[
            0
        ].read_bytes()
        extra[N09_BASE] = pair(roots, N09_BASE, summary["incumbent_selection_sha256"])[
            0
        ].read_bytes()
        extra["experiment_ops/__init__.py"] = git(
            study.checkout, "show", f"{commit}:experiment_ops/__init__.py"
        )
    elif candidate == "N10_M":
        games = validate_n10(summary, closed)
    else:
        core, _ = paired_json(roots, CORE_N08, summary["core_summary_sha256"])
        incumbent, _ = paired_json(roots, N08_INCUMBENT, summary["incumbent_selection_sha256"])
        games = validate_n08(candidate[-1], summary, core, incumbent)
        if closed["phase"] != "all":
            raise ValueError("N08 native closure must cover the whole production study")
        exact_domain(closed, "dev", 192, 2304)
        supplement = summary["supplement_games"]
        exact_domain(closed, "supplement", 192 if supplement else 0, supplement)
        if supplement:
            verify_blocks(roots, summary["supplement_inventory"])
        source_binding = core
        extra["evidence/core-summary.json"] = pair(roots, CORE_N08, summary["core_summary_sha256"])[
            0
        ].read_bytes()
        extra["evidence/incumbent-selection.json"] = pair(
            roots, N08_INCUMBENT, summary["incumbent_selection_sha256"]
        )[0].read_bytes()
    verify_blocks(roots, source_binding["inventory"])
    execution, execution_sha = paired_json(
        roots, MANIFEST, source_binding["execution_manifest_sha256"]
    )
    qualification, _ = paired_json(roots, QUALIFICATION, source_binding["qualification_sha256"])
    if (
        (execution["protocol"], qualification["protocol"]) != (study.protocol, study.protocol)
        or (execution["status"], qualification["status"]) != ("PASS", "PASS")
        or (execution["source_commit"], qualification["source_commit"]) != (commit, commit)
        or qualification["execution_manifest_sha256"] != execution_sha
        or git(study.checkout, "cat-file", "-t", commit).strip() != b"commit"
    ):
        raise ValueError(
            "Qualification, result and native exit differ from the frozen study source"
        )
    if study == N07:
        if execution["s0m_checkpoint_sha256"] != WEIGHT_SHA["s0M"]:
            raise ValueError("N07 checkpoint differs from the frozen s0M")
    elif study == N10:
        admission, _ = paired_json(roots, N09_ADMISSION, summary["production_admission_sha256"])
        if (
            execution["checkpoint_sha256"] != WEIGHT_SHA["s0M"]
            or execution["config_sha256"] != CONFIG_SHA
            or tuple(execution["frozen_theta"]) != N10_THETA
            or execution["teacher"] is not False
            or execution["arms"] != ["A", "M"]
            or execution["budget"]
            != {"dev_games": 1536, "dev_pairs": 768, "table_seed_blocks": 192}
            or qualification.get("real_games", 0) < 2
            or qualification["real_games"] != 2 * qualification["real_pairs"]
            or qualification["real_pairs"] != len(qualification["cases"])
            or qualification["case_source"] != "archived N07 DEV, native rerun of frozen A/M"
            or {case["table"] for case in qualification["cases"]} != set(N10_TABLES)
            or any(
                qualification[key] != summary[key]
                for key in (
                    "n07_source_commit",
                    "n07_summary_sha256",
                    "n07_native_exit_sha256",
                    "centers_sha256",
                    "s0m_checkpoint_sha256",
                    "runner_sha256_lf",
                )
            )
            or admission.get("status") != "PASS"
            or admission["n07"] != execution["n07"]
            or admission["frozen_theta"] != execution["frozen_theta"]
            or any(
                admission.get(key) != summary[key]
                for key in (
                    "protocol",
                    "source_commit",
                    "execution_manifest_sha256",
                    "qualification_sha256",
                )
            )
        ):
            raise ValueError(
                "N10 production and qualification do not match the frozen source and model"
            )
        theta, original_execution, dependencies = n10_frozen_median(summary, execution)
        extra.update(dependencies)
        extra[N09_ADMISSION] = pair(roots, N09_ADMISSION, summary["production_admission_sha256"])[
            0
        ].read_bytes()
    elif execution["checkpoint_sha256"] != WEIGHT_SHA or execution["config_sha256"] != CONFIG_SHA:
        raise ValueError("Frozen ensemble checkpoint weights or shared config differ")
    if study == N09 and (
        qualification["selected_incumbent"] != "A"
        or qualification["checkpoint_sha256"] != {"s0M": WEIGHT_SHA["s0M"]}
        or qualification["changed_pairs"] < 1
        or qualification["real_games"] != 2 * qualification["real_pairs"]
    ):
        raise ValueError(
            "N09 engineering qualification lacks a changed same-seed real Settler pair"
        )
    weights = {
        name: {"path": f"frozen-model/{name}.pt", "sha256": WEIGHT_SHA[name]} for name in members
    }
    model_roots = roots_for(WEIGHT_DIR)
    inputs = {
        row["path"]: pair(model_roots, f"{name}.pt", row["sha256"])[0].read_bytes()
        for name, row in weights.items()
    }
    config = {"path": "frozen-model/ppo_config.json", "sha256": CONFIG_SHA}
    inputs[config["path"]] = pair(model_roots, "ppo_config.json", CONFIG_SHA)[0].read_bytes()
    policy_sources = {}
    for relative in policy_files:
        if original_execution is not None:
            inputs[relative], policy_sources[relative] = n10_policy_source(
                commit, relative, original_execution
            )
            continue
        if study == N09:
            source, expected = n09_policy_source(
                study,
                commit,
                relative,
                execution["sources"],
                prior_sources,
            )
            inputs[relative], policy_sources[relative] = source, expected
            continue
        recorded = execution["sources"][relative]
        expected = recorded["sha256"] if isinstance(recorded, dict) else recorded
        source = within(study.checkout, relative).read_bytes()
        if fingerprint(source) != expected or source.replace(b"\r\n", b"\n") != git(
            study.checkout, "show", f"{commit}:{relative}"
        ):
            raise ValueError(
                f"Policy source differs from frozen study bytes or local Git: {relative}"
            )
        inputs[relative] = source
        policy_sources[relative] = expected
    descriptor = {
        "schema": 1,
        "candidate": candidate,
        "weights": weights,
        "config": config,
        "theta": theta,
        "policy_sources": policy_sources,
        "selection_sha256": summary_sha,
        "source_commit": commit,
        "qualification_scope": (
            "N10 independent teacher-off paired confirmation against raw s0M"
            if study == N10
            else f"{candidate} qualified teacher-off matched four-seat DEV games"
        ),
    }
    if base is not None:
        descriptor["base_policy"] = base
    inputs.update(extra)
    inputs["evidence/selection-summary.json"] = pair(roots, study.summary, summary_sha)[
        0
    ].read_bytes()
    inputs["evidence/native-exit.json"] = pair(roots, CLOSED, native_exit_sha)[0].read_bytes()
    inputs[MANIFEST] = pair(roots, MANIFEST, execution_sha)[0].read_bytes()
    inputs[QUALIFICATION] = pair(roots, QUALIFICATION, source_binding["qualification_sha256"])[
        0
    ].read_bytes()
    return Approved(descriptor, inputs, native_exit_sha, execution_sha, games)


def approved_frontend() -> dict[str, bytes]:
    roots = roots_for(BASELINE_ARTIFACT)
    archive_path, _ = pair(roots, BASELINE_ZIP, BASELINE_ZIP_SHA)
    baseline, _ = pair(roots, "bundle-manifest.json", BASELINE_MANIFEST_SHA)
    manifest = json.loads(baseline.read_bytes())
    if manifest["model_id"] != "s0M" or manifest["ruleset_version"] != "basic-4p-v2":
        raise ValueError("Approved frontend must come from the verified s0M v2 package")
    content = {}
    with zipfile.ZipFile(archive_path) as archive:
        if len(set(archive.namelist())) != len(archive.namelist()) or (
            fingerprint(archive.read("bundle-manifest.json")) != BASELINE_MANIFEST_SHA
        ):
            raise ValueError("Cold s0M archive differs from its verified manifest")
        for record in manifest["files"]:
            relative = record["path"]
            if not (relative.startswith("web/") or relative == BASELINE_CMD):
                continue
            data = archive.read(relative)
            if fingerprint(data) != record["sha256"] or len(data) != record["bytes"]:
                raise ValueError(f"Reviewed frontend or starter bytes differ: {relative}")
            content[relative] = data
    if "web/index.html" not in content or not any(
        name.startswith("web/assets/")
        and name.endswith(".js")
        and b"/api/human-games/model" in value
        for name, value in content.items()
    ):
        raise ValueError("Reviewed frontend does not contain the candidate-aware human page")
    return content


def reviewed_application(commit: str) -> dict[str, bytes]:
    if (
        re.fullmatch(r"[0-9a-f]{40}", commit) is None
        or git(ROOT, "rev-parse", "HEAD").decode().strip() != commit
    ):
        raise ValueError("Human application worktree must be at the exact approved Git commit")
    checked_files = [
        "src",
        "scripts/assemble_qualified_playable.py",
        "scripts/run_qualified_playable.py",
        "scripts/__init__.py",
    ]
    if git(ROOT, "status", "--porcelain", "--untracked-files=all", "--", *checked_files):
        raise ValueError("Reviewed human application or packaging source has pending changes")
    buffer = io.BytesIO(
        git(
            ROOT,
            "archive",
            "--format=zip",
            commit,
            "src/puerto_rico",
            *checked_files[2:],
        )
    )
    with zipfile.ZipFile(buffer) as archive:
        members = {
            entry.filename: archive.read(entry)
            for entry in archive.infolist()
            if not entry.is_dir()
        }
    if "src/puerto_rico/server/qualified_policy.py" not in members:
        raise ValueError("Reviewed human application lacks the qualified opponent provider")
    return members


def launcher(template: bytes, candidate: str, descriptor_sha: str) -> bytes:
    values = {
        b"@QUALIFIED_CANDIDATE@": candidate.encode("ascii"),
        b"@QUALIFIED_DESCRIPTOR_SHA256@": descriptor_sha.encode("ascii"),
    }
    for token, value in values.items():
        if template.count(token) != 1:
            raise ValueError("Checked launcher template does not have a unique candidate handoff")
        template = template.replace(token, value)
    return template


def cold_zip(files: dict[str, bytes]) -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            archive.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=2)
    return stream.getvalue()


def guide(candidate: str, starter: str) -> bytes:
    return (
        f"# 波多黎各四人试玩 · {candidate}\n\n"
        f"双击 {starter}。浏览器会打开本机的 /human 页面。你坐在第一个座位，"
        f"其余三席使用同一个冻结的 {candidate} 策略。\n\n"
        "关闭启动窗口或按 Ctrl+C 停止本机服务。对局保存在本包的 games 目录。"
        "启动器支持 --check 核验包内文件，也支持 --no-browser --port 0 显示临时本机地址。\n\n"
        "随包收据记录与自动对手完成的 DEV 资格。\n"
    ).encode()


def build(candidate: str, summary_sha: str, native_exit_sha: str, app_commit: str) -> Document:
    approved = qualify(candidate, summary_sha, native_exit_sha)
    content = reviewed_application(app_commit)
    content.update(approved_frontend())
    content.update(approved.inputs)
    descriptor = encoded(approved.descriptor)
    descriptor_sha = fingerprint(descriptor)
    content[launch.DESCRIPTOR] = descriptor
    content["run_playable.py"] = launcher(
        content.pop("scripts/run_qualified_playable.py"),
        candidate,
        descriptor_sha,
    )
    slug = candidate.replace("_", "-")
    starter = f"Start-Puerto-Rico-{slug}.cmd"
    content[starter] = content.pop(BASELINE_CMD)
    content["开始使用.md"] = guide(candidate, starter)
    entries = [
        {"path": name, "sha256": fingerprint(data), "bytes": len(data)}
        for name, data in sorted(content.items())
    ]
    manifest = {
        "format": launch.FORMAT,
        "candidate": candidate,
        "application_source_commit": app_commit,
        "study_source_commit": approved.descriptor["source_commit"],
        "descriptor_sha256": descriptor_sha,
        "selection_sha256": summary_sha,
        "native_exit_sha256": native_exit_sha,
        "execution_manifest_sha256": approved.execution_manifest_sha256,
        "frontend_baseline_zip_sha256": BASELINE_ZIP_SHA,
        "ruleset_version": "basic-4p-v2",
        "engine_version": "0.1.0",
        "action_schema_version": 3,
        "observation_schema_version": 2,
        "host": launch.HOST,
        "save_path": "games",
        "loopback_port": launch.PORTS[candidate],
        "human_seat": 0,
        "opponents": [candidate] * 3,
        "file_count": len(entries),
        "size_bytes": sum(len(data) for data in content.values()),
        "files": entries,
    }
    manifest_bytes = encoded(manifest)
    content["bundle-manifest.json"] = manifest_bytes
    output = PROJECT / f"playable-v2-{slug}"
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Immutable new candidate destination already exists: {output}")
    primary, backup = roots_for(f"FINAL_PROJECT_20261214_PLAYABLE_V2_{candidate}")
    archive_name = f"Puerto-Rico-v2-{slug}-DEV.zip"
    archive = cold_zip(content)
    delivery = {
        "status": "ASSEMBLED",
        "candidate": candidate,
        "launcher": str(output / starter),
        "application_source_commit": app_commit,
        "study_source_commit": approved.descriptor["source_commit"],
        "summary_sha256": summary_sha,
        "native_exit_sha256": native_exit_sha,
        "complete_DEV_games": approved.total_games,
        "manifest_sha256": fingerprint(manifest_bytes),
        "archive_sha256": fingerprint(archive),
        "archive": archive_name,
        "main_artifacts": str(primary),
        "backup_artifacts": str(backup),
    }
    # Keep partially staged directories private to the temporary parent until verification succeeds.
    with tempfile.TemporaryDirectory(
        prefix=f"{output.name}-stage-", dir=output.parent
    ) as directory:
        stage = Path(directory) / output.name
        stage.mkdir()
        for relative, data in content.items():
            path = within(stage, relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(stage / "run_playable.py"), "--check"],
            check=True,
            timeout=60,
        )
        for filename, data in (
            ("bundle-manifest.json", manifest_bytes),
            (archive_name, archive),
            ("packaging-receipt.json", encoded(delivery)),
        ):
            publish_bytes(backup / filename, data)
            copy_verified(backup / filename, primary / filename)
        stage.rename(output)
    return delivery


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "build"))
    parser.add_argument("--candidate", choices=tuple(STUDIES), required=True)
    parser.add_argument("--summary-sha256", required=True)
    parser.add_argument("--native-exit-sha256", required=True)
    parser.add_argument("--application-commit")
    args = parser.parse_args()
    if args.action == "build":
        if args.application_commit is None:
            parser.error("--application-commit is required to build")
        result = build(
            args.candidate, args.summary_sha256, args.native_exit_sha256, args.application_commit
        )
    else:
        qualified = qualify(args.candidate, args.summary_sha256, args.native_exit_sha256)
        result = {
            "status": "PASS",
            "candidate": args.candidate,
            "complete_DEV_games": qualified.total_games,
            "descriptor_sha256": fingerprint(encoded(qualified.descriptor)),
        }
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
