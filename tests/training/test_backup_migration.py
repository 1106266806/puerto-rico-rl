"""Migration refuses damaged/aliased payloads and overlapping roots before cleanup."""

import os

import pytest
from scripts.verify_backup_migration import compare_file, verify


def test_valid_copy_includes_hidden_file_and_inventory(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    for root in (a, b):
        (root / ".hidden").write_bytes(b"model-state")
    row = verify(a, b, tmp_path / "evidence")
    assert row["status"] == "PASS" and row["files"] == 1 and not row["source_deleted"]
    assert (a / ".hidden").exists()


def test_same_size_wrong_payload_is_refused(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_bytes(b"abc")
    b.write_bytes(b"abd")
    with pytest.raises(ValueError, match="SHA"):
        compare_file(a, b)


def test_hardlink_is_not_an_independent_backup(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_bytes(b"state")
    os.link(a, b)
    with pytest.raises(ValueError, match="alias"):
        compare_file(a, b)


def test_overlapping_root_is_refused(tmp_path):
    with pytest.raises(ValueError, match="disjoint"):
        verify(tmp_path, tmp_path / "nested", tmp_path / "evidence")


@pytest.mark.parametrize("gib", [14, 15, 16])
def test_f_reserve_boundary(gib, monkeypatch):
    from types import SimpleNamespace

    from scripts import resume_role_learn_after_storage as storage

    monkeypatch.setattr(storage.shutil, "disk_usage", lambda _: SimpleNamespace(free=gib * 2**30))
    if gib < 15:
        with pytest.raises(OSError, match="F backup reserve"):
            storage.check_f_reserve()
    else:
        assert storage.check_f_reserve() == gib * 2**30
