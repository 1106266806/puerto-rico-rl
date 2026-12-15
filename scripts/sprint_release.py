"""Portable, read-only experiment snapshot for the course evidence archive."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import sprint_benchmark as benchmark
import sprint_core as core
import sprint_examples as scene
import sprint_figures as figures
import sprint_mill as mill
import sprint_tables as tables
from n09_random_evolver import require
from sprint_core import ROOT, store
from sprint_tables import required as read

OUT = ROOT / "reports" / "evidence"
FILES = list(
    dict.fromkeys(
        tables.arena.FILES
        + benchmark.FILES
        + mill.FILES
        + [
            "scripts/sprint_release.py",
            "scripts/sprint_examples.py",
            "scripts/sprint_confirmation.py",
            "prompts/prompt245_INDEPENDENT_PPO_REPLICATION.md",
            "scripts/sprint_tables.py",
            "scripts/sprint_switch.py",
            "scripts/sprint_figures.py",
            "scripts/sprint_dashboard.html",
            "scripts/sprint_probability.html",
            "scripts/sprint_forecast_transfer.py",
            "scripts/sprint_diagnosis.py",
            "scripts/sprint_inference.py",
            "scripts/sprint_robust.py",
            "scripts/sprint_recheck.py",
        ]
    )
)
TZ = timezone(timedelta(hours=8))
TYPES = ["Plain", "Public", "Elite", "Repeat", "Distill"]
FLAT = ["split", "index", "seed", "seat", "arm", "rank", "win", "vp", "margin", "terminal"]
DIRECT = [
    "index",
    "group",
    "case",
    "seed",
    "seat",
    "arm",
    "rank",
    "win",
    "vp",
    "margin",
    "terminal",
]


def evidence(key: str) -> dict:
    return read("evidence/" + key)["result"]


def encode(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False) + "\n"
    ).encode()


def csv_bytes(rows: list, columns: list) -> bytes:
    handle = io.StringIO(newline="")
    writer = csv.DictWriter(handle, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for r in rows:
        require(set(r) == set(columns), "incomplete CSV")
        writer.writerow(r)
    return handle.getvalue().encode()


def insert(path: str, token: str, data: dict) -> bytes:
    template = (ROOT / "scripts" / path).read_text(encoding="utf-8")
    require(template.count(token) == 1, "data insertion")
    inline = encode(data).decode().strip().replace("<", r"\u003c")
    return template.replace(token, inline).encode()


def timing() -> dict:
    """Count process windows. Parallel windows overlap in time."""
    root = store.ROOTS[1] / core.RUN
    all_runs = []
    for path in sorted((root / "control").glob("*/*.json.gz")):
        label = path.parent.name
        obj = read(path.relative_to(root).as_posix().removesuffix(".json.gz"))
        if label == "evidence":
            continue
        require(obj["closed"] and obj["started"] <= obj["finished"] <= core.END, "unsafe shutdown")

        def stamp(x: float) -> str:
            return datetime.fromtimestamp(x, tz=TZ).isoformat(timespec="seconds")

        all_runs.append(
            dict(
                stage=label,
                command=obj["command"],
                began=stamp(obj["started"]),
                ended=stamp(obj["finished"]),
                duration_s=round(obj["finished"] - obj["started"], 2),
                exit_code=obj["exit_code"],
            )
        )
    all_runs.sort(key=lambda x: x["began"])
    attempts = Counter(d["stage"] for d in all_runs)
    require(
        all(
            next(row for row in reversed(all_runs) if row["stage"] == k)["exit_code"] == 0
            for k in attempts
        ),
        "unresolved execution",
    )
    return dict(
        first=all_runs[0]["began"],
        last=max(r["ended"] for r in all_runs),
        jobs=all_runs,
        note="Jobs overlap. Cache and reference evaluation resumed after interruptions.",
    )


def bc_history() -> dict:
    obj = {}
    for arm in TYPES:
        row = read("bc/" + arm + "/done")
        require(
            row["train"] == 445070
            and row["dev"] == 3995
            and row["best"] == min(row["history"], key=lambda r: r["dev_ce"]),
            "BC identity",
        )
        require(row["policy"] == read("selection")["policies"][arm], "wrong policy")
        if arm == "Distill":
            for k, v in row["by_kind"].items():
                if "train" not in v:
                    v["train"] = obj["Elite"]["by_kind"][k]["train"]
        obj[arm] = row
    return obj


def new_tables() -> tuple:
    """Recheck the eligibility and summaries of a three-way intervention from raw receipts."""
    data = read("mill/done")
    selected = read("mill/schedule")
    require(mill.digest(selected) == data["schedule_sha"], "schedule digest")
    rows = []
    report = []
    for case in selected["cases"]:
        row = mill.compact(case, data["parent"], read(mill.path(case)))
        rows.append(row)
        for a in "MAP":
            g = row[a]
            record = tables.flat("mill", a, dict(g, spec=row["spec"]))
            report.append(
                dict(
                    record, original=row["original"], round=row["round"], input_sha=row["input_sha"]
                )
            )
    require(
        mill.digest(rows) == data["outcomes_sha"] and mill.compare(rows) == data["results"],
        "matched buildings",
    )
    return data, report


def base() -> dict:
    selected = read("selection")
    chosen = selected["winner"]
    candidate = read("candidate/verified")
    require(
        chosen["arm"] == "Elite"
        and chosen == candidate["source"]
        and store.sha(store.pair(candidate["path"])) == candidate["sha"],
        "invalid export",
    )
    bc = bc_history()
    ppo = read("audit/ppo")
    require(len(ppo["steps"]) == 16 and ppo["parent"] == chosen, "PPO audit")
    ppo_rows = [
        {k: v for k, v in row.items() if k not in ("hashes", "ranks", "rewards")}
        for row in ppo["steps"]
    ]
    cache = read("cache/done")
    primary = evidence("primary")
    return dict(
        run=core.RUN,
        winner=chosen["arm"],
        parent=ppo["parent"]["arm"],
        models=tables.MODELS,
        candidate=candidate,
        dev=selected["results"],
        blind=primary["data"],
        cases=primary["examples"],
        transfer=evidence("transfer")["data"],
        arena=evidence("arena")["data"],
        bc=bc,
        ppo=ppo_rows,
        preference=read("pref/done"),
        calibration=read("calibration/result"),
        forecast=evidence("forecast"),
        intervention=evidence("diagnosis"),
        samples=dict(
            teacher_tables=1028,
            train=cache["train"],
            validation=cache["dev"],
            excluded_forced=cache["forced"],
            ppo_games=256,
            ppo_choices=sum(r["n"] for r in ppo_rows),
            ppo_updates=sum(r["steps"] for r in ppo_rows),
        ),
        policies=dict(dev=selected["policies"], blind=read("result")["policies"]),
        design=dict(
            official="blind",
            selection="dev",
            secondary=["transfer", "arena", "ablation", "swap", "replacement"],
            action="Legal argmax including passes. Forced actions excluded from imitation.",
            sign="Reference rank minus candidate rank. Positive favors candidate.",
            first="Joint winners share one unit. Rank includes endgame tie-breakers.",
            margin="Focal VP minus mean of the other three VP totals.",
            rows="Main table Evolver rows in ascending absolute seat order, excluding focal.",
            unit="Paired scenario by seat. Direct play uses 48 groups of four games.",
            population="Three random Evolver 1.52 opponents for main test. No human subjects.",
            repeated="Common 256 scenarios for ablations. Mill reuses intervention openings.",
            application="Research candidate only. No simulator or default policy change.",
        ),
    )


def render_pages(d: dict) -> dict:
    main = {
        k: d[k]
        for k in (
            "models",
            "parent",
            "winner",
            "blind",
            "dev",
            "transfer",
            "arena",
            "bc",
            "ppo",
            "cases",
            "ablation",
            "swap",
            "replacement",
            "confirmation",
        )
        if k in d
    }
    probability = {
        k: d[k] for k in ("calibration", "forecast", "intervention", "mill", "examples") if k in d
    }
    outputs = {
        "report303_dashboard.html": insert("sprint_dashboard.html", "__SPRINT_DATA__", main),
        "report303_probability.html": insert(
            "sprint_probability.html", "__PROBABILITY_DATA__", probability
        ),
    }
    for path, svg in figures.render(d).items():
        require(ET.fromstring(svg).tag.endswith("svg") and path.startswith("report303_"), "figure")
        outputs[path] = (svg.rstrip() + "\n").encode()
    return outputs


def paired_preferences() -> list:
    out = []
    for i in range(768):
        game = read(f"pairs/{i:04d}")
        spec = game["base"]["spec"]
        event = game["event"]
        require(game["alternate"]["spec"] == spec and i == spec["index"], "preference alignment")
        for arm in ("base", "alternate"):
            out.append(
                dict(
                    tables.flat("pair", arm, game[arm]),
                    kind=event["kind"],
                    gap=event["gap"],
                    subset="train" if i < 640 else "valid",
                    base_id=event["base_key"],
                    alternative_id=event["alternate_key"],
                )
            )
    return out


def archive(files: dict) -> bytes:
    """Produce a deterministic small bundle, excluding all weights and raw game logs."""
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as z:
        for k, v in sorted(files.items()):
            info = zipfile.ZipInfo(k, (2026, 12, 15, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, v)
    result = stream.getvalue()
    with zipfile.ZipFile(io.BytesIO(result)) as z:
        require(
            z.testzip() is None
            and set(z.namelist()) == set(files)
            and all(z.read(k) == v for k, v in files.items()),
            "archive",
        )
    return result


def build() -> dict:
    core.guard(seconds=85)
    d = base()
    d["examples"] = scene.examples(d["forecast"])
    records = []
    for arm in read("selection")["arms"]:
        for game in read("audit/dev/" + arm)["games"]:
            records.append(tables.flat("dev", arm, game))
    for name in ("primary", "transfer", "ablate", "switch"):
        group = evidence(name)
        records += group["rows"]
        if name in ("ablate", "switch"):
            d[{"ablate": "ablation", "switch": "swap"}[name]] = group["data"]
    ar = []
    for g in evidence("arena")["rows"]:
        for a, v in g["grades"].items():
            ar.append(
                dict(
                    index=g["index"],
                    group=g["group"],
                    case=g["case"],
                    seed=g["seed"],
                    terminal=g["terminal"],
                    arm=a,
                    **v,
                )
            )
    d["arena_schedule"] = [
        {k: g[k] for k in ("index", "group", "case", "seed", "lineup", "row")}
        for g in evidence("arena")["rows"]
    ]
    comp = read(benchmark.KEY + "/done")
    cases = benchmark.verify(benchmark.plans(), comp["policies"])
    d["replacement"] = comp["results"]
    for case in cases:
        require(
            case["E"]["replacement_row"] == case["S"]["replacement_row"], "teacher replacement row"
        )
        records.extend(tables.flat(benchmark.KEY, a, case[a]) for a in ("S", "E"))
    d["replaced_rows"] = [c["E"]["replacement_row"] for c in cases]
    confirmation = store.record("ppo_replication/done")
    if confirmation is not None:
        require(
            confirmation["reference"] == comp["policies"]["S"]
            and confirmation["challenger"] == d["policies"]["dev"]["P256"],
            "longer PPO policy identity",
        )
        d["confirmation"] = confirmation["results"]
        for c, g in zip(cases, confirmation["games"], strict=True):
            require(
                c["spec"] == g["spec"]
                and c["S"]["rows"] == g["rows"]
                and g["weights"] == confirmation["challenger"]["sha"],
                "PPO replication pairing",
            )
            records.append(tables.flat(benchmark.KEY, "P256", g))
    d["mill"], mills = new_tables()
    pairs = paired_preferences()
    timing_info = timing()
    d["jobs"] = timing_info
    counts = dict(Counter(r["split"] for r in records))
    require(
        counts
        == {
            "blind": 1024,
            "dev": 576,
            "ablate": 1792,
            "switch": 512,
            "T_E": 192,
            "T_E6": 192,
            "T_S": 192,
            "T_X": 192,
            benchmark.KEY: 3072 if confirmation else 2048,
        },
        "uncounted outcomes",
    )
    require(len(ar) == 768 and len(pairs) == 1536 and len(mills) == d["mill"]["n"] * 3, "coverage")
    budget = dict(
        new_four_teacher_games=768,
        ppo=256,
        paired_intervention=1536,
        probability_test=192,
        direct=192,
        extra_building_branches=d["mill"]["new_games"],
        **counts,
    )
    d["new_games"] = dict(by_source=budget, total=sum(budget.values()))
    print("distinct trials", d["new_games"], flush=True)
    files = render_pages(d)
    require(len(files) == 9, "missing viewer or figure")
    files.update(
        {
            "report303_results.json": encode(d),
            "report303_games.csv": csv_bytes(records, FLAT),
            "report303_arena.csv": csv_bytes(ar, DIRECT),
            "report303_interventions.csv": csv_bytes(
                pairs, FLAT + ["kind", "gap", "subset", "base_id", "alternative_id"]
            ),
            "report303_building.csv": csv_bytes(mills, FLAT + ["original", "round", "input_sha"]),
        }
    )
    sha = {name: store.sha(blob) for name, blob in sorted(files.items())}
    files["report303_sha256.txt"] = "".join(f"{v}  {k}\n" for k, v in sha.items()).encode()
    bundle = archive(
        {**files, "sprint_recheck.py": (ROOT / "scripts/sprint_recheck.py").read_bytes()}
    )
    for k, blob in sorted(files.items()):
        require(k.startswith("report303_") and Path(k).name == k, "artifact path")
        path = OUT / k
        if path.exists():
            require(path.read_bytes() == blob, "refuse overwrite " + k)
    OUT.mkdir(parents=True, exist_ok=True)
    for k, blob in sorted(files.items()):
        path = OUT / k
        if not path.exists():
            with path.open("xb") as handle:
                handle.write(blob)
        require(path.read_bytes() == store.pair("publication/" + k, blob), "publication mismatch")
    name = "publication/report303_portable.zip"
    require(store.pair(name, bundle) == bundle, "bundle mismatch")
    print("evidence files", len(files), "bundle", len(bundle), store.sha(bundle), flush=True)
    return dict(
        files=sha,
        bundle=dict(path=name, sha=store.sha(bundle), bytes=len(bundle)),
        new_games=d["new_games"],
    )
