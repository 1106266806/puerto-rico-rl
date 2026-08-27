import json
from pathlib import Path

from puerto_rico.bots.random_bot import RandomBot
from puerto_rico.rl.battle_report import play_battle, render_markdown, write_battle_report


def _random_policies() -> dict[str, RandomBot]:
    return {
        "E": RandomBot(seed=1),
        "D0": RandomBot(seed=2),
        "A": RandomBot(seed=3),
        "B": RandomBot(seed=4),
    }


def test_battle_report_contains_semantic_trace_and_all_round_snapshots(tmp_path: Path) -> None:
    payload = play_battle(
        game_id="test_game",
        seed=26000,
        labels=("E", "D0", "A", "B"),
        policies=_random_policies(),
    )
    assert payload["game_id"] == "test_game"
    assert payload["semantic_actions"]
    assert payload["decision_trace"]
    assert payload["round_end_snapshots"]
    assert all(len(snapshot["players"]) == 4 for snapshot in payload["round_end_snapshots"])
    assert payload["battle_summary"]["players"]
    assert payload["battle_summary"]["final_rank"]

    first_markdown = render_markdown(payload)
    second_markdown = render_markdown(json.loads(json.dumps(payload)))
    assert first_markdown == second_markdown
    json_path, markdown_path = write_battle_report(payload, tmp_path)
    assert json.loads(json_path.read_text(encoding="utf-8"))["state_hash"] == payload["state_hash"]
    assert markdown_path.read_text(encoding="utf-8") == first_markdown
