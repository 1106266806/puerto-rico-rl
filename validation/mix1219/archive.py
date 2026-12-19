"""Verify the completed experiment bundle from independent bytes, without model files."""

from __future__ import annotations

import gzip
import io
import json
import zipfile
from pathlib import Path
from typing import Any

from verify import BASE, CODE, CUP, ROOT, get, ranking, sha, verify


def inspect_bundle(raw: bytes) -> dict[str, Any]:
    with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
        verify(bundle.testzip() is None, "corrupt archive")
        names = bundle.namelist()
        verify(
            len(names) == len(set(names)) and all(".." not in Path(f).parts for f in names), "paths"
        )
        done = json.loads(bundle.read("cup/done.json"))
        report = json.loads(bundle.read("summary/summary.json"))
        verify(done["total"] == report["meta"]["total"] == done["blocks"] * 80, "wrong total")
        count = 0
        for k in range(done["blocks"]):
            base = f"cup/set{k:02d}/"
            commit = bundle.read(base + "commit.json")
            verify(
                json.loads(bundle.read(f"audit/set{k:02d}.json"))["commit"] == sha(commit),
                "hash mismatch",
            )
            for uid, digest in json.loads(commit)["hashes"].items():
                data = bundle.read(base + uid + ".json.gz")
                verify(sha(data) == digest, "raw receipt")
                info = json.loads(gzip.decompress(data))
                verify(uid == info["spec"]["uid"] and ranking(info["board"]) == info["groups"], uid)
                count += 1
        verify(count == done["total"], "archive count mismatch")
        return dict(total=count, files=len(names), length=len(raw), sha256=sha(raw))


def save() -> None:
    results = get(CUP / "job/closed.json")
    verify(
        results["empty"] and results["exit_code"] == 0 and (CUP / "done.json").is_file(), "unsealed"
    )
    dest = Path("F:/puertorico/PuertoRicoArtifactBackup") / CODE
    verify(dest.parent.is_dir() and not dest.parent.is_junction(), "backup path")
    dest.mkdir(exist_ok=True)
    verify(not dest.is_junction() and not dest.is_symlink(), "backup link")
    target = dest / "mixed-cup.zip"
    if not target.exists():
        tmp = dest / "mixed-cup.part"
        with zipfile.ZipFile(
            tmp, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=3
        ) as archive:
            for folder in ("probe1", "probe2", "cup", "audit", "following", "summary"):
                for f in sorted((BASE / folder).rglob("*")):
                    if f.is_file():
                        verify(
                            not f.is_symlink()
                            and f.suffix in {".gz", ".json", ".csv", ".md", ".log"},
                            "unexpected file",
                        )
                        archive.write(f, f.relative_to(BASE).as_posix())
            for f in [
                ROOT / "prompts/prompt263_MIXED_CUP.md",
                ROOT / "reports/report319_MIXED_CUP_DESIGN.md",
                ROOT / "reports/report320_MIXED_CUP_RESULTS.md",
                ROOT / "reports/evidence/land317/locked.json",
                ROOT / "reports/evidence/mix1219/summary.json",
                *sorted((ROOT / "research/mix1219").glob("*.py")),
                *sorted((ROOT / "validation/mix1219").glob("*.py")),
            ]:
                archive.write(f, "source/" + f.relative_to(ROOT).as_posix())
        inspect_bundle(tmp.read_bytes())
        tmp.rename(target)
    print(inspect_bundle(target.read_bytes()))


if __name__ == "__main__":
    save()
