"""Build an explicit immutable module-source authority before any qualified Python worker."""

from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
from typing import Any

from scripts.f55_context import ENGINEERING, RUN_ROOT, WORKSPACE, read
from scripts.f55_protocol import publish, sha

VERSION = "f52_authenticated_source_router_v1"
PREFIXES = ("scripts", "puerto_rico", "tests", "validation")
EXTENSIONS = {"scripts/f42_context.py", "scripts/train_stage_f40.py", "scripts/stage_f40.py"}


def asset_root() -> Path:
    directory = Path((WORKSPACE / ".git").read_text(encoding="utf-8").strip().split(": ", 1)[1])
    return (
        (directory / (directory / "commondir").read_text(encoding="utf-8").strip()).resolve().parent
    )


def module_name(relative: Path) -> tuple[str, bool]:
    parts = list(relative.with_suffix("").parts)
    package = parts[-1] == "__init__"
    if package:
        parts.pop()
    if not parts or any(not p.isidentifier() for p in parts):
        raise ValueError(f"invalid project module path: {relative}")
    return ".".join(parts), package


def build_manifest(label: str) -> Path:
    if not label.replace("_", "").isalnum():
        raise ValueError("invalid source binding candidate label")
    origin = asset_root()
    inventory = read(RUN_ROOT / "protected_inventory.json")["files"]
    bridge_path = (
        Path("C:/Users/Lenovo/.codex/worktrees/f51-context-preflight-reaudit")
        / WORKSPACE.name
        / "runs/engineering_validation/stage_f51_historical_context_preflight_and_reaudit"
        / "legacy_test_sources.json"
    )
    bridge_record = inventory.get(str(bridge_path))
    if bridge_record is None or sha(bridge_path) != bridge_record["sha256"]:
        raise ValueError("historical raw source authority SHA differs")
    bridge = read(bridge_path)["sources"]
    from scripts.f55_native import capture_command
    from scripts.f55_protocol import env

    extensions = {}
    for name, expected_count in (
        ("scripts/f42_context.py", 20),
        ("scripts/train_stage_f40.py", 10),
    ):
        code, baseline, error = capture_command(
            ["git", "show", "277ca5775a817233ce6c1dcdfe6cd0ba5cbb0c2a:" + name],
            30,
            env(),
        )
        if code:
            raise ValueError(f"extension baseline Git blob unavailable: {error!r}")

        class RemoveNewContext(ast.NodeTransformer):
            count = 0

            def visit_If(self, node: ast.If) -> Any:
                if any(f"F{v}_CONTEXT" in ast.unparse(node.test) for v in range(46, 56)):
                    self.count += 1
                    return None
                return self.generic_visit(node)

        transform = RemoveNewContext()
        current = (WORKSPACE / name).read_bytes()
        stripped = transform.visit(ast.parse(current.decode("utf-8-sig")))
        if transform.count != expected_count or ast.dump(stripped) != ast.dump(
            ast.parse(baseline.decode("utf-8-sig"))
        ):
            raise ValueError(f"inherited default algorithm changed: {name}")
        extensions[name] = dict(
            status="DEFAULT_ALGORITHM_AST_IDENTICAL",
            explicit_context_branches=transform.count,
            current_sha256=sha(WORKSPACE / name),
            base_commit="277ca5775a817233ce6c1dcdfe6cd0ba5cbb0c2a",
            base_blob_sha256=hashlib.sha256(baseline).hexdigest().upper(),
        )
    modules: dict[str, Any] = {}
    namespaces: dict[str, list[str]] = {}
    sources: dict[str, Any] = {}
    for relative_root, prefix in (
        ("scripts", "scripts"),
        ("src/puerto_rico", "puerto_rico"),
        ("tests", "tests"),
        ("validation", "validation"),
    ):
        folder = WORKSPACE / relative_root
        for path in sorted(folder.rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            relative = path.relative_to(WORKSPACE)
            local = path.relative_to(folder)
            if local.parts == ("__init__.py",):
                name, package = prefix, True
            else:
                suffix, package = module_name(local)
                name = prefix + "." + suffix
            historical = origin / relative
            archive = (
                prefix in {"scripts", "puerto_rico"}
                and not relative.as_posix().startswith("src/puerto_rico/server/")
                and relative.as_posix() not in EXTENSIONS
                and historical.is_file()
            )
            selected = historical if archive else path
            raw = selected.read_bytes()
            digest = hashlib.sha256(raw).hexdigest().upper()
            if archive:
                expected = inventory.get(str(selected))
                authenticated = (
                    expected["sha256"] if expected is not None else bridge.get(str(selected))
                )
                if authenticated != digest:
                    raise ValueError(
                        f"archive source not authenticated by inherited inventory: {selected}"
                    )
                if raw.replace(b"\r\n", b"\n") != path.read_bytes().replace(b"\r\n", b"\n"):
                    raise ValueError(f"archive source algorithm differs: {relative}")
            if name in modules:
                raise ValueError(f"duplicate source module: {name}")
            row = dict(
                path=str(selected),
                sha256=digest,
                package=package,
                authority="ARCHIVE_READ_ONLY" if archive else "CURRENT_WORKTREE",
            )
            modules[name] = row
            sources[str(selected)] = dict(sha256=digest, authority=row["authority"])
            chunks = name.split(".")
            for index in range(1, len(chunks)):
                parent = ".".join(chunks[:index])
                location = WORKSPACE / relative_root
                if index > 1:
                    location = location.joinpath(*chunks[1:index])
                namespaces.setdefault(parent, []).append(str(location))
        namespaces.setdefault(prefix, []).append(str(folder))
    for name, locations in namespaces.items():
        if name not in modules:
            modules[name] = dict(namespace=True, locations=sorted(set(locations)))
    runtime = WORKSPACE / "validation/source_provenance.py"
    value = dict(
        version=VERSION,
        managed_prefixes=list(PREFIXES),
        current_root=str(WORKSPACE),
        allowed_source_roots=[str(WORKSPACE), str(origin)],
        native_registration_root=str(ENGINEERING / "source_bootstrap/native"),
        modules=modules,
        source_files=sources,
        bootstrap_runtime=dict(path=str(runtime), sha256=sha(runtime)),
        source_authority_chain={str(bridge_path): sha(bridge_path)},
        explicit_extensions=extensions,
        inherited_inventory_sha256=sha(RUN_ROOT / "protected_inventory.json"),
        normalization_policy="RAW_BYTES_ONLY_FOR_RUNTIME_IDENTITY",
    )
    path = ENGINEERING / "source_binding_candidates" / f"{label}.json"
    publish(path, value)
    return path


def binding_environment(environment: dict[str, str]) -> dict[str, str]:
    official = ENGINEERING / "source_binding_manifest.json"
    requested = os.environ.get("F55_DEV_SOURCE_BINDING")
    if official.exists():
        if requested and Path(requested).resolve() != official.resolve():
            raise ValueError("development binding cannot replace the frozen binding")
        locator = official
    elif requested:
        locator = Path(requested)
        if not locator.resolve().is_relative_to(
            (ENGINEERING / "source_binding_candidates").resolve()
        ):
            raise ValueError("development source binding escapes new output root")
    else:
        # Prepare and manifest construction are not qualification executions.
        return environment
    raw = locator.read_bytes()
    from validation.source_provenance import read_manifest

    digest = hashlib.sha256(raw).hexdigest().upper()
    if official.exists():
        literal = os.environ.get("VALIDATION_SOURCE_BINDING_SHA256")
        if literal is not None and literal != digest:
            raise ValueError("official source binding literal differs")
        frozen = RUN_ROOT / "source_manifest.json"
        if frozen.exists():
            relative = official.relative_to(WORKSPACE).as_posix()
            if read(frozen)["artifacts"].get(relative) != digest:
                raise ValueError("official binding differs from frozen artifact")
    read_manifest(locator, digest)
    if any((WORKSPACE / "__pycache__").glob("sitecustomize.*.pyc")):
        raise ValueError("unbound startup bytecode cache refused")
    boot = WORKSPACE / "validation/process_bootstrap"
    path = environment.get("PYTHONPATH", "").split(os.pathsep)
    path = [str(WORKSPACE), str(WORKSPACE / "src"), str(boot), *path]
    return dict(
        environment,
        PYTHONPATH=os.pathsep.join(dict.fromkeys(p for p in path if p)),
        F55_SOURCE_ROUTING_REQUIRED="1",
        VALIDATION_SOURCE_BINDING_MANIFEST=str(locator),
        VALIDATION_SOURCE_BINDING_SHA256=digest,
    )


def module_for_file(path: Path, workspace: Path = WORKSPACE) -> str:
    relative = path.relative_to(workspace).with_suffix("")
    parts = list(relative.parts)
    if parts[0] == "src":
        parts.pop(0)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def discover_entries(workspace: Path = WORKSPACE) -> dict[str, Any]:
    """Inventory actual spawn/pool callsites plus shared-worker callback closure."""
    entries: list[dict[str, Any]] = []
    unknown: list[dict[str, Any]] = []
    for folder in ("scripts", "tests", "validation"):
        for path in sorted((workspace / folder).rglob("*.py")):
            if path.name in {"f55_provenance.py", "spawn_probe.py"}:
                continue
            tree = ast.parse(path.read_text(encoding="utf-8-sig"))
            parent = {
                child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)
            }
            definitions = {
                n.name
                for n in tree.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            }
            imported: dict[str, str] = {}
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    for alias in node.names:
                        imported[alias.asname or alias.name] = node.module + "." + alias.name
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        imported[alias.asname or alias.name] = alias.name
            module = module_for_file(path, workspace)

            def resolve(
                expr: ast.AST,
                module: str = module,
                definitions: set[str] = definitions,
                imported: dict[str, str] = imported,
            ) -> str | None:
                if isinstance(expr, ast.Name):
                    return (
                        module + "." + expr.id if expr.id in definitions else imported.get(expr.id)
                    )
                if isinstance(expr, ast.Attribute):
                    left = resolve(expr.value)
                    return left + "." + expr.attr if left else None
                return None

            def add(node: ast.Call, expr: ast.AST, kind: str, path: Path = path) -> None:
                target = resolve(expr)
                row = dict(
                    path=path.relative_to(workspace).as_posix(),
                    line=node.lineno,
                    kind=kind,
                    expression=ast.unparse(expr),
                    target=target,
                )
                if target is None:
                    unknown.append(row)
                else:
                    entries.append(row)

            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                if (
                    isinstance(node.func, ast.Attribute)
                    and node.func.attr == "Process"
                    and any(v.startswith("multiprocessing") for v in imported.values())
                ):
                    targets = [k.value for k in node.keywords if k.arg == "target"]
                    if len(targets) != 1:
                        unknown.append(
                            dict(
                                path=str(path.relative_to(workspace)),
                                line=node.lineno,
                                kind="Process",
                                expression="missing_or_positional_target",
                                target=None,
                            )
                        )
                    else:
                        add(node, targets[0], "Process")
                if (
                    isinstance(node.func, ast.Attribute)
                    and node.func.attr in {"submit", "map"}
                    and node.args
                ):
                    cursor: ast.AST | None = node
                    pool = False
                    while cursor in parent:
                        cursor = parent[cursor]
                        if isinstance(cursor, ast.With):
                            for item in cursor.items:
                                call = item.context_expr
                                if (
                                    isinstance(call, ast.Call)
                                    and ast.unparse(call.func).endswith("ProcessPoolExecutor")
                                    and item.optional_vars is not None
                                    and ast.unparse(item.optional_vars)
                                    == ast.unparse(node.func.value)
                                ):
                                    pool = True
                        if isinstance(cursor, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            break
                    if pool:
                        add(node, node.args[0], "ProcessPoolExecutor")
                if ast.unparse(node.func).endswith("supervise_workers"):
                    for keyword in node.keywords:
                        if keyword.arg != "targets":
                            continue
                        expr = keyword.value
                        if isinstance(expr, ast.ListComp):
                            expr = expr.elt
                        values = expr.elts if isinstance(expr, (ast.List, ast.Tuple)) else []
                        # A list comprehension's element is one (callable,args) tuple.
                        pairs = [expr] if isinstance(keyword.value, ast.ListComp) else values
                        for pair in pairs:
                            if isinstance(pair, ast.Tuple) and len(pair.elts) == 2:
                                target = pair.elts[0]
                                if isinstance(target, ast.BoolOp):
                                    for choice in target.values:
                                        if (
                                            isinstance(choice, ast.Name)
                                            and choice.id == "instrument_worker"
                                        ):
                                            # Concrete instrument overrides are inventoried below.
                                            continue
                                        add(node, choice, "supervise_workers_callback")
                                else:
                                    add(node, target, "supervise_workers_callback")
                            else:
                                unknown.append(
                                    dict(
                                        path=str(path.relative_to(workspace)),
                                        line=node.lineno,
                                        kind="supervise_workers_callback",
                                        expression=ast.unparse(expr),
                                        target=None,
                                    )
                                )
                for keyword in node.keywords:
                    if keyword.arg == "instrument_worker" and not (
                        isinstance(keyword.value, ast.Constant) and keyword.value.value is None
                    ):
                        add(node, keyword.value, "instrument_worker_override")
    targets = sorted({row["target"] for row in entries})
    return dict(
        status="PASS" if not unknown else "UNKNOWN_ENTRYPOINTS_REFUSED",
        entries=entries,
        targets=targets,
        unknown=unknown,
    )


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("build", "inventory"))
    parser.add_argument("--label", default="candidate01")
    args = parser.parse_args()
    if args.mode == "build":
        print(json.dumps(dict(path=str(build_manifest(args.label)))))
    else:
        value = discover_entries()
        publish(ENGINEERING / f"spawn_inventory_{args.label}.json", value)
        print(json.dumps(value, ensure_ascii=True))
        if value["unknown"]:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
