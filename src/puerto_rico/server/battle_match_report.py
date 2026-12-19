"""Create shareable, terminal-only derivatives of a verified v2 battle journal."""

from __future__ import annotations

import json
import logging
import os
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING, Literal
from uuid import uuid4
from weakref import WeakKeyDictionary

from puerto_rico.core.catalog import BUILDING_CATALOG
from puerto_rico.core.events import GoodSold, GoodsShipped, RoleChosen
from puerto_rico.core.scoring import large_building_bonus
from puerto_rico.server.human_session import ROLE_NAMES

if TYPE_CHECKING:
    from puerto_rico.server.battle_session import BattleSession

# Reopening a long result should not replay all the moves on every browser refresh.
# Keep only digests. Dropping the in-memory session drops this entry too.
_saved: WeakKeyDictionary[BattleSession, tuple[str, bytes, bytes]] = WeakKeyDictionary()


def _plain(value: str) -> str:
    """Keep a player-supplied name on one line and out of control sequences."""
    return " ".join("".join(c if c.isprintable() else " " for c in value).split()) or "未命名"


def _summary(game: BattleSession) -> tuple[str, list[dict[str, int]]]:
    state = game.env.state
    if state is None or not game.env.done:
        raise ValueError("only a completed battle can be summarized")
    manifest = game.manifest
    names = [_plain(name) for name in manifest["seat_names"]]
    sold = [0] * 4
    shipped = [0] * 4
    roles: dict[int, list[str]] = {}
    for event in state.events:
        if isinstance(event, RoleChosen) and event.actor is not None:
            role = ROLE_NAMES[event.role.value]
            coins = f"（+{event.bonus_collected} 金）" if event.bonus_collected else ""
            roles.setdefault(event.round_index, []).append(f"{event.actor + 1} 席 {role}{coins}")
        elif isinstance(event, GoodSold):
            sold[event.player] += event.doubloons
        elif isinstance(event, GoodsShipped):
            shipped[event.player] += event.quantity

    lines = [
        "波多黎各 · 四人局战报",
        f"对局  {game.identifier}",
        f"规则  {game.env.ruleset_version}    对手  {manifest['model_identity']['model_id']}",
    ]
    if manifest["parent"]:
        lines.append(f"裁判修正分支，来源为 {manifest['parent']['game_id']}")
    lines.extend(["", "最终排名", "同分按金币与剩余货物之和决胜，仍相同则并列。"])
    breakdown: list[dict[str, int]] = []
    rank = 1
    for group in game.env.ranking_groups:
        for seat in group:
            player = state.players[seat]
            source = "真人" if manifest["seat_sources"][seat] == "HUMAN" else "AI"
            label = f"{seat + 1} 席 {names[seat]}（{source}）"
            points = game.env.final_scores[seat]
            faces = sum(BUILDING_CATALOG[b.kind].vp for b in player.buildings)
            bonus = large_building_bonus(player)
            if player.secret_vp + faces + bonus != points:
                raise ValueError("score breakdown does not match the verified result")
            breakdown.append(
                {
                    "seat": seat,
                    "rank": rank,
                    "vp_chips": player.secret_vp,
                    "printed_building_vp": faces,
                    "large_building_bonus": bonus,
                    "total_vp": points,
                    "doubloons": player.doubloons,
                    "goods": player.total_goods,
                    "sales_income": sold[seat],
                    "barrels_shipped": shipped[seat],
                }
            )
            tied = "并列" if len(group) > 1 else ""
            lines.extend(
                [
                    "",
                    f"{tied}第 {rank} 名    {label}    {points} 分",
                    f"  分数片 {player.secret_vp}   建筑面分 {faces}   大建筑奖励 {bonus}",
                    f"  剩余 {player.doubloons} 金、{player.total_goods} 桶货物"
                    f"    累计卖货 {sold[seat]} 金、装船 {shipped[seat]} 桶",
                ]
            )
        rank += len(group)

    lines.extend(["", "逐轮选角（括号内为角色牌积钱）"])
    lines.extend(f"第 {i} 轮    " + " → ".join(row) for i, row in roles.items())
    lines.extend(["", "同名 JSON 文件含详细操作、公开事件与批注。分享前请检查姓名和批注。"])
    return "\r\n".join(lines) + "\r\n", breakdown


def _publish(path: Path, data: bytes) -> None:
    """Replace only a derived report, never a journal or an in-progress file."""
    if path.is_symlink():
        raise ValueError("report target cannot be a symbolic link")
    if path.exists() and path.read_bytes() == data:
        return
    temp = path.with_name(f".{uuid4().hex}.tmp")
    try:
        with temp.open("xb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if temp.read_bytes() != data:
            raise OSError("report write verification failed")
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def save_match_report(game: BattleSession) -> Literal["saved", "failed"]:
    """While holding the session lock, retry missing exports on a terminal refresh.

    The caller already has a committed game. Failure of a secondary export must never
    make the client retry that move, or change the journal's acceptance decision.
    """
    from puerto_rico.server.battle_session import GAME_PATTERN

    if not game.env.done or not GAME_PATTERN.fullmatch(game.identifier):
        raise ValueError("expected a completed local table")
    try:
        directory = game.store.root / "战报"
        directory.mkdir(exist_ok=True)
        if directory.is_symlink() or directory.is_junction():
            raise ValueError("unexpected report directory")
        detail = directory / f"{game.identifier}.json"
        summary = directory / f"{game.identifier}.txt"
        saved = _saved.get(game)
        if (
            saved
            and saved[0] == game.chain
            and all(
                path.is_file() and not path.is_symlink() and sha256(path.read_bytes()).digest() == h
                for path, h in ((detail, saved[1]), (summary, saved[2]))
            )
        ):
            return "saved"

        # Use the existing replay verifier and its public boundary. Retain the legal
        # choices and all public events, omitting the repeated inference tensors.
        public = game.export()
        if not public["terminal"]:
            raise ValueError("missing terminal result")
        text, breakdown = _summary(game)
        public["protocol"] = "local_battle_match_report_v1"
        public["score_breakdown"] = breakdown
        for record in public["records"]:
            record["payload"] = {
                k: v
                for k, v in record["payload"].items()
                if k not in {"observation", "model_identity"}
            }
        raw = json.dumps(public, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        data, note = raw.encode("utf-8"), text.encode("utf-8-sig")
        _publish(detail, data)
        _publish(summary, note)
        _saved[game] = (game.chain, sha256(data).digest(), sha256(note).digest())
    except (OSError, RuntimeError, ValueError, TypeError, KeyError):
        logging.getLogger(__name__).exception("Could not export battle %s", game.identifier)
        return "failed"
    return "saved"
