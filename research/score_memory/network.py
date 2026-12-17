"""Score input overlay. The frozen parent has no additional score projection."""

from __future__ import annotations

import random
from typing import Any

import torch
from torch import nn

from full_evolver_policy import ACTIONS, Policy


class ScoreNet(Policy):
    def __init__(self, land: bool, adapt: bool) -> None:
        super().__init__()
        self.land = land
        self.adapt = adapt
        if land:
            self.memory = nn.Linear(4, 64, bias=False)
        if adapt:
            self.public_points = nn.Linear(1, 64, bias=False)
            nn.init.zeros_(self.public_points.weight)

    def forward(
        self, x: torch.Tensor, keys: torch.Tensor, extra: torch.Tensor, history: torch.Tensor
    ) -> tuple:
        h = self.project(x) + self.types
        if self.land:
            h = h + self.memory(history[:, :, :4])
        if self.adapt:
            h = h + self.public_points(history[:, :, 4:])
        hidden = self.layers(h)
        ctx = self.context(torch.cat([hidden[:, 0], hidden[:, 1], hidden[:, -1]], dim=-1))
        choice = self.embed(keys) + self.detail(extra)
        context = ctx[:, None, :].expand_as(choice)
        logits = self.policy(torch.cat((choice, context, choice * context), dim=-1)).squeeze(-1)
        return logits.masked_fill(keys == ACTIONS, -1e9), self.value(ctx).squeeze(-1)


def model(c: dict, land: bool, mode: str) -> ScoreNet:
    if mode not in ("F", "V", "Z"):
        raise ValueError("mode")
    net = ScoreNet(land, mode != "F")
    params = dict(c["model"])
    if mode != "F" and "public_points.weight" not in params:
        if c.get("score_schema"):
            raise ValueError("missing trained projection")
        params["public_points.weight"] = net.public_points.weight.detach().clone()
    if c.get("score_schema") and (
        c["score_schema"] != "public-vp-v1" or c["mode"] != mode or c["land"] != land
    ):
        raise ValueError("identity")
    net.load_state_dict(params, strict=True)
    return net


def resume(c: dict, land: bool, mode: str, member: int, t: int) -> tuple:
    if (
        mode == "F"
        or c["rep"] != member
        or c["cursor"] != (6144 if land else 4096) + 16 * t
        or not c["complete_games"]
        or not c["bonus"]
    ):
        raise ValueError("cursor")
    if bool(t) != bool(c.get("score_schema")) or (land and c.get("arm") != "B"):
        raise ValueError("parent")
    net = model(c, land, mode).cuda()
    original = [
        p for n, p in net.named_parameters() if n not in {"memory.weight", "public_points.weight"}
    ]
    opt = torch.optim.AdamW(original, lr=0.00003, weight_decay=0.01)
    if land:
        opt.add_param_group(dict(params=list(net.memory.parameters())))
    if t:
        opt.add_param_group(dict(params=list(net.public_points.parameters())))
    opt.load_state_dict(c["optimizer"])
    if not t:
        opt.add_param_group(dict(params=list(net.public_points.parameters())))
    for n, p in net.named_parameters():
        expected = (
            c.get("score_steps", 0)
            if n == "public_points.weight"
            else c["land_steps"]
            if n == "memory.weight"
            else c["steps"]
        )
        if expected and int(opt.state[p]["step"]) != expected:
            raise ValueError("AdamW count")
        if not expected and opt.state.get(p):
            raise ValueError("unexpected moments")
    torch.set_rng_state(c["cpu"])
    torch.cuda.set_rng_state(c["gpu"])
    random.setstate(c["python"])
    return net, opt


def save(
    net: ScoreNet, opt: Any, c: dict, report: dict, mode: str, parent: str, shuffle: int
) -> dict:
    steps = report["steps"]
    if mode == "Z" and bool(net.public_points.weight.any()):
        raise ValueError("zero arm drift")
    if not all(torch.isfinite(p).all() for p in net.parameters()):
        raise ValueError("weights")
    return dict(
        score_schema="public-vp-v1",
        mode=mode,
        land=net.land,
        arm="B" if net.land else "N0",
        parent=parent,
        shuffle=shuffle,
        rep=c["rep"],
        complete_games=True,
        bonus=True,
        model=net.state_dict(),
        optimizer=opt.state_dict(),
        python=random.getstate(),
        cpu=torch.get_rng_state(),
        gpu=torch.cuda.get_rng_state(),
        steps=c["steps"] + steps,
        score_steps=c.get("score_steps", 0) + steps,
        land_steps=c.get("land_steps", 0) + (steps if net.land else 0),
        cursor=c["cursor"] + 16,
        choices=c["choices"] + report["n"],
    )
