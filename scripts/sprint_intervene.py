"""Distil three behavior policies, retaining a single legal-action network at inference."""

import math
import time

import sprint_cache as cache
import sprint_core as core
import sprint_play as play
import sprint_train as bc
from n09_random_evolver import require
from sprint_core import store

FILES = list(
    dict.fromkeys(
        play.FILES
        + bc.FILES
        + [
            "scripts/sprint_followup.py",
            "scripts/sprint_intervene.py",
            "prompts/prompt238_POLICY_DISTILLATION.md",
        ]
    )
)
TEACHERS = ["Public", "Repeat", "Elite"]
TEMP = 1.3
SEED = 20261227
EPOCHS = 6


def target(logits: list):
    import torch

    return torch.stack([(z / TEMP).softmax(1) for z in logits]).mean(0)


def objective(logits, prob, y, weights):
    from torch.nn import functional as F

    ce = F.cross_entropy(logits, y, reduction="none")
    kl = F.kl_div((logits / TEMP).log_softmax(1), prob, reduction="batchmean")
    return 0.7 * TEMP**2 * kl + 0.3 * (ce * weights).sum() / weights.sum(), kl, ce


def main() -> None:
    core.guard(seconds=80)
    policies = [store.record("candidates/" + k) for k in TEACHERS]
    require(
        all(p["features"] for p in policies) and len({p["sha"] for p in policies}) == 3, "teachers"
    )
    require(store.record("screen")["winner"] == policies[-1], "student identity")
    info = store.record("cache/done")
    shards = info["shards"][1:]
    core.freeze(
        "distill",
        FILES,
        dict(
            policies=policies,
            shards=[s["sha"] for s in info["shards"]],
            temperature=TEMP,
            seed=SEED,
        ),
    )
    bc.device()
    import torch

    start = time.monotonic()
    torch.manual_seed(SEED)
    teachers = [play.model_for(p).cuda().eval().requires_grad_(False) for p in policies]
    student = play.model_for(policies[-1]).cuda()
    opt = torch.optim.AdamW(student.parameters(), lr=0.00003, weight_decay=0.01, fused=True)
    rng = torch.Generator().manual_seed(SEED)
    dev = [torch.from_numpy(t).cuda() for t in cache.load(info["shards"][0])]
    rank_scale = torch.tensor([0.0, 2.0, 1.25, 0.75, 0.5], device="cuda")
    cached = {}
    history = []
    for epoch in range(1, EPOCHS + 1):
        core.guard(True, 75)
        path = f"distill/step{epoch:02d}"
        saved = store.record(path)
        if saved:
            obj = bc.train.restore(saved["path"], saved["sha"])
            student.load_state_dict(obj["model"])
            opt.load_state_dict(obj["optimizer"])
            rng.set_state(obj["rng"])
            history.append(saved)
            continue
        student.train()
        total = torch.zeros(4, device="cuda")
        steps = seen = 0
        for j, index in enumerate(torch.randperm(len(shards), generator=rng).tolist()):
            if j % 8 == 0:
                core.guard(True, 25)
            item = shards[index]
            x, k, e, y, _, rank = [torch.from_numpy(t).cuda() for t in cache.load(item)]
            if index not in cached:
                with torch.no_grad():
                    soft = torch.cat(
                        [
                            target(
                                [
                                    teacher(x[q : q + 512], k[q : q + 512], e[q : q + 512])[0]
                                    for teacher in teachers
                                ]
                            )
                            for q in range(0, len(y), 512)
                        ]
                    )
                    require(
                        torch.isfinite(soft).all()
                        and (soft[k == 256] == 0).all()
                        and torch.allclose(soft.sum(1), torch.ones_like(y, dtype=torch.float32)),
                        "teacher support",
                    )
                    cached[index] = soft
            probs = cached[index]
            for ix in torch.randperm(len(y), generator=rng).split(512):
                ix = ix.cuda()
                logits, _ = student(x[ix], k[ix], e[ix])
                loss, kl, ce = objective(logits, probs[ix], y[ix], rank_scale[rank[ix]])
                opt.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(student.parameters(), 1.0, error_if_nonfinite=True)
                opt.step()
                total[0] += loss.detach() * len(ix)
                total[1] += kl.detach() * len(ix)
                total[2] += ce.detach().sum()
                total[3] += (logits.argmax(1) == y[ix]).sum()
                steps += 1
                seen += len(ix)
        require(
            seen == info["train"] and steps == sum(math.ceil(r["n"] / 512) for r in shards),
            "budget",
        )
        ce, hits = bc.validate(student, dev)
        blob = bc.train.pack(
            dict(model=bc.train.weights(student), optimizer=opt.state_dict(), rng=rng.get_state())
        )
        store.pair(path + ".pt", blob)
        row = dict(
            epoch=epoch,
            steps=steps,
            path=path + ".pt",
            sha=store.sha(blob),
            objective=float(total[0]) / seen,
            kl=float(total[1]) / seen,
            train_ce=float(total[2]) / seen,
            train_acc=float(total[3]) / seen,
            dev_ce=ce,
            dev_acc=float(hits.float().mean()),
            dev_hits=int(hits.sum()),
        )
        store.record(path, row)
        history.append(row)
        print(
            "distill",
            epoch,
            steps,
            round(ce, 5),
            row["dev_hits"],
            round(time.monotonic() - start),
            flush=True,
        )
    best = min(history, key=lambda r: r["dev_ce"])
    student.load_state_dict(bc.train.restore(best["path"], best["sha"])["model"])
    ce, hits = bc.validate(student, dev)
    require(abs(ce - best["dev_ce"]) < 1e-6 and int(hits.sum()) == best["dev_hits"], "reload")
    from full_evolver_policy import KINDS

    kind = {}
    for j, d in enumerate(KINDS):
        mask = dev[4] == j
        kind[d.value] = dict(dev=int(mask.sum()), hits=int(hits[mask].sum()))
    result = dict(arm="Distill", run=core.RUN, features=True, path=best["path"], sha=best["sha"])
    store.record(
        "bc/Distill/done",
        dict(
            seed=SEED,
            train=info["train"],
            dev=info["dev"],
            history=history,
            best=best,
            by_kind=kind,
            policy=result,
        ),
    )
    store.record("candidates/Distill", result)


if __name__ == "__main__":
    main()
