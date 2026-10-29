"""Reproduce bounded standalone deployment checks using already downloaded inputs.

No training, downloads, installation, registry edits or modification of our core.
Every subprocess has a timeout. A new evidence directory is created on every run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

EXPECTED = {
    "competition.zip": "8af02c2753a038ce6c68cbb6263066f689bc14c7fa2f94c24f70f6ce95382014",
    "tag.zip": "cbc53beb785fd00aa18dc3783e52db3b27ef76fd205b07e07cc7afd646f10870",
    "evolver.zip": "89fc5870b24112b072c25a6269b1da38c4a03decd38ca3981e10126b91364558",
    "TAG-pytag-v4.0.jar": "5e3ddd8023d4ba76de03cec7fd684f520d11cb09c78ab972fe5e2180f6b9c48f",
    "jdk21.zip": "a4dbaa05fca4bd89d84584e58c459bd732efebb1722af80ab13c6516832004f9",
}


def run_checked(command: list[str], log: Path, cwd: Path, timeout: int) -> None:
    """Keep exact command/output and fail on errors or exhausted time."""
    with log.open("w", encoding="utf-8") as stream:
        stream.write(json.dumps(command, ensure_ascii=False) + "\n")
        stream.flush()
        subprocess.run(
            command, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT, timeout=timeout, check=True
        )


def verify_extraction(archive: Path, destination: Path, suffixes: tuple[str, ...]) -> int:
    """Verify extracted executable inputs against the pinned upstream archive."""
    checked = 0
    with zipfile.ZipFile(archive) as bundle:
        for name in bundle.namelist():
            if not name.endswith(suffixes):
                continue
            target = (destination / name).resolve()
            if not target.is_relative_to(destination.resolve()):
                raise ValueError(f"Archive traversal: {name}")
            if target.read_bytes() != bundle.read(name):
                raise ValueError(f"Extracted input differs from archive: {name}")
            checked += 1
    if checked == 0:
        raise ValueError(f"No executable inputs found in {archive}")
    return checked


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    code = Path(__file__).resolve().parent
    for name, expected in EXPECTED.items():
        with (root / "downloads" / name).open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"Input identity mismatch: {name}")
    verified_python = verify_extraction(
        root / "downloads/competition.zip", root / "sources", (".py",)
    )
    verified_java = verify_extraction(
        root / "downloads/jdk21.zip", root / "runtime", (".exe", ".dll", "/modules")
    )
    out = root / "probes" / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True, exist_ok=False)
    java = root / "runtime/jdk-21.0.13+9/bin"
    jar = root / "downloads/TAG-pytag-v4.0.jar"
    classes = out / "classes"
    classes.mkdir()
    run_checked(
        [
            str(java / "javac.exe"),
            "-encoding",
            "UTF-8",
            "-cp",
            str(jar),
            "-d",
            str(classes),
            str(code / "external_tag/TagSmoke.java"),
        ],
        out / "compile.log",
        code.parent,
        30,
    )
    base = [
        str(java / "java.exe"),
        "-Djava.awt.headless=true",
        "-Xmx512m",
        "-cp",
        str(classes) + ";" + str(jar),
        "TagSmoke",
    ]
    for label, extra in [
        ("tag_random", []),
        ("tag_mcts", [str(code / "external_tag/mcts_smoke.json")]),
    ]:
        run_checked(
            base + [str(out / f"{label}.json")] + extra, out / f"{label}.log", code.parent, 150
        )
    source = root / "sources/PuertoRico_AI_Competition-f533fb258242baa5d11f435d607a83f522819b92"
    for label, extra in [("competition_heuristics", []), ("competition_mcts", ["--mcts"])]:
        run_checked(
            [
                sys.executable,
                str(code / "external_competition_smoke.py"),
                "--source",
                str(source),
                "--output",
                str(out / f"{label}.json"),
                *extra,
            ],
            out / f"{label}.log",
            code.parent,
            150,
        )
    files = sorted(out.glob("*.json"))
    summary = {
        "status": "PASS",
        "scope": "standalone_engineering_only",
        "training_pool_admitted": False,
        "verified_python_sources": verified_python,
        "verified_java_runtime_files": verified_java,
        "checks": {p.stem: json.loads(p.read_text())["status"] for p in files},
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({"evidence": str(out), **summary}, ensure_ascii=False))


if __name__ == "__main__":
    main()
