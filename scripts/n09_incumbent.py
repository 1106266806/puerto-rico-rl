"""Bind the N09 base to the fully evaluated N07 and N08 selection chain."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from experiment_ops.core import Refused

import n08_ensemble_games as n08
import n08_ensemble_summary as ensemble_summary
import n08_incumbent as previous

PROTOCOL = "pr-final-20261202-settler-capacity-n9"
STUDY_ID = "FINAL_PROJECT_20261214_N09_SETTLER_CAPACITY"
ROOTS = tuple(
    Path(base) / STUDY_ID
    for base in ("D:/PuertoRicoArtifacts", "F:/puertorico/PuertoRicoArtifactBackup")
)
SELECTION_PATH = Path("evidence/incumbent-selection.json")


def assert_domain(proof: dict[str, Any], domain: str, blocks: int, games: int) -> None:
    expected = {"complete_double_blocks": blocks, "actual_complete_games": games}
    if proof.get("domain_totals", {}).get(domain) != expected:
        raise Refused(f"N09 base requires complete N08 {domain} closure")


def resolve_incumbent() -> dict[str, Any]:
    """Resolve the same production H for both arms after both earlier studies close."""
    n06, n06_sha, n06_exit_sha = previous._finished_n06()
    if n06["selection"]["selected_candidate"] is not None:
        raise Refused("N09 requires the locally established N06 original-s0M incumbent")
    context, n07, n07_sha, n07_exit_sha = previous._finished_n07(n06, n06_sha, n06_exit_sha)
    initial = n07["selection"]["selected_candidate"]
    if initial not in ("A", "M"):
        raise Refused("N07 selection is outside the registered N09 base identities")

    exit_row, n08_exit_sha = previous._clean_exit(n08.ROOTS)
    core, core_sha = ensemble_summary.read_verified_core()
    n08_context = n08.load_context()
    core_binding = n08_context.binding()
    if (
        exit_row.get("phase") != "all"
        or exit_row["source_commit"] != core["source_commit"]
        or any(core[key] != core_binding[key] for key in ensemble_summary.BINDING_KEYS)
        or not previous._inventory_matches(
            core["inventory"],
            {
                (table, index): n08.schedule(table, index, 0)["seed"]
                for table in n08.TABLES
                for index in range(len(n08.SEEDS))
            },
        )
    ):
        raise Refused("N08 CORE does not match closed production inputs")
    assert_domain(exit_row, "dev", 192, 2304)

    chosen = initial
    final_sha = None
    winner = core["selection"]["core_candidate"]
    if winner is None:
        assert_domain(exit_row, "supplement", 0, 0)
    else:
        incumbent, selection_sha = previous.load_frozen_incumbent(core_roots=n08.ROOTS)
        final, final_sha = previous._dual(n08.ROOTS, ensemble_summary.FINAL_PATH)
        supplemental_games = incumbent.supplement_plan["games"]
        assert_domain(exit_row, "supplement", supplemental_games // 4, supplemental_games)
        if (
            incumbent.selected != initial
            or final["source_commit"] != core["source_commit"]
            or final["core_summary_sha256"] != core_sha
            or final["incumbent_selection_sha256"] != selection_sha
            or final["core_candidate"] != winner
            or final["selected_incumbent"] != initial
            or final["supplement_games"] != supplemental_games
        ):
            raise Refused("N08 final comparison is outside the complete frozen incumbent")
        if supplemental_games == 768:
            lower_positive = final["mixed_rank_improvement"]["interval_95"][0] > 0
            product = final["product_macro"]["arms"]
            product_retained = product[winner]["mean_rank"] <= product["H"]["mean_rank"]
            passes = lower_positive and product_retained
            expected_selection = winner if passes else "H"
            if (
                final["mixed_positive_lower_95"] != lower_positive
                or final["candidate_product_no_higher_than_H"] != product_retained
                or final["replacement_passed"] != passes
            ):
                raise Refused("N08 final evidence does not reproduce its replacement condition")
        elif supplemental_games == 0 and initial == "A":
            passes = True
            expected_selection = winner
        else:
            raise Refused("N08 final comparison has an unsupported supplement size")
        if (
            final["selected_candidate"] != expected_selection
            or final["replacement_passed"] != passes
        ):
            raise Refused("N08 selection differs from the fixed final comparison")
        if passes:
            chosen = winner

    if context.centers is None:
        raise Refused("N09 requires the full N07 coefficient lineage")
    return {
        "schema": 1,
        "status": "PASS",
        "protocol": PROTOCOL,
        "selected_incumbent": chosen,
        "theta": list(context.centers["M"]) if chosen == "M" else None,
        "n06_summary_sha256": n06_sha,
        "n06_native_exit_sha256": n06_exit_sha,
        "n07": {
            "candidate": initial,
            "source_commit": n07["source_commit"],
            "summary_sha256": n07_sha,
            "native_exit_sha256": n07_exit_sha,
            "centers_sha256": n07["centers_sha256"],
        },
        "n08": {
            "core_candidate": winner,
            "source_commit": core["source_commit"],
            "core_summary_sha256": core_sha,
            "final_summary_sha256": final_sha,
            "native_exit_sha256": n08_exit_sha,
        },
    }


def load_frozen_incumbent(expected: str | None = None) -> tuple[dict[str, Any], str]:
    """Read the exact mirrored selection and reproduce it from registered results."""
    locked, fingerprint = previous._dual(ROOTS, SELECTION_PATH, expected)
    if locked != resolve_incumbent():
        raise Refused("N09 frozen base differs from the complete N07/N08 outcome")
    return locked, fingerprint
