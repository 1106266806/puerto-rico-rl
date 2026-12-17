"""No game, model, training entry point or network is required for this check."""

from pathlib import Path
from shutil import copyfile

import pytest
from scripts.check_training_rules import BASELINE, ROOT, inventory, verify


def test_simulator_is_pinned_and_detects_drift(tmp_path: Path) -> None:
    sources = inventory(ROOT)
    assert len(sources) == 18
    for name in sources:
        dest = tmp_path / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        copyfile(ROOT / name, dest)
    engine = tmp_path / "src/puerto_rico/core/engine.py"
    contents = engine.read_bytes().replace(b"\r\n", b"\n")
    for data in (contents, contents.replace(b"\n", b"\r\n")):
        engine.write_bytes(data)
        assert verify(ROOT, tmp_path) == BASELINE
    engine.write_bytes(contents + b"\n# same version, different code\n")
    with pytest.raises(ValueError, match="engine.py"):
        verify(ROOT, tmp_path)
    with pytest.raises(ValueError, match="drifted"):
        verify(tmp_path, tmp_path)
    engine.write_bytes(contents)
    extra = engine.with_name("another_rule.py")
    extra.write_bytes(b"")
    with pytest.raises(ValueError, match="another_rule"):
        verify(ROOT, tmp_path)
