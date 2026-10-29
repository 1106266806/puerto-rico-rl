"""Inventory downloaded external opponents; extract Evolver without running VBA."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    manifest = []
    for path in sorted((root / "downloads").iterdir()):
        if path.is_file():
            with path.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
            manifest.append(
                {
                    "file": str(path.relative_to(root)),
                    "bytes": path.stat().st_size,
                    "sha256": digest,
                }
            )
    (root / "downloads_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    import xlrd
    from oletools.olevba import VBA_Parser

    workbook = root / "sources/evolver/PuertoRicoEvolver_1.52_020205.xls"
    output = root / "evolver_inspection"
    output.mkdir(exist_ok=True)
    vba = VBA_Parser(str(workbook))
    modules = []
    try:
        for _, _, name, code in vba.extract_macros():
            target = output / Path(name).name
            target.write_text(code.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
            modules.append({"name": name, "lines": len(code.splitlines())})
    finally:
        vba.close()
    book = xlrd.open_workbook(str(workbook))
    sheets = []
    for sheet in book.sheets():
        sheets.append(
            {
                "name": sheet.name,
                "rows": sheet.nrows,
                "columns": sheet.ncols,
                "preview": [sheet.row_values(row)[:10] for row in range(min(12, sheet.nrows))],
            }
        )
    (output / "inventory.json").write_text(
        json.dumps({"modules": modules, "sheets": sheets}, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "archives": manifest,
                "modules": modules,
                "sheets": [{k: s[k] for k in ("name", "rows", "columns")} for s in sheets],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
