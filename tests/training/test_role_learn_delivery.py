"""Evidence archives preserve bytes and reject damaged or unsafe entry identities."""

import gzip
import hashlib
import io
import json
import tarfile

import pytest
from scripts import role_learn_delivery as delivery


def test_archive_round_trip_and_corrupt_digest(tmp_path, monkeypatch):
    monkeypatch.setattr(delivery, "guard", lambda: None)
    source = tmp_path / "source"
    (source / "unicode_证据").mkdir(parents=True)
    (source / "unicode_证据" / "empty").write_bytes(b"")
    (source / "unicode_证据" / "values.bin").write_bytes(b"\x00False\n\xff")
    archive, manifest = tmp_path / "evidence.tar.gz", tmp_path / "manifest.gz"
    packed = delivery.pack(source, archive, manifest)
    assert packed["files"] == 2
    assert delivery.verify_archive(archive, manifest) == {
        "files": 2,
        "bytes": 8,
        "per_entry_sha256": "PASS",
    }
    with gzip.open(manifest, "rt", encoding="utf8") as stream:
        rows = [json.loads(line) for line in stream]
    rows[-1]["sha256"] = "0" * 64
    broken = tmp_path / "broken.gz"
    with gzip.open(broken, "wt", encoding="utf8") as stream:
        for row in rows:
            stream.write(json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="SHA mismatch"):
        delivery.verify_archive(archive, broken)


def test_archive_rejects_parent_traversal(tmp_path, monkeypatch):
    monkeypatch.setattr(delivery, "guard", lambda: None)
    archive, manifest = tmp_path / "unsafe.tar.gz", tmp_path / "manifest.gz"
    with tarfile.open(archive, "w:gz") as stream:
        info = tarfile.TarInfo("../outside")
        info.size = 1
        stream.addfile(info, io.BytesIO(b"x"))
    with gzip.open(manifest, "wt", encoding="utf8") as stream:
        stream.write(
            json.dumps(
                {"path": "../outside", "bytes": 1, "sha256": hashlib.sha256(b"x").hexdigest()}
            )
            + "\n"
        )
    with pytest.raises(ValueError, match="identity mismatch"):
        delivery.verify_archive(archive, manifest)
