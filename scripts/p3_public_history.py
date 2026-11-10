"""Print the P3-A planning manifest without opening assets or dispatching work."""

import json
from typing import Any

from puerto_rico.rl import public_history_spec as spec
from puerto_rico.rl.public_history import CONTRACT, SHAPE


def draft_manifest() -> dict[str, Any]:
    """Values ready to freeze once E6 hands off the machine and P3 qualifies."""
    return {
        "task_id": spec.TASK,
        "state": "PLANNING_ONLY",
        "history_contract": CONTRACT,
        "history_shape": SHAPE,
        "arms": spec.ARMS,
        "parents": spec.PARENTS,
        "ppo": {
            "updates_per_arm_parent": spec.UPDATES,
            "learner_rows_per_update": spec.BARRIERS * 4,
            "semantic_gamma": 1.0,
            "semantic_lambda": 0.95,
            "minibatch_rows": 256,
            "epochs": 4,
        },
        "dev_scenarios_per_table": spec.DEV,
        "test_scenarios_per_table": spec.TEST,
        "physical_attempt_caps": spec.CAPS,
        "required_before_formal_dispatch": (
            "e6_seal_and_independent_exit",
            "p3_run_window_and_absolute_cutoff",
            "p3_local_commit_and_frozen_source_inventory",
            "frozen_parent_and_opponent_shas",
            "holdout_use_audit",
            "native_job_resource_and_f_cold_restore_qualification",
        ),
    }


if __name__ == "__main__":
    print(json.dumps(draft_manifest(), indent=2, sort_keys=True))
