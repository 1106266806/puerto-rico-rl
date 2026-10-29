"""Copy a dedicated CPU inference runtime; never install into training Python.

This prepares assets only. It neither grants permissions nor starts inference.
The separate LPAC launcher must verify and isolate the resulting package.
"""

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest().upper()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python-root", type=Path, default=Path(sys.base_prefix))
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--model-id", default="F21_r0A")
    parser.add_argument(
        "--checkpoint-sha256",
        default="580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    )
    parser.add_argument(
        "--config-sha256",
        default="A5003F1A2C493C092EA424DFF423B423A3FCA77CB6280DEFB0391EA239984437",
    )
    args = parser.parse_args()
    source = args.python_root.resolve(strict=True)
    target = args.package.resolve()
    provenance = target.with_suffix(".preparation.json")
    if target.exists():
        raise ValueError("Use a new package directory; existing packages are never overwritten")
    if provenance.exists():
        raise ValueError("Existing preparation receipt must not be overwritten")
    if source == target or source in target.parents:
        raise ValueError("Package must be outside the source Python installation")
    checkpoint_hash = sha256(args.checkpoint)
    config_hash = sha256(args.config)
    if checkpoint_hash != args.checkpoint_sha256.upper():
        raise ValueError("Source checkpoint hash differs")
    if config_hash != args.config_sha256.upper():
        raise ValueError("Source config hash differs")
    # This process alone is lowered; no setting on a training process is touched.
    if os.name == "nt":
        import ctypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        if not kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000):
            raise OSError("cannot lower preparation priority")
    runtime = target / "runtime"
    runtime.mkdir(parents=True)
    for path in source.iterdir():
        if path.suffix.lower() in {".exe", ".dll"}:
            shutil.copy2(path, runtime / path.name)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "tests", "test", ".git")
    shutil.copytree(source / "DLLs", runtime / "DLLs", ignore=ignore)
    shutil.copytree(
        source / "Lib",
        runtime / "Lib",
        ignore=shutil.ignore_patterns(
            "site-packages", "__pycache__", "*.pyc", "tests", "test", "idlelib", "tkinter"
        ),
    )
    packages = runtime / "Lib" / "site-packages"
    packages.mkdir()
    names = [
        "numpy",
        "numpy.libs",
        "torch",
        "torchgen",
        "sympy",
        "mpmath",
        "filelock",
        "networkx",
        "jinja2",
        "markupsafe",
        "fsspec",
        "typing_extensions.py",
    ]
    for name in names:
        path = source / "Lib" / "site-packages" / name
        if not path.exists():
            raise FileNotFoundError(f"Required runtime dependency missing: {name}")
        if path.is_dir():
            shutil.copytree(path, packages / name, ignore=ignore)
        else:
            shutil.copy2(path, packages / name)
    # Only model tensors leave the trusted staging process. Training config,
    # optimizer, training seeds and RNG states are not put in the sandbox.
    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        os.environ[key] = "1"
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    checkpoint = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
    assets = target / "assets"
    assets.mkdir()
    weights = assets / "weights.pt"
    torch.save({k: v.detach().cpu() for k, v in checkpoint["model_state"].items()}, weights)
    metadata = {
        "model_id": args.model_id,
        "checkpoint_sha256": checkpoint_hash,
        "config_sha256": config_hash,
        "weights_sha256": sha256(weights),
        "python_version": sys.version,
        "torch_version": torch.__version__,
        "isolation_verified": False,
    }
    provenance.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps({"package": str(target), **metadata}, ensure_ascii=False))


if __name__ == "__main__":
    main()
