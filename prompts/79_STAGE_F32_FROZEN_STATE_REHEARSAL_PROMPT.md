# F32 implementation: fixed-state rehearsal from F31-U

User requested implementation on 2026-10-12, GPT-6.1 Sol/xhigh. Implement and
validate the new scientific protocol; this turn does not launch production or
schedule monitoring. Preserve F31/F30R sources, bytes, mtimes, reports and windows.

The accepted executable contract is docs/stage-f32-frozen-state-rehearsal.md:
five verified U starts and full Adam; U currentKL.10, K currentKL.20, T currentKL.10
plus fixed-parent-bankKL.10; all decision kinds equal. Original lr .000075,
20% pool, network/schema/reward/PPO remain fixed. Reset new-experiment RNG/collector,
then restore complete state within F32. Reference teacher remains original F21.

15 pilot routes32768 / formal262144; new totals491520/3932160; four all-route
65536 barriers. Visible-state banks per replicate:22 tables*8/2/2 seeds*4 seats
for formal/pilot/probe, isolated namespaces. Fixed table/game/row sampling2048
per update, four epochs reuse; teacher data never enters PPO returns/advantages.
Calibration5*28*6=840 shards; evaluation21*28*48=28224/112896 games.

Nine contrasts, crossed five-lineage/48-seed bootstrap10000/30032; two primary
T-U>=.10,T-K>=.05 with97.5% CI lower>0,4/5positive/all>=-.10. All repair/pool/
six-table/28-table guards exactly as contract. No best-run/endpoint selection,
partial outcome inspection, changed thresholds or automatic promotion.

Strict real-checkpoint loading must exercise intermediate checkpoints through
mechanism/statistics/audit/delivery, covering the F31 optimizer=None failure.
G1/G5 full validation plus real15-route two-update INSTRUMENT. Independent numeric
audit uses multiplicities/einsum and dynamic count checks at1e-12. Run updater U
equivalence, teacher read-only, bank RNG isolation, same/cross-process recovery,
transaction/native PID-tick/lease/receipt and historical preservation tests.

New production window requires later explicit72-hour stop; engineering6h with
one <=90min normal first-G1 repair before freeze/production. Budget and deadlines
are frozen once; no shrink/extension. Each stage commits separately. Native WD
independent from quiet30min monitor; all calculation D-60min and all exit at D.
Code locally committed and blob-verified before production; remote push at most
2*30sec, failurePUSH_PENDING independent. Use new branch, exact-file stage only;
33 historical untracked files retained. Report max+1 separately; no main/Tag/H1.

Actual implemented core functions follow; the runner separately binds the complete frozen source.


```python
def fork_f31_u(
    path: Path, expected_sha: str, config: PPOConfig, fresh_seed: int
) -> tuple[Any, Any, dict[str, Any]]:
    if file_sha256(path).upper() != expected_sha.upper():
        raise ProtocolViolation("F31 start checkpoint changed")
    torch = require_torch()
    model = build_policy(config).to(config.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
    payload = load_checkpoint(path, model, optimizer, config)
    if (
        payload["global_env_steps"] != 2_872_864
        or payload["update_count"] != 1409
        or any(group["lr"] != 7.5e-5 for group in optimizer.param_groups)
        or not optimizer.state
    ):
        raise ProtocolViolation("unexpected F31-U starting identity")
    seed_everything(fresh_seed)
    return model, optimizer, payload
```


```python
def auxiliary_loss(
    arm: str,
    on_logits: Any,
    on_parent_logp: Any,
    on_mask: Any,
    bank_logits: Any | None = None,
    bank_parent_logp: Any | None = None,
    bank_mask: Any | None = None,
) -> Any:
    on = parent_policy_kl(on_logits, on_parent_logp, on_mask)
    if arm == "U":
        return 0.10 * on
    if arm == "K":
        return 0.20 * on
    if arm != "T" or any(x is None for x in (bank_logits, bank_parent_logp, bank_mask)):
        raise ValueError("unknown arm or missing rehearsal batch")
    return 0.10 * on + 0.10 * parent_policy_kl(bank_logits, bank_parent_logp, bank_mask)
```


```python
def rehearsal_indices(
    bank: Sequence[Sequence[np.ndarray[Any, Any]]], sampler_seed: int, update_index: int
) -> np.ndarray[Any, Any]:
    if (
        len(bank) != 22
        or type(update_index) is not int
        or update_index < 0
        or type(sampler_seed) is not int
        or sampler_seed < 0
        or any(not games or any(not len(rows) for rows in games) for games in bank)
    ):
        raise ValueError("invalid rehearsal hierarchy")
    rng = np.random.default_rng(np.random.SeedSequence([sampler_seed, update_index]))
    result = np.empty(2048, dtype=np.int64)
    for j in range(2048):
        games = bank[int(rng.integers(22))]
        rows = games[int(rng.integers(len(games)))]
        result[j] = rows[int(rng.integers(len(rows)))]
    return result
```


```python
def load_readonly(path: Path, expected_sha: str, config: PPOConfig) -> Any:
    if file_sha256(path).upper() != expected_sha.upper():
        raise ProtocolViolation("readonly checkpoint changed")
    torch = require_torch()
    with torch.random.fork_rng(devices=[]):
        model = build_policy(config).to(config.device)
        optimizer = torch.optim.Adam(model.parameters(), lr=config.learning_rate)
        load_checkpoint(path, model, optimizer, config)
    model.eval().requires_grad_(False)
    return model
```
