"""Public plantation offers and resolved Craftsman options in the joint-game receipts."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from typing import Any

from readback import JOINT, OUT, Readback, Row, save, select, state_hash, verify


def detail(z: Row) -> Row:
    p = z["spec"]
    env: Any = Readback()
    env.reset(seed=p["seed"])
    phases: list[Row] = []
    for j, a in enumerate(z["actions"]):
        st = env.state
        u = env.agent_selection
        kind = st.pending_decision.kind.value
        if kind == "choose_role":
            phases.append(
                dict(
                    step=j,
                    chooser=u,
                    tiles=[],
                    make=[],
                    bonus=[],
                    funds=[],
                    supply=st.goods_supply["corn"],
                    role_coins=st.role_bonuses.copy(),
                )
            )
        phase = phases[-1]
        if kind == "choose_plantation_or_quarry":
            market = [t.value for t in st.face_up_plantations]
            mask = env.action_mask()
            chosen = "pass" if a == 112 else "quarry" if a == 16 else market[a - 17]
            verify(mask[a] and all(mask[17 + i] for i in range(len(market))), "legal market")
            phase["tiles"].append([u, market, chosen, mask[16]])
        if kind == "choose_craftsman_production":
            cash = st.players[u].doubloons
            phase["make"].append([u, a != 112, st.goods_supply["corn"]])
        if kind == "choose_craftsman_bonus_good":
            phase["bonus"].append([u, a])
        env.step(a)
        if kind == "choose_craftsman_production":
            gain = env.state.players[u].doubloons - cash
            verify(0 <= gain <= 5, "factory")
            phase["funds"].append([u, gain])
    verify(
        env.terminated and not env.truncated and state_hash(env.state) == z["terminal"], "terminal"
    )
    return dict(uid=p["uid"], phases=phases)


def run(block: int) -> int:
    rows = [detail(z) for z in select(block) if z["spec"]["group"] in JOINT]
    verify(len(rows) == 16, "selection")
    save("options", block, rows)
    return block


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=3) as pool:
        for b in pool.map(run, range(38)):
            print("verified opportunity block", b, flush=True)
