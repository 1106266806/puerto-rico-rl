"""Build a local standalone Python Evolver from the verified original XLS."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any

from .compiler import Compiler, parse_modules
from .runtime import Engine

WORKBOOK_SHA256 = "8cf466a3eadc6d1c211e7123ab31fc74865bb5688faa1fde75b2d19b515cf9ab"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(workbook: Path) -> tuple[dict[str, str], dict[str, list[list[Any]]]]:
    if digest(workbook) != WORKBOOK_SHA256:
        raise ValueError("Input is not the audited Evolver 1.52 workbook")
    import xlrd  # type: ignore[import-untyped]
    from oletools.olevba import VBA_Parser  # type: ignore[import-not-found]

    parser = VBA_Parser(str(workbook))
    try:
        sources = {
            name: text.replace("\r\n", "\n")
            for _, _, name, text in parser.extract_macros()
            if name in ("Main.bas", "Computer_Player.bas", "Many_Plays.bas")
        }
    finally:
        parser.close()
    book = xlrd.open_workbook(str(workbook))
    sheets = {
        sheet.name: [sheet.row_values(r) for r in range(sheet.nrows)] for sheet in book.sheets()
    }
    return sources, sheets


def build(workbook: Path, output: Path) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=False)
    sources, sheets = extract(workbook)
    globals_, procedures = parse_modules(sources)
    procedures = [
        p for p in procedures if p.module != "Many_Plays.bas" or p.name == "play_one_game"
    ]
    globals_ = [d for d in globals_ if d.name not in ("strdna", "intdna_scores")]
    source, mapping = Compiler(globals_, procedures).compile()
    (output / "evolver_generated.py").write_text(source, encoding="utf-8")
    (output / "sheets.json").write_text(json.dumps(sheets, ensure_ascii=False), encoding="utf-8")
    (output / "source_map.json").write_text(json.dumps(mapping), encoding="utf-8")
    manifest = {
        "author": "Tony Mitton",
        "version": "1.52 (2005-02-02)",
        "workbook_sha256": digest(workbook),
        "training_pool_admitted": False,
        "scope": "legacy_gameplay_and_evolved_decisions_no_forms_or_breeding",
        "files": {
            name: digest(output / name)
            for name in ("evolver_generated.py", "sheets.json", "source_map.json")
        },
        "procedures": [p.name for p in procedures],
        "tool_sha256": {p.name: digest(p) for p in sorted(Path(__file__).parent.glob("*.py"))},
        "source_sha256": {
            name: hashlib.sha256(text.encode("utf-8")).hexdigest() for name, text in sources.items()
        },
    }
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def load(output: Path, seed: int = 0, tape: list[float] | None = None) -> Engine:
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    for name, expected in manifest["files"].items():
        if digest(output / name) != expected:
            raise ValueError(f"Generated asset changed: {name}")
    spec = importlib.util.spec_from_file_location(
        "evolver_generated", output / "evolver_generated.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError("Cannot load generated Python source")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return Engine(
        module, json.loads((output / "sheets.json").read_text(encoding="utf-8")), seed, tape
    )


def prepare(engine: Engine, players: int = 4) -> None:
    if players not in (3, 4, 5):
        raise ValueError("Legacy Evolver supports 3, 4 or 5 players")
    engine.call("initial_setup")
    engine.globals["intplayer_count"].set(players)
    engine.globals["blndisplay_results"].set(False)
    for i in range(1, 6):
        engine.globals["strplayers"].ref([i, 1]).set("External port")
        engine.globals["strplayers"].ref([i, 2]).set("C")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(json.dumps(build(args.workbook.resolve(), args.output.resolve()), indent=2))


if __name__ == "__main__":
    main()
