"""Atomic, parameter-order-bound envelope around unchanged cloning mathematics."""

import copy
import random
from typing import Any

import numpy as np
import torch

from scripts.e6_student_learning import Learner as OriginalLearner


class Learner(OriginalLearner):
    def snapshot(self) -> dict[str, Any]:
        value = super().snapshot()
        value["checkpoint_contract"] = "e6-bc-atomic-state-v2"
        value["parameter_order"] = [
            name for name, p in self.model.named_parameters() if p.requires_grad
        ]
        return dict(value)

    def restore(self, value: dict[str, Any]) -> None:
        expected = set(super().snapshot()) | {"checkpoint_contract", "parameter_order"}
        if (
            type(value) is not dict
            or set(value) != expected
            or value["checkpoint_contract"] != "e6-bc-atomic-state-v2"
        ):
            raise ValueError("learner atomic checkpoint schema mismatch")
        order = [name for name, p in self.model.named_parameters() if p.requires_grad]
        if value["parameter_order"] != order or value["identity"] != self.identity:
            raise ValueError("learner checkpoint parameter order or identity mismatch")
        old_rng = (
            torch.get_rng_state(),
            torch.cuda.get_rng_state_all() if self.device == "cuda" else [],
            random.getstate(),
            np.random.get_state(),
        )
        try:
            candidate = OriginalLearner(copy.deepcopy(self.model), self.identity, self.device)
            raw = {
                k: v
                for k, v in value.items()
                if k not in {"checkpoint_contract", "parameter_order"}
            }
            candidate.restore(raw)
            if not all(torch.isfinite(p).all() for p in candidate.model.parameters()):
                raise ValueError("nonfinite recovered model")
        except BaseException:
            torch.set_rng_state(old_rng[0])
            if self.device == "cuda":
                torch.cuda.set_rng_state_all(old_rng[1])
            random.setstate(old_rng[2])
            np.random.set_state(old_rng[3])
            raise
        self.__dict__.update(candidate.__dict__)
