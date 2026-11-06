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
        if self.trainer.updates + 1 in (1, 32, 64, 128) and not data["metrics"]:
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

    def finish(self) -> Any:
        for key, row in self.rows.items():
            loss = self.losses[key]
            n = loss["optimization_rows"]
            row["optimization_rows"] = int(n)
            row.update({k: v / n for k, v in loss.items() if k != "optimization_rows"})
        return dict(
            categories=self.rows,
            gradient=self.gradient,
            counts_are_rollout_rows=True,
            losses_include_four_epochs=True,
        )
