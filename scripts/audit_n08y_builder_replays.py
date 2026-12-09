"""Explain the frozen N08_Y comparison from saved actions and branches."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np  # noqa: E402
import torch  # noqa: E402

from n08y_builder_heads import CODEC, PASS, ResidualHead, select  # noqa: E402
from run_n08y_builder import ARMS, MAIN_TABLES, RUN, TABLES, action_scores  # noqa: E402

BACKUP = Path("F:/puertorico/PuertoRicoArtifactBackup") / RUN
PRIMARY = Path("D:/PuertoRicoArtifacts") / RUN
PAIRS = ("AB", "AC", "BC")


def read_evidence(relative: Path) -> bytes:
    first, second = PRIMARY / relative, BACKUP / relative
    raw = second.read_bytes()
    expected = second.with_suffix(second.suffix + ".sha256").read_text().strip()
    if hashlib.sha256(raw).hexdigest() != expected or first.read_bytes() != raw:
        raise ValueError(f"evidence SHA mismatch: {relative}")
    return raw


def read_case(relative: Path) -> dict[str, Any]:
    return json.loads(gzip.decompress(read_evidence(relative)))


def transition_category(before: int, after: int) -> str:
    if before == after:
        return "same"
    if before == PASS:
        return "skip_to_buy"
    return "buy_to_skip" if after == PASS else "buy_to_buy"


def first_change(a: dict[str, Any], b: dict[str, Any]) -> str:
    for index, (before, after) in enumerate(zip(a["actions"], b["actions"], strict=False)):
        if before == after:
            continue
        shared = [
            next(event for event in game["builder_decisions"] if event["semantic_index"] == index)
            for game in (a, b)
        ]
        if [row[0] for row in shared[0]["scores"]] != [row[0] for row in shared[1]["scores"]]:
            raise ValueError("legal actions differ before first change")
        return transition_category(shared[0]["actual"], shared[1]["actual"])
    if a["actions"] != b["actions"] or a["state_hash"] != b["state_hash"]:
        raise ValueError("unaligned terminal traces")
    return "same"


def summarize_pairs(rows: list[tuple[str, int, bool]]) -> dict[str, Any]:
    by_change = {}
    for category in ("buy_to_buy", "buy_to_skip", "skip_to_buy", "same"):
        gaps = [gap for action, gap, _ in rows if action == category]
        by_change[category] = {
            "n": len(gaps),
            "mean_rank_loss": sum(gaps) / len(gaps) if gaps else None,
            "contribution": sum(gaps) / len(rows),
            "worse": sum(gap > 0 for gap in gaps),
            "better": sum(gap < 0 for gap in gaps),
        }
    zero_skip = [gap for _, gap, neither_skips in rows if neither_skips]
    return {
        "n": len(rows),
        "mean_rank_loss": sum(gap for _, gap, _ in rows) / len(rows),
        "first_change": by_change,
        "zero_voluntary_skips": {
            "n": len(zero_skip),
            "mean_rank_loss": sum(zero_skip) / len(zero_skip) if zero_skip else None,
        },
    }


def confirmation() -> dict[str, Any]:
    desk_rows = {table: {pair: [] for pair in PAIRS} for table in TABLES}
    openings = {table: {arm: Counter() for arm in ARMS} for table in TABLES}
    for table in TABLES:
        for index in range(128):
            for seat in range(4):
                case = read_case(Path("confirm") / table / f"{index:03d}-{seat}.json.gz")
                spec = case["spec"]
                if (spec["table"], spec["index"], spec["seat"]) != (table, index, seat):
                    raise ValueError("misaligned confirmation evidence")
                games = case["arms"]
                skipped = {}
                for arm, game in games.items():
                    builder = game["builder_decisions"]
                    skipped[arm] = any(event["actual"] == PASS for event in builder)
                    if builder:
                        opening = CODEC.decode(builder[0]["actual"])
                        name = "skip" if builder[0]["actual"] == PASS else opening.building.value
                        openings[table][arm][name] += 1
                for left, right in PAIRS:
                    a, b = games[left], games[right]
                    desk_rows[table][left + right].append(
                        (
                            first_change(a, b),
                            b["rank"] - a["rank"],
                            not (skipped[left] or skipped[right]),
                        )
                    )
    return {
        "primary": {
            pair: summarize_pairs([row for table in MAIN_TABLES for row in desk_rows[table][pair]])
            for pair in PAIRS
        },
        "tables": {
            table: {pair: summarize_pairs(rows) for pair, rows in cuts.items()}
            for table, cuts in desk_rows.items()
        },
        "first_purchases": openings,
    }


def training_forks() -> dict[str, Any]:
    trained = read_case(Path("model-freeze.json.gz"))["trained"]
    hidden_width = len(read_case(Path("train/T_S/000-0.json.gz"))["root"]["hidden"])
    heads = {arm: [] for arm in ("B", "C")}
    for name, digest in trained.items():
        saved = read_evidence(Path("models") / f"{name}.pt")
        if hashlib.sha256(saved).hexdigest() != digest:
            raise ValueError("checkpoint differs from model freeze")
        payload = torch.load(io.BytesIO(saved), map_location="cpu", weights_only=True)
        head = ResidualHead(name[0], hidden_width)
        head.load_state_dict(payload["state"])
        heads[name[0]].append(head.eval())

    pairs = {pair: [] for pair in PAIRS}
    tied = {arm: [] for arm in ARMS}
    coverage: Counter[str] = Counter()
    for table in MAIN_TABLES:
        for index in range(96):
            for seat in range(4):
                case = read_case(Path("train") / table / f"{index:03d}-{seat}.json.gz")
                root = case["root"]
                baseline = case["baseline"]["builder_decisions"]
                position = next(
                    i
                    for i, event in enumerate(baseline)
                    if event["semantic_index"] == root["prefix"]
                )
                coverage["roots"] += 1
                coverage["opening_roots"] += position == 0
                coverage["roots_through_round_four"] += baseline[position]["round"] <= 4
                hidden, rows, logits = (
                    np.asarray(root[key], dtype=np.float32) for key in ("hidden", "rows", "logits")
                )
                end_ranks = {fork["action"]: fork["terminal"]["rank"] for fork in root["fragments"]}
                choices = {}
                for arm in ARMS:
                    action, scores = select(
                        action_scores(heads.get(arm, []), hidden, rows, logits), rows
                    )
                    choices[arm] = action
                    if set(end_ranks) != {score[0] for score in scores} or PASS not in end_ranks:
                        raise ValueError("training fork set differs from scored choices")
                    if len(set(end_ranks.values())) == 1:
                        tied[arm].append((max(s[2] for s in scores), action != root["original"]))
                if choices["A"] != root["original"]:
                    raise ValueError("frozen action mismatch")
                for left, right in PAIRS:
                    a, b = choices[left], choices[right]
                    pairs[left + right].append(
                        (transition_category(a, b), end_ranks[b] - end_ranks[a])
                    )
    return {
        "coverage": coverage,
        "pairs": {
            pair: {
                "mean_rank_loss": sum(gap for _, gap in entries) / len(entries),
                "by_change": {
                    category: {
                        "n": len(gaps),
                        "mean_rank_loss": sum(gaps) / len(gaps),
                        "worse": sum(gap > 0 for gap in gaps),
                        "better": sum(gap < 0 for gap in gaps),
                    }
                    for category in ("buy_to_buy", "buy_to_skip", "skip_to_buy", "same")
                    if (gaps := [gap for change, gap in entries if change == category])
                },
            }
            for pair, entries in pairs.items()
        },
        "all_actions_tied": {
            arm: {
                "n": len(entries),
                "mean_top_probability": sum(p for p, _ in entries) / len(entries),
                "changed": sum(changed for _, changed in entries),
            }
            for arm, entries in tied.items()
        },
    }


if __name__ == "__main__":
    torch.set_num_threads(1)
    print(json.dumps({"confirmation": confirmation(), "training": training_forks()}, indent=2))
