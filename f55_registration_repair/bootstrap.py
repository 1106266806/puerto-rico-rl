"""Load every continuation module from the verified literal byte manifest."""

from __future__ import annotations

import hashlib
import importlib.abc
import importlib.machinery
import importlib.util
import json
import runpy
import sys
from pathlib import Path
from typing import Any


class VerifiedSource(importlib.machinery.SourceFileLoader):
    def __init__(self, fullname: str, filename: str, expected: str) -> None:
        super().__init__(fullname, filename)
        self.expected = expected

    def get_code(self, fullname: str) -> Any:
        raw = Path(self.path).read_bytes()
        if hashlib.sha256(raw).hexdigest().upper() != self.expected:
            raise ImportError("continuation module raw SHA differs: " + fullname)
        return compile(raw, self.path, "exec", dont_inherit=True)


class VerifiedFinder(importlib.abc.MetaPathFinder):
    def __init__(self, root: Path, files: dict[str, str]) -> None:
        self.root = root
        self.files = files

    def find_spec(self, fullname: str, path: Any = None, target: Any = None) -> Any:
        if fullname != "f55_registration_repair" and not fullname.startswith(
            "f55_registration_repair."
        ):
            return None
        relative = fullname.replace(".", "/")
        candidates = [relative + "/__init__.py", relative + ".py"]
        for name in candidates:
            if name in self.files:
                file = self.root / name
                return importlib.util.spec_from_file_location(
                    fullname,
                    str(file),
                    loader=VerifiedSource(fullname, str(file), self.files[name]),
                    submodule_search_locations=[str(file.parent)]
                    if name.endswith("/__init__.py")
                    else None,
                )
        raise ImportError("unbound continuation module: " + fullname)


def main() -> None:
    if len(sys.argv) < 4:
        raise ValueError("explicit continuation manifest literal and mode required")
    manifest, literal, *arguments = sys.argv[1:]
    raw = Path(manifest).read_bytes()
    if hashlib.sha256(raw).hexdigest().upper() != literal:
        raise ValueError("continuation manifest raw SHA differs")
    value = json.loads(raw)
    files = value["files"]
    root = Path(__file__).resolve().parents[1]
    for name in files:
        path = Path(name)
        if (
            path.is_absolute()
            or ".." in path.parts
            or not (root / path).resolve().is_relative_to(root)
        ):
            raise ValueError("continuation source escaped manifest root")
    sys.meta_path.insert(0, VerifiedFinder(root, files))
    sys.argv = [str(root / "f55_registration_repair/entry.py"), *arguments]
    runpy.run_module("f55_registration_repair.entry", run_name="__main__", alter_sys=False)


if __name__ == "__main__":
    main()
