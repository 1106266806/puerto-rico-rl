"""C10 trunk and land clocks are independent from the economic projections."""

from __future__ import annotations

import json
import random
from typing import Any

import torch
from torch import nn

from full_evolver_policy import ACTIONS
from land_model import Branch
from land_ops import ARMS, pack, read, require, sha, unpack


class Economic(Branch):
    def __init__(self) -> None:
        super().__init__()
        self.entity = nn.Linear(32, 64, bias=False)
        self.option = nn.Linear(32, 64, bias=False)
        for m in (self.entity, self.option):
            nn.init.zeros_(m.weight)

    def forward(
        self,
        x: torch.Tensor,
        keys: torch.Tensor,
        extra: torch.Tensor,
        memory: torch.Tensor,
        entity: torch.Tensor,
        option: torch.Tensor,
    ) -> tuple:
        hidden = self.layers(
            self.project(x) + self.types + self.memory(memory) + self.entity(entity)
        )
        h = self.context(torch.cat([hidden[:, 0], hidden[:, 1], hidden[:, -1]], dim=-1))
        choice = self.embed(keys) + self.detail(extra) + self.option(option)
        context = h[:, None, :].expand_as(choice)
        score = self.policy(torch.cat((choice, context, choice * context), dim=-1)).squeeze(-1)
        return score.masked_fill(keys == ACTIONS, -1e9), self.value(h).squeeze(-1)


def restore(raw: bytes, j: int, arm: str, t: int) -> tuple:
    c = unpack(raw)
    require(
        c["cursor"] == 10240 + 16 * t
        and c["rep"] == j
        and c["complete_games"]
        and c["bonus"]
        and arm in ARMS[1:],
        "cursor",
    )
    net = Economic().cuda()
    old = [
        p
        for n, p in net.named_parameters()
        if n not in ("memory.weight", "entity.weight", "option.weight")
    ]
    opt = torch.optim.AdamW(old, lr=0.00003, weight_decay=0.01)
    opt.add_param_group(dict(params=[net.memory.weight]))
    added = [net.entity.weight, net.option.weight]
    if t == 0:
        require(
            c["arm"] == "C" and sha(raw) == json.loads(read("parents.json"))["P"][j - 1][1],
            "parent",
        )
        net.load_state_dict(
            {**c["model"], "entity.weight": net.entity.weight, "option.weight": net.option.weight}
        )
        opt.load_state_dict(c["optimizer"])
        opt.add_param_group(dict(params=added))
        c["econ_start"] = c["steps"]
        require(all(p not in opt.state for p in added), "new group")
    else:
        require(
            c["schema"] == "economic-v1"
            and c["arm"] == arm[0]
            and c["label"] == arm
            and c["land"] == "C",
            "branch",
        )
        net.load_state_dict(c["model"], strict=True)
        opt.add_param_group(dict(params=added))
        opt.load_state_dict(c["optimizer"])
    for group, steps in zip(
        opt.param_groups, [c["steps"], c["land_steps"], c["steps"] - c["econ_start"]], strict=True
    ):
        require(group["lr"] == 0.00003 and group["weight_decay"] == 0.01, "adam")
        if steps:
            for p in group["params"]:
                st = opt.state[p]
                require(
                    int(st["step"]) == steps
                    and st["exp_avg"].shape == st["exp_avg_sq"].shape == p.shape,
                    "moments",
                )
    torch.set_rng_state(c["cpu"])
    torch.cuda.set_rng_state(c["gpu"])
    random.setstate(c["python"])
    require(
        torch.equal(torch.get_rng_state(), c["cpu"])
        and torch.equal(torch.cuda.get_rng_state(), c["gpu"])
        and random.getstate() == c["python"],
        "rng",
    )
    return net, opt, c


def snapshot(net: Any, opt: Any, c: dict, report: dict, h: str, arm: str, shuffle: int) -> bytes:
    steps = c["steps"] + report["steps"]
    initial = c.get("initial", c["steps"])
    require(all(torch.isfinite(p).all() for p in net.parameters()), "weight")
    require(
        all(
            int(opt.state[p]["step"])
            == (
                steps - c["econ_start"]
                if p is net.entity.weight or p is net.option.weight
                else steps - initial
                if p is net.memory.weight
                else steps
            )
            for p in net.parameters()
        ),
        "optimizer count",
    )
    return pack(
        dict(
            schema="economic-v1",
            land="C",
            econ_start=c["econ_start"],
            arm=arm[0],
            label=arm,
            model=net.state_dict(),
            optimizer=opt.state_dict(),
            cpu=torch.get_rng_state(),
            gpu=torch.cuda.get_rng_state(),
            python=random.getstate(),
            cursor=c["cursor"] + 16,
            steps=steps,
            initial=initial,
            land_steps=steps - initial,
            choices=c["choices"] + report["n"],
            parent=h,
            complete_games=True,
            shuffle=shuffle,
            rep=c["rep"],
            bonus=True,
        )
    )


def optimize(model: Any, optimizer: Any, groups: list, step: int) -> dict:
    import numpy as np
    import torch

    require(len(groups) == 16, "batch width")
    x, k, e, memory, ent, act, y, old, value, ret = [
        torch.cat(col).cuda() for col in zip(*groups, strict=True)
    ]
    old, value = old.float(), value.float()
    adv = ret - value
    adv = (adv - adv.mean()) / (adv.std(unbiased=False) + 1e-8)
    model.train()

    def prediction(idx: Any) -> tuple:
        logits, v = model(x[idx], k[idx], e[idx], memory[idx], ent[idx], act[idx])
        logp = logits.log_softmax(1)
        lp = logp.gather(1, y[idx, None]).squeeze(1)
        entropy = -(logp.exp() * logp).sum(1)
        return lp, v, entropy, logits.argmax(1)

    initial = []
    with torch.no_grad():
        for start in range(0, len(y), 128):
            idx = slice(start, start + 128)
            lp, base, _, modes = prediction(idx)
            initial.append(modes)
            torch.testing.assert_close(lp, old[idx], atol=2e-4, rtol=1e-4)
            torch.testing.assert_close(base, value[idx], atol=2e-4, rtol=1e-4)
    rng = torch.Generator().manual_seed(step)
    metrics = []
    for _ in range(2):
        for idx in torch.randperm(len(y), generator=rng).split(128):
            idx = idx.cuda()
            lp, v, entropy, _ = prediction(idx)
            delta = lp - old[idx]
            ratio = delta.exp()
            obj = torch.minimum(ratio * adv[idx], ratio.clamp(0.8, 1.2) * adv[idx])
            vf = (v - ret[idx]).square().mean()
            loss = -obj.mean() + 0.5 * vf - 0.005 * entropy.mean()
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0, error_if_nonfinite=True)
            optimizer.step()
            metrics.append(
                [
                    float(t.detach())
                    for t in (
                        loss,
                        vf,
                        entropy.mean(),
                        ((ratio - 1) - delta).mean(),
                        ((ratio - 1).abs() > 0.2).float().mean(),
                    )
                ]
            )
    require(bool(np.isfinite(metrics).all()), "invalid update")
    with torch.no_grad():
        after = torch.cat([prediction(slice(i, i + 128))[3] for i in range(0, len(y), 128)])
    return dict(
        changed=float((after != torch.cat(initial)).float().mean()),
        n=len(y),
        steps=len(metrics),
        metric_means=dict(
            zip(
                ["loss", "value_mse", "entropy", "approx_kl", "clip_fraction"],
                np.mean(metrics, axis=0).tolist(),
                strict=True,
            )
        ),
    )
