"""Retrospective diagnostic on Report293's already opened panel. No new rollouts."""

import gzip
import hashlib
import io
import json

import numpy as np
import torch

import final_noon_scale as job

s = job.s
tr = job.tr
depth = job.depth


def read(run, path):
    p, q = (root / run / path for root in (s.PRIMARY, s.BACKUP))
    raw = q.read_bytes()
    if p.samefile(q) or p.read_bytes() != raw:
        raise ValueError("artifact drift")
    for f in p, q:
        if (
            f.with_suffix(f.suffix + ".sha256").read_text().strip()
            != hashlib.sha256(raw).hexdigest()
        ):
            raise ValueError("digest mismatch")
    return json.loads(gzip.decompress(raw)) if q.suffix == ".gz" else raw


def diagnostic():
    job.setup()
    s.resources()
    specs = read(depth.RUN, "control/freeze.json.gz")["specs"]["probe"]
    archived = read(depth.RUN, "control/probe.json.gz")
    base = s.FrozenN08Y(depth.ASSETS)
    inputs = []
    labels = []
    for spec in specs:
        case = read(depth.RUN, s.case_path(spec))
        if case["spec"] != spec or not case["source"]["replay_verified"]:
            raise ValueError("old panel")
        root = case["root"]
        inputs.append(tr.tensor_row(root, spec["seat"], base))
        ranks = s.rank_rows(case)
        orig = root["original"]
        gain = {a: np.mean([r[orig] - r[a] for r in ranks[4:]]) for a in ranks[0]}
        labels.append((orig, gain, s.pick(ranks[:4], orig) != orig))
    rows, legal, original = [torch.as_tensor(np.stack(x)) for x in zip(*inputs, strict=True)]
    draws = depth.bootstrap(48)
    results = {}
    estimates = {}
    for level in (1, 2, 4):
        prefix = f"level{level}"
        if not (s.BACKUP / job.RUN / prefix / "trained.json.gz").exists():
            continue
        ends = read(job.RUN, prefix + "/trained.json.gz")["ends"]
        for arm in job.ARMS:
            for step in sorted({512, level * 512, 2048}):
                models = []
                for r in tr.REPLICAS:
                    path = f"{prefix}/checkpoints/{arm}{r}/{step:04d}.pt"
                    raw = read(job.RUN, path)
                    checkpoint = torch.load(io.BytesIO(raw), map_location="cpu", weights_only=True)
                    end = next(x for x in ends if x["arm"] == arm and x["replica"] == r)
                    if checkpoint["step"] != step or any(
                        end[k] != v for k, v in checkpoint["identity"].items()
                    ):
                        raise ValueError("endpoint")
                    model = tr.model_for(arm, r, depth.ARCH)
                    model.load_state_dict(checkpoint["model"])
                    models.append(model.eval())
                scores = depth.scores(models, rows, original)
                panel = np.empty((48, 2, 4, 4))
                for i, (orig, gain, eligible) in enumerate(labels):
                    spec = specs[i]
                    p = scores[i]
                    forced = max(set(gain) - {orig}, key=lambda a: (p[tr.ROLE_SLOT[a]], -a))
                    actual = tr.ROLE_IDS[depth.select_role(p, legal[i].numpy(), int(original[i]))]
                    panel[spec["index"], s.MAIN_TABLES.index(spec["table"]), spec["seat"]] = (
                        gain[forced] if eligible else 0,
                        gain[actual],
                        actual != orig,
                        eligible,
                    )
                key = f"{arm}{level}_{step}"
                estimates[key] = panel.mean(axis=(1, 2))
                results[key] = dict(
                    forced=depth.effect(estimates[key][:, 0], draws, 0.05),
                    gated=depth.effect(estimates[key][:, 1], draws, 0.05),
                    changed=int(panel[..., 2].sum()),
                    opportunities=int(panel[..., 3].sum()),
                    changed_on_opportunity=int((panel[..., 2] * panel[..., 3]).sum()),
                    gated_on_opportunity=float((panel[..., 1] * panel[..., 3]).mean()),
                    gated_elsewhere=float((panel[..., 1] * (1 - panel[..., 3])).mean()),
                    outcomes=[
                        int(((panel[..., 2] > 0) & (np.sign(panel[..., 1]) == sign)).sum())
                        for sign in (1, 0, -1)
                    ],
                )
                if level == 1 and step == 512:
                    for metric, old in (("forced", "forced"), ("gated", "deployed")):
                        if results[key][metric]["mean"] != archived["arms"][arm][old]["mean"]:
                            raise ValueError("Report293 reproduction")
    differences = {}
    for name, p in estimates.items():
        if name.endswith("_2048"):
            for other in {name[:2] + "_512", name[0] + "1_2048", "S" + name[1:]} - {name}:
                differences[name + " minus " + other] = {
                    metric: depth.effect(p[:, i] - estimates[other][:, i], draws, 0.05)
                    for i, metric in enumerate(("forced", "gated"))
                }
    if "D2_2048" in estimates:
        extra = (estimates["D2_2048"] - estimates["D1_2048"]) - (
            estimates["S2_2048"] - estimates["S1_2048"]
        )
        differences["depth_data_interaction_2x"] = {
            metric: depth.effect(extra[:, i], draws, 0.05)
            for i, metric in enumerate(("forced", "gated"))
        }
    return dict(
        scope="retrospective Report293 only",
        roots=len(labels),
        results=results,
        exploratory_differences=differences,
    )


if __name__ == "__main__":
    report = diagnostic()
    (tr.ROOT / "reports/evidence/report296_retrospective.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    for k, v in report["results"].items():
        print(k, v["forced"]["mean"], v["gated"]["mean"], v["changed"])
