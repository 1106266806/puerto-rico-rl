"""LPAC worker entry point for the copied original Evolver assets."""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

PACKAGE = Path(__file__).resolve().parent
PROTOCOL = "battle-evolver-lpac-v1"
MAX_STATES = 4
HANDLE = re.compile(r"[a-f0-9]{32}")


def inference() -> Callable[[dict[str, Any]], dict[str, Any]]:
    from collections import OrderedDict

    from puerto_rico.server.battle_evolver_policy import EvolverPolicyState

    states: OrderedDict[str, EvolverPolicyState] = OrderedDict()

    def handle_request(request: dict[str, Any]) -> dict[str, Any]:
        op, handle = request.get("op"), request.get("handle")
        if type(handle) is not str or HANDLE.fullmatch(handle) is None:
            raise ValueError("invalid Evolver state handle")
        if op == "OPEN" and set(request) == {"op", "handle", "seats", "namespace"}:
            seats, namespace = request["seats"], request["namespace"]
            if (
                type(seats) is not list
                or len(seats) not in (1, 3)
                or any(type(seat) is not int or seat not in range(4) for seat in seats)
                or len(set(seats)) != len(seats)
                or type(namespace) is not str
                or HANDLE.fullmatch(namespace) is None
                or handle in states
            ):
                raise ValueError("invalid Evolver seat state")
            if len(states) == MAX_STATES:
                states.popitem(last=False)
            states[handle] = EvolverPolicyState(PACKAGE / "assets", tuple(seats), namespace)
            return {"ok": True}
        if op == "APPLY" and set(request) == {"op", "handle", "frame"}:
            if handle not in states:
                return {"expired": True}
            result = states[handle].apply(request["frame"])
            states.move_to_end(handle)
            return {"action_id": result}
        if op == "DROP" and set(request) == {"op", "handle"}:
            states.pop(handle, None)
            return {"ok": True}
        raise ValueError("invalid Evolver worker operation")

    return handle_request


def main() -> None:
    import json

    # The worker runs with -I -S. Only explicitly provisioned package modules are added.
    sys.path.insert(0, str(PACKAGE))
    from isolated_policy_worker import MAX_MESSAGE, emit, probe

    mode = sys.argv[1]
    if mode == "probe":
        handler = probe
        emit({"ready": True, "mode": "probe"})
    elif mode == "infer":
        handler = inference()
        emit({"ready": True, "mode": "infer", "protocol": PROTOCOL})
    else:
        raise ValueError("invalid Evolver worker mode")
    while line := sys.stdin.buffer.readline(MAX_MESSAGE + 1):
        if len(line) > MAX_MESSAGE:
            raise ValueError("oversized Evolver request")
        payload = json.loads(line)
        if type(payload) is not dict:
            raise ValueError("invalid Evolver request")
        emit(handler(payload))


if __name__ == "__main__":
    main()
