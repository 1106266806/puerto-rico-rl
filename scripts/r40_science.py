"""Fixed R0 and R1 order. No exploratory score-dependent dispatch."""

import json
from pathlib import Path
from typing import Any

import r40_stats as stats
from r40_audit import check
from r40_ops import encode, guard, pair, read
from r40_plan import ELITE, require, sha
from r40_session import compact, load


def record(key: str, obj: dict) -> dict:
    path = "science/" + key + ".json"
    pair(path, encode(obj))
    return json.loads(read(path))


def screen(s: Any, base: tuple) -> list:
    plans = s.plan["plans"]
    first = s.evaluate("screen", plans["screen"], base)
    ids = stats.hardest(first, 4, 512)[:128]
    record(
        "shortlist",
        dict(
            ids=ids,
            metrics=stats.summary(first),
            blocks=[stats.metrics(first[i : i + 4]) for i in range(0, 2048, 4)],
        ),
    )
    filled = [
        dict(p, lineup=plans["screen"][4 * ids[i // 8]]["lineup"])
        for i, p in enumerate(plans["repeat"])
    ]
    hard = s.evaluate("selected", filled, base)
    usual = s.evaluate("control", plans["repeat"], base)
    keep = stats.retain(hard, usual)
    chosen = stats.hardest(hard, 8, 128)[:64] if keep else []
    result = record(
        "decision",
        dict(
            retain=keep,
            selected=stats.summary(hard),
            control=stats.summary(usual),
            ids=[ids[i] for i in chosen],
            lineups=[filled[8 * i]["lineup"] for i in chosen],
            blocks=[
                [stats.metrics(group[i : i + 8]) for i in range(0, 1024, 8)]
                for group in (hard, usual)
            ],
        ),
    )
    print("R0 committed", keep, flush=True)
    return result["lineups"]


def training(plans: list, hard: list) -> list:
    require(len(plans) == 2048 and len(hard) in (0, 64), "training size")
    return [
        dict(p, lineup=hard[(i // 16) % 64]) if hard and i % 16 >= 12 else p
        for i, p in enumerate(plans)
    ]


def verify(label: str, model: tuple) -> None:
    audits = []
    for i in range(4):
        guard(240)
        g = load("science/" + label + f"/{i:04}")
        require(g["weights"] == model[1], "reload")
        audits.append(check(g, model)["hash"])
    record("audit/" + label, dict(hashes=audits))


def run(s: Any) -> None:
    from sprint_features import VERSION

    base = ("inputs/elite.pt", ELITE)
    plans = s.plan["plans"]
    hard = screen(s, base)
    arms = "ABCD" if hard else "AC"
    models = {"Elite": base}
    for rep, order in enumerate(("ACBD", "CADB", "BDAC"), 1):
        for arm in order:
            if arm not in arms:
                continue
            label = arm + str(rep)
            cases = training(plans[f"train{rep}"], hard if arm in "BD" else [])
            model, _ = s.train(label, cases, rep, arm in "CD")
            models[label] = model
    dev = {}
    for name, model in models.items():
        for table in ["dev", "E6", "Strategic"]:
            label = table + "/" + name
            games = s.evaluate(label, plans[table], model)
            result = record("results/" + label, stats.summary(games))
            if table == "dev":
                dev[name] = result
                verify(label, model)
    decision = stats.select(dev, arms)
    winner = decision["winner"]
    lock = record(
        "selection",
        dict(
            **decision,
            dev=dev,
            models=models,
            features=VERSION,
            tie="lowest legal action id",
            analysis=sha(Path("scripts/r40_stats.py").read_bytes()),
        ),
    )
    if lock["winner"] is not None:
        for c in "ABCD":
            for name in (winner, "Elite"):
                s.evaluate("confirm-" + c + "/" + name, plans["confirm-" + c], models[name], True)
        pairs = []
        for c in "ABCD":
            batch = []
            for name in (winner, "Elite"):
                label = "confirm-" + c + "/" + name
                games = [compact(load("science/" + label + f"/{i:04}")) for i in range(512)]
                require(all(g["weights"] == models[name][1] for g in games), "locked model")
                batch.append(games)
                verify(label, models[name])
            pairs.append(batch)
        record("confirmation", stats.confirm(pairs))
    record(
        "complete",
        dict(
            winner=winner,
            arms=arms,
            scientific_games=4096
            + (len(models) - 1) * 2048
            + len(models) * 768
            + (4096 if winner else 0),
        ),
    )
    print("R1 complete", flush=True)
