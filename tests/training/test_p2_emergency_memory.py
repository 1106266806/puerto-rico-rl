"""An emergency checkpoint retains required state, not unwound temporary arrays."""

import types
import weakref

import numpy as np
import pytest

from puerto_rico.rl.expert_pool_p2_train import Trainer


def test_memory_error_drops_unwound_temporaries_before_saving(capsys):
    trainer = Trainer.__new__(Trainer)
    trainer.pre_update = None
    trainer.consistent, trainer.device = True, "cpu"
    trainer.workers = types.SimpleNamespace(broken=False)
    trainer.updates, trainer.phase = 0, "COLLECTING"
    trainer.partial = [np.array([7])]
    reference = {}

    def fail(self, lease, steps):
        temporary = np.ones(1000)
        reference["weak"] = weakref.ref(temporary)
        raise MemoryError("controlled temporary lifetime failure")

    trainer._unit = types.MethodType(fail, trainer)
    trainer.snapshot = lambda: {"partial": trainer.partial}
    saved = []

    def progress(payload, reason):
        assert reference["weak"]() is None
        assert payload["partial"][0][0] == 7
        saved.append(reason)

    with pytest.raises(MemoryError, match="controlled temporary"):
        trainer.unit(None, progress=progress)
    assert saved == ["INTERRUPTED"]
    assert '"optimizer_step_calls": 0' in capsys.readouterr().err
