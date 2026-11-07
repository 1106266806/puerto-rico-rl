"""Observational PPO metrics; no optimizer calls, RNG draws or tensor mutation."""

from collections import defaultdict
from typing import Any

import torch


class Diagnostics:
    def __init__(self, trainer: Any):
        self.trainer = trainer
        self.rows: dict[str, Any] = {}
        self.losses: Any = defaultdict(lambda: defaultdict(float))
        self.gradient: dict[str, Any] | None = None

    def batch(self, data: dict[str, Any]) -> None:
        ids = data["ids"]
        indices = ids.cpu().tolist()
        masks = data["mask"][ids]
        selectable = masks.sum(1) > 1
        frames = data["frames"]
        ratio = data["ratio"]
        adv = data["advantage"][ids]
        actor = torch.maximum(-adv * ratio, -adv * ratio.clamp(0.8, 1.2))
        value = 0.5 * (data["value"] - data["target"][ids]).square()
        entropy = data["distribution"].entropy()
        kl = (ratio - 1) - ratio.log()
        clip = ((ratio - 1).abs() > 0.2).float()
        groups: Any = defaultdict(list)
        for i, index in enumerate(indices):
            groups[(frames[index]["decision"], bool(selectable[i]))].append(i)
        if not data["metrics"]:
            # Original frames are in rollout order, independent of minibatch permutation.
            for index, frame in enumerate(frames):
                forced = int(data["mask"][index].sum()) == 1
                key = frame["decision"] + ("/forced" if forced else "/nonforced")
                row = self.rows.setdefault(key, dict(rows=0, semantic_commits=0))
                row["rows"] += 1
                row["semantic_commits"] += int(
                    data["rows"][index // 4]["semantic_commit"][index % 4]
                )
        for (kind, nonforced), positions in groups.items():
            key = kind + ("/nonforced" if nonforced else "/forced")
            row = self.losses[key]
            row["optimization_rows"] += len(positions)
            for name, tensor in (
                ("actor_loss", actor),
                ("value_loss", value),
                ("entropy", entropy),
                ("approx_kl", kl),
                ("clip_fraction", clip),
            ):
                row[name] += float(tensor[positions].detach().double().sum())
        if not data["metrics"]:
            parameters = tuple(self.trainer.model.encoder.parameters())
            a = torch.autograd.grad(
                data["policy"], parameters, retain_graph=True, allow_unused=True
            )
            v = torch.autograd.grad(
                0.5 * data["value_loss"], parameters, retain_graph=True, allow_unused=True
            )
            actor_norm = sum(float(x.detach().double().square().sum()) for x in a if x is not None)
            value_norm = sum(float(x.detach().double().square().sum()) for x in v if x is not None)
            dot = sum(
                float((x.detach().double() * y.detach().double()).sum())
                for x, y in zip(a, v, strict=True)
                if x is not None and y is not None
            )
            self.gradient = dict(
                actor_norm=actor_norm**0.5,
                weighted_value_norm=value_norm**0.5,
                dot=dot,
                cosine=dot / max((actor_norm * value_norm) ** 0.5, 1e-30),
                optimizer_updates_added=0,
                scope="first minibatch shared encoder",
            )
            model = self.trainer.model
            actor_parameters = model.actor_parameters()
            actor_grad = torch.autograd.grad(
                data["policy"], actor_parameters, retain_graph=True, allow_unused=True
            )
            value_grad = torch.autograd.grad(
                0.5 * data["value_loss"], actor_parameters, retain_graph=True, allow_unused=True
            )
            self.gradient["critic_layout"] = model.critic_layout
            if model.critic_layout == "independent":
                leak = max(
                    (float(g.detach().abs().max()) for g in value_grad if g is not None),
                    default=0.0,
                )
                if leak != 0:
                    raise ValueError("value gradient leaked into actor")
                self.gradient.update(
                    cosine=None,
                    dot=None,
                    weighted_value_norm=None,
                    value_actor_leak=leak,
                    scope="independent encoders; cross-space cosine not applicable",
                )
            self.before = [p.detach().clone() for p in actor_parameters]
            self.actor_grad = [None if g is None else g.detach().clone() for g in actor_grad]
            self.parameters = actor_parameters
            import numpy as np

            rows = data["rows"]
            r = np.array([x["rewards"] for x in rows], dtype=np.float64)
            v = np.array([x["values"] for x in rows], dtype=np.float64)
            done = np.array([x["dones"] for x in rows], dtype=bool)
            following = np.concatenate([v[1:], data["last"].detach().cpu().numpy()[None]], axis=0)
            values = dict(
                raw_advantage=np.asarray(data["advantages"]).reshape(-1),
                normalized_advantage=data["advantage"].detach().cpu().numpy(),
                target=data["target"].detach().cpu().numpy(),
                old_value=v.reshape(-1),
                td_residual=(r + following * (~done) - v).reshape(-1),
            )
            self.distributions = {}
            labels = [
                f["decision"] + ("/forced" if n == 1 else "/nonforced")
                for f, n in zip(frames, data["mask"].sum(1).cpu().tolist(), strict=True)
            ]
            selections = {
                category: [i for i, label in enumerate(labels) if label == category]
                for category in self.rows
            }
            for key, tensor in values.items():
                self.distributions[key] = {}
                for category in self.rows:
                    selected = selections[category]
                    x = tensor[selected].astype(float)
                    self.distributions[key][category] = dict(
                        n=len(x),
                        mean=float(x.mean()),
                        std=float(x.std()),
                        min=float(x.min()),
                        max=float(x.max()),
                    )

    def after_step(self) -> None:
        if not hasattr(self, "before"):
            return
        dot = gg = dd = 0.0
        for p, b, g in zip(self.parameters, self.before, self.actor_grad, strict=True):
            delta = p.detach().double() - b.double()
            dd += float(delta.square().sum())
            if g is not None:
                gg += float(g.double().square().sum())
                dot += float((g.double() * delta).sum())
        self.gradient["actual_adam_actor_alignment"] = (
            -dot / (gg * dd) ** 0.5 if gg * dd > 0 else None
        )
        self.gradient["actor_step_norm"] = dd**0.5
        del self.before, self.actor_grad, self.parameters

    def finish(self) -> Any:
        for key, row in self.rows.items():
            loss = self.losses[key]
            n = loss["optimization_rows"]
            row["optimization_rows"] = int(n)
            row.update({k: v / n for k, v in loss.items() if k != "optimization_rows"})
        return dict(
            categories=self.rows,
            gradient=self.gradient,
            distributions=getattr(self, "distributions", {}),
            counts_are_rollout_rows=True,
            losses_include_four_epochs=True,
        )
