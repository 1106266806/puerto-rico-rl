"""Validate one isolated qualified package over loopback and replay its terminal game."""

# ruff: noqa: E402
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import re
import sys
import time
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from puerto_rico.core.engine import apply_action, new_game
from puerto_rico.core.replay import action_from_dict, state_hash
from puerto_rico.server.session_journal import canonical, read_verified, write_once

API = "/api/human-games"
MIN_FREE_RAM = 6 * 2**30
RESPONSE_LIMIT = 64 * 2**20
CANDIDATES = ("N07_M", "N08_Y", "N08_V", "N09_P", "N10_M")
N09_BASES = ("A", "M", "Y", "V")
N09_PROTOCOL = "pr-final-20261202-settler-capacity-n9"
N09_SOURCES = {
    "experiment_ops/core.py",
    "scripts/n03_builder_gate.py",
    "scripts/n05_role_economy_policy.py",
    "scripts/n07_public_policy.py",
    "scripts/n09_settler_policy.py",
}
SECRET_KEYS = {
    "seed",
    "game_seed",
    "plantation_deck",
    "plantation_deck_order",
    "hidden_plantation_deck",
    "deck_order",
}


def demand(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def checked_sha(value: Any) -> str:
    if not isinstance(value, str) or re.fullmatch(r"[A-Fa-f0-9]{64}", value) is None:
        raise ValueError("expected a literal SHA-256")
    return value.lower()


def local_file(root: Path, name: str | Path) -> Path:
    target = (root / name).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise ValueError("frozen package file is missing or outside the isolated root")
    return target


def object_json(data: bytes) -> dict[str, Any]:
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError("expected a JSON object from the isolated service or descriptor")
    return value


class Loopback:
    """One finite budget for all of the isolated adapter's HTTP requests."""

    def __init__(self, port: int, seconds: float, max_requests: int):
        self.port = port
        self.deadline = time.monotonic() + seconds
        self.max_requests = max_requests
        self.requests = 0

    def remaining(self) -> float:
        left = self.deadline - time.monotonic()
        if left <= 0 or psutil.virtual_memory().available < MIN_FREE_RAM:
            raise RuntimeError("HTTP validation deadline or free-memory protection reached")
        return left

    def call(self, path: str, payload: dict[str, Any] | None = None, *, status: int = 200) -> bytes:
        self.requests += 1
        if self.requests > self.max_requests:
            raise RuntimeError("bounded HTTP request budget exhausted")
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.port, timeout=min(self.remaining(), 60)
        )
        try:
            method = "GET" if payload is None else "POST"
            body = None if payload is None else canonical(payload)
            connection.request(method, path, body, {"Content-Type": "application/json"})
            reply = connection.getresponse()
            if reply.status != status:
                raise RuntimeError(
                    f"{method} {path} returned HTTP {reply.status}, expected {status}"
                )
            response = bytearray()
            while True:
                timeout = min(self.remaining(), 60)
                if connection.sock is not None:
                    connection.sock.settimeout(timeout)
                chunk = reply.read1(64 * 1024)
                if not chunk:
                    break
                response.extend(chunk)
                if len(response) > RESPONSE_LIMIT:
                    raise RuntimeError("local service exceeded the HTTP response boundary")
            return bytes(response)
        finally:
            connection.close()

    def json(self, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return object_json(self.call(path, payload))


def attest_n09_provenance(package: Path, descriptor: dict[str, Any], base: str) -> None:
    """Bind local N09 acceptance to the admitted predecessor and qualified full DEV."""
    theta = descriptor["theta"]
    if base == "M":
        demand(
            isinstance(theta, list)
            and len(theta) == 8
            and all(type(value) is str for value in theta),
            "N09 M requires eight exact predecessor coefficients",
        )
        exact = [Fraction(value) for value in theta]
        demand(
            all(
                abs(value) <= 8 and str(value) == raw
                for value, raw in zip(exact, theta, strict=True)
            ),
            "N09 M coefficients are outside the registered canonical representation",
        )
    else:
        demand(theta is None, "N09 may carry M coefficients only with base M")
    wanted_sources = N09_SOURCES | (
        {"scripts/n08_ensemble_policy.py"} if base in ("Y", "V") else set()
    )
    demand(set(descriptor["policy_sources"]) == wanted_sources, "N09 policy sources differ")

    def evidence(name: str, expected: Any) -> dict[str, Any]:
        raw = local_file(package, f"evidence/{name}.json").read_bytes()
        demand(sha(raw) == checked_sha(expected), f"N09 {name} evidence bytes differ")
        payload = object_json(raw)
        demand(payload["protocol"] == N09_PROTOCOL, f"N09 {name} scope differs")
        return payload

    summary = evidence("selection-summary", descriptor["selection_sha256"])
    demand(
        summary["source_commit"] == descriptor["source_commit"]
        and summary["selected_incumbent"] == base
        and summary["games"] == 1536
        and summary["paired_scenes"] == 768
        and summary["selection"]["selected_candidate"] == "P"
        and summary["selection"]["P_passed_all_required_gates"] is True,
        "N09 descriptor is outside the completed qualifying DEV comparison",
    )
    incumbent_sha = summary["incumbent_selection_sha256"]
    incumbent = evidence("incumbent-selection", incumbent_sha)
    demand(
        incumbent["status"] == "PASS"
        and incumbent["selected_incumbent"] == base
        and incumbent["theta"] == theta,
        "N09 packaged incumbent differs from its frozen policy",
    )
    admission = evidence("production-admission", summary["production_admission_sha256"])
    demand(
        admission["status"] == "PASS"
        and admission["source_commit"] == summary["source_commit"]
        and admission["selected_incumbent"] == base
        and checked_sha(admission["incumbent_selection_sha256"]) == checked_sha(incumbent_sha)
        and checked_sha(admission["execution_manifest_sha256"])
        == checked_sha(summary["execution_manifest_sha256"])
        and checked_sha(admission["qualification_sha256"])
        == checked_sha(summary["qualification_sha256"]),
        "N09 packaged production admission differs from its frozen evidence",
    )
    execution = evidence("execution-manifest", summary["execution_manifest_sha256"])
    qualification = evidence("qualification", summary["qualification_sha256"])
    demand(
        execution["status"] == qualification["status"] == "PASS"
        and execution["source_commit"] == qualification["source_commit"] == summary["source_commit"]
        and checked_sha(qualification["execution_manifest_sha256"])
        == checked_sha(summary["execution_manifest_sha256"])
        and checked_sha(execution["config_sha256"]) == checked_sha(descriptor["config"]["sha256"])
        and all(
            checked_sha(execution["checkpoint_sha256"][name]) == checked_sha(weight["sha256"])
            for name, weight in descriptor["weights"].items()
        ),
        "N09 packaged assets differ from the frozen execution and engineering qualification",
    )


def candidate_pins(
    package: Path, descriptor_path: Path, candidate: str, raw_sha: str, *, base: str | None = None
) -> dict[str, Any]:
    raw = local_file(package, descriptor_path).read_bytes()
    demand(sha(raw) == checked_sha(raw_sha), "candidate descriptor raw SHA differs")
    descriptor = object_json(raw)
    demand(
        descriptor["schema"] == 1 and descriptor["candidate"] == candidate,
        "candidate descriptor schema or identity differs",
    )
    n09 = candidate == "N09_P"
    if n09:
        if base is None or base not in N09_BASES or descriptor.get("base_policy") != base:
            raise ValueError("N09 descriptor differs from the explicitly selected base")
        attest_n09_provenance(package, descriptor, base)
    elif base is not None:
        raise ValueError("explicit base selection applies only to N09_P")
    entries = descriptor["weights"]
    want_single = candidate in ("N07_M", "N10_M") or (n09 and base in ("A", "M"))
    wanted_members = {"s0M"} if want_single else {"s0M", "s1M", "s2M"}
    demand(set(entries) == wanted_members, "frozen descriptor has the wrong members")
    weights = {}
    for member, item in entries.items():
        expected = checked_sha(item["sha256"])
        demand(
            file_hash(local_file(package, item["path"])) == expected,
            f"checkpoint bytes differ for {member}",
        )
        weights[member] = expected
    config = descriptor["config"]
    config_hash = checked_sha(config["sha256"])
    demand(file_hash(local_file(package, config["path"])) == config_hash, "config bytes differ")
    for path, expected in descriptor["policy_sources"].items():
        demand(
            file_hash(local_file(package, path)) == checked_sha(expected),
            "qualified policy source bytes differ",
        )
    pins = {
        "model_id": candidate,
        "checkpoint_sha256": weights["s0M"],
        "member_checkpoint_sha256": weights,
        "config_sha256": config_hash,
        "runtime_descriptor_sha256": sha(canonical(descriptor)),
        "selection_sha256": checked_sha(descriptor["selection_sha256"]),
        "source_commit": descriptor["source_commit"],
        "evaluation_scope": descriptor["qualification_scope"],
        "device": "cpu",
        "inference_mode": "deterministic",
        "action_selection": (
            "public_theta_masked_argmax"
            if candidate in ("N07_M", "N10_M")
            else "masked_fp64_soft_vote"
        ),
    }
    if n09:
        pins.update(base_policy=base, action_selection="settler_capacity_masked_argmax")
    return pins


def attest_metadata(meta: dict[str, Any], expected: dict[str, Any]) -> None:
    for key, pin in expected.items():
        actual = meta.get(key)
        normalized: Any
        if key == "member_checkpoint_sha256":
            if not isinstance(actual, dict):
                raise ValueError("HTTP identity omits member checkpoints")
            normalized = {name: checked_sha(value) for name, value in actual.items()}
        elif key.endswith("_sha256"):
            normalized = checked_sha(actual)
        else:
            normalized = actual
        demand(normalized == pin, f"live frozen model metadata differs for {key}")


def inspect_web(service: Loopback, package: Path) -> dict[str, Any]:
    page = service.call("/human")
    assets = set(re.findall(rb'(?:src|href)="(/assets/[^"]+)"', page))
    demand(
        any(path.endswith(b".js") for path in assets)
        and any(path.endswith(b".css") for path in assets),
        "qualified human page did not serve built JS and CSS",
    )
    served = {}
    for item in sorted(assets):
        path = item.decode("ascii")
        asset = local_file(package, Path("web") / unquote(path.lstrip("/")))
        received = service.call(path)
        demand(received == asset.read_bytes(), f"served static asset differs: {path}")
        served[path] = sha(received)
    spec = service.json("/openapi.json")
    demand(
        {API, f"{API}/model", f"{API}/{{identifier}}/actions", f"{API}/{{identifier}}/replay"}
        <= spec["paths"].keys(),
        "ordinary human game routes are missing",
    )
    return {"html_sha256": sha(page), "served_assets": served}


def no_secret_keys(value: Any) -> None:
    if isinstance(value, dict):
        if SECRET_KEYS.intersection(value):
            raise ValueError("a live HTTP response contains a seed or hidden deck field")
        for child in value.values():
            no_secret_keys(child)
    elif isinstance(value, list):
        for child in value:
            no_secret_keys(child)


def inspect_live(game: dict[str, Any], meta: dict[str, Any], game_id: str) -> bool:
    demand(game["game_id"] == game_id and game["model"] == meta, "live game identity differs")
    view = game["view"]
    if view["game_over"] is True:
        return True
    demand(view["game_over"] is False, "nonboolean game state")
    no_secret_keys(game)
    players = {player["seat"]: player for player in view["players"]}
    demand(set(players) == {0, 1, 2, 3}, "live game does not have four distinct seats")
    for seat in (1, 2, 3):
        demand(players[seat].get("secret_vp") is None, "live view exposed opponent secret VP")
    return False


def listener_identity(port: int) -> dict[str, int | float]:
    listeners = {
        row.pid
        for row in psutil.net_connections(kind="tcp4")
        if row.status == psutil.CONN_LISTEN
        and tuple(row.laddr) == ("127.0.0.1", port)
        and row.pid is not None
    }
    if len(listeners) != 1:
        raise ValueError("cannot establish the isolated loopback listener identity")
    pid = listeners.pop()
    return {"pid": pid, "created": psutil.Process(pid).create_time()}


def stable_view_sha(game: dict[str, Any]) -> str:
    return sha(
        canonical({k: game[k] for k in ("decision_seq", "view", "actions", "micro", "model")})
    )


def confirm_replay(
    exported: dict[str, Any],
    package: Path,
    game_id: str,
    meta: dict[str, Any],
    actions: list[list[int]],
    check_budget: Callable[[], float],
) -> dict[str, Any]:
    manifest, replay, decisions = exported["manifest"], exported["replay"], exported["decisions"]
    saved = read_verified(local_file(package, Path("games") / game_id / "manifest.json"))
    demand(manifest == saved, "HTTP replay provenance differs from the durable isolated journal")
    demand(
        manifest["model_identity"] == meta
        and manifest["session_id"] == game_id
        and manifest["purpose"] == "HUMAN_PLAY_REFERENCE"
        and manifest["seat_sources"] == ["HUMAN", "MODEL", "MODEL", "MODEL"]
        and manifest["training_consumed"] is False
        and manifest["evaluation_holdout"] is False
        and manifest["ruleset_version"] == replay["ruleset_version"] == "basic-4p-v2"
        and manifest["seed"] == replay["seed"],
        "terminal replay has inconsistent candidate, rules or provenance",
    )
    demand([row["sequence"] for row in decisions] == list(range(len(decisions))), "journal gap")
    demand({row["source"] for row in decisions} == {"HUMAN", "MODEL"}, "seat sources incomplete")
    demand(
        [[row["sequence"], row["action_id"]] for row in decisions if row["source"] == "HUMAN"]
        == actions,
        "terminal human decisions differ from the visible actions submitted over HTTP",
    )
    for row in decisions:
        check_budget()
        human = row["source"] == "HUMAN"
        demand(
            row["action_id"] in row["legal_action_ids"]
            and row["actor"] in ((0,) if human else (1, 2, 3))
            and row["model_identity"] == (None if human else meta),
            "journal action legality or model identity differs",
        )

    state = new_game(seed=replay["seed"], governor=replay["requested_governor"])
    for action in replay["semantic_actions"]:
        check_budget()
        apply_action(state, action_from_dict(action))
    demand(state.game_over and state_hash(state) == replay["state_hash"], "terminal hash differs")
    demand(
        [list(pair) for pair in sorted(state.final_scores.items())] == replay["final_scores"]
        and [list(group) for group in state.ranking_groups] == replay["ranking_groups"],
        "independent semantic replay final scores or ranking differs",
    )
    saved_final = read_verified(local_file(package, Path("games") / game_id / "final.json"))
    scores = {str(seat): value for seat, value in state.final_scores.items()}
    demand(
        saved_final["sequence"] == len(decisions)
        and scores == saved_final["final_scores"]
        and replay["ranking_groups"] == saved_final["ranking_groups"],
        "durable terminal receipt disagrees with HTTP and independent semantic replay",
    )
    return {
        "ruleset": replay["ruleset_version"],
        "human_actions": len(actions),
        "model_actions": len(decisions) - len(actions),
        "semantic_actions": len(replay["semantic_actions"]),
        "scores": scores,
        "ranking_groups": state.ranking_groups,
        "terminal_hash": replay["state_hash"],
    }


def safe_game_id(value: Any) -> str:
    if not isinstance(value, str) or re.fullmatch(r"human-[0-9a-f]{32}", value) is None:
        raise ValueError("invalid isolated game identifier")
    return value


def run(args: argparse.Namespace) -> None:
    package = args.package_root.resolve(strict=True)
    evidence = args.audit_root.resolve()
    demand(not evidence.is_relative_to(package), "audit outputs must be separate from the package")
    service = Loopback(args.port, args.seconds, args.max_requests)
    expected = candidate_pins(
        package, args.descriptor, args.candidate, args.descriptor_sha256, base=args.base
    )
    manifest_hash = file_hash(local_file(package, "bundle-manifest.json"))
    if args.bundle_sha256:
        demand(manifest_hash == checked_sha(args.bundle_sha256), "package manifest raw SHA differs")

    web = inspect_web(service, package)
    meta = service.json(f"{API}/model")
    attest_metadata(meta, expected)
    actions: list[list[int]] = []
    provenance = {
        "candidate": args.candidate,
        "model_identity": meta,
        "descriptor_raw_sha256": checked_sha(args.descriptor_sha256),
        "bundle_manifest_sha256": manifest_hash,
    }
    evidence.mkdir(parents=True, exist_ok=True)
    restart = None
    if args.resume_checkpoint:
        checkpoint = read_verified(local_file(evidence, args.resume_checkpoint))
        demand(
            checkpoint["status"] == "CHECKPOINT"
            and all(checkpoint[key] == value for key, value in provenance.items()),
            "restart checkpoint belongs to a different candidate package",
        )
        before, after = checkpoint["listener"], listener_identity(args.port)
        demand(before != after, "the original listener is still serving")
        game_id = safe_game_id(checkpoint["game_id"])
        game = service.json(f"{API}/{game_id}")
        demand(
            not inspect_live(game, meta, game_id)
            and not game["bot_pending"]
            and stable_view_sha(game) == checkpoint["public_decision_sha256"],
            "restarted service did not restore the same public decision",
        )
        actions = checkpoint["submitted_actions"]
        restart = {"before": before, "after": after, "public_decision_restored": True}
    else:
        game = service.json(API, {})
        game_id = safe_game_id(game["game_id"])
    endpoint = f"{API}/{game_id}"
    if not inspect_live(game, meta, game_id):
        locked = service.call(f"{endpoint}/replay", status=409)
        no_secret_keys(object_json(locked))

    while not inspect_live(game, meta, game_id):
        if game["bot_pending"]:
            game = service.json(endpoint)
            continue
        if args.checkpoint_after is not None and len(actions) == args.checkpoint_after:
            checkpoint_value = {
                **provenance,
                "status": "CHECKPOINT",
                "game_id": game_id,
                "listener": listener_identity(args.port),
                "public_decision_sha256": stable_view_sha(game),
                "submitted_actions": actions,
            }
            path = evidence / f"{game_id}-restart.json"
            write_once(path, checkpoint_value)
            print(json.dumps({"status": "CHECKPOINT", "file": str(path)}))
            return
        offered = game["actions"]
        if not offered:
            raise ValueError("live human seat has no displayed legal action")
        sequence, action = game["decision_seq"], offered[0]["action_id"]
        game = service.json(
            f"{endpoint}/actions",
            {
                "request_id": f"qualified-http-{sequence}",
                "decision_seq": sequence,
                "action_id": action,
            },
        )
        actions.append([sequence, action])

    terminal_raw = service.call(f"{endpoint}/replay")
    outcome = confirm_replay(
        object_json(terminal_raw), package, game_id, meta, actions, service.remaining
    )
    service.remaining()
    replay_path = evidence / f"{game_id}-http-replay.json"
    with replay_path.open("xb") as stream:
        stream.write(terminal_raw)
    receipt = {
        "status": "PASS",
        "scope": "isolated local HTTP functional acceptance",
        **provenance,
        **web,
        **outcome,
        "game_id": game_id,
        "requests": service.requests,
        "human_participants": 0,
        "restart": restart,
        "replay_file": replay_path.name,
        "replay_sha256": sha(terminal_raw),
    }
    write_once(evidence / f"{game_id}-receipt.json", receipt)
    print(json.dumps(receipt, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True, help="isolated 127.0.0.1 HTTP listener")
    parser.add_argument("--package-root", required=True, type=Path)
    parser.add_argument("--audit-root", required=True, type=Path)
    parser.add_argument(
        "--descriptor", required=True, type=Path, help="package-relative descriptor"
    )
    parser.add_argument("--candidate", required=True, choices=CANDIDATES)
    parser.add_argument("--base", choices=N09_BASES, help="required frozen predecessor for N09_P")
    parser.add_argument(
        "--descriptor-sha256", required=True, help="expected raw descriptor SHA-256"
    )
    parser.add_argument("--bundle-sha256", help="expected raw bundle-manifest SHA-256")
    parser.add_argument("--seconds", type=float, default=360)
    parser.add_argument("--max-requests", type=int, default=5000)
    restart = parser.add_mutually_exclusive_group()
    restart.add_argument("--checkpoint-after", type=int, help="pause after this many human actions")
    restart.add_argument("--resume-checkpoint", type=Path, help="read the saved restart witness")
    args = parser.parse_args()
    if not 0 < args.port < 65536 or not 0 < args.seconds <= 1800 or args.max_requests <= 0:
        parser.error("invalid port or bounded request budget")
    if args.checkpoint_after is not None and args.checkpoint_after < 1:
        parser.error("restart checkpoint needs a positive number of human actions")
    if (args.candidate == "N09_P") != (args.base is not None):
        parser.error("pass --base exactly when validating N09_P")
    run(args)


if __name__ == "__main__":
    main()
