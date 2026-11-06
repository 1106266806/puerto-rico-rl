# Old-P objective refinement 01

Authorized by the explicit PLEASE IMPLEMENT instruction in prompt166. The planning-only
sentence copied inside the approved plan describes the earlier read-only turn; it does
not restrict the now-authorized qualification, production or heartbeat.

Task EXPERT_POOL_OBJECTIVE_REFINEMENT_01; Sol 6.1/xhigh, one primary agent. A/B/C each
start from all three immutable P0/P1/P2 registry weights of GENERALIST_FACTORIAL_01.
Same MLP, empty Adam, fresh paired environments/RNG; no inherited optimizer or in-flight
games. Parents share C1M ancestry; do not describe them as independent random initializations.

A: original terminal_rank, semantic gamma .99. B: same reward, gamma 1. C: gamma 1,
terminal_rank + .1*tanh((own final score - mean three opponents' final scores)/20).
Only final scores are used. Lambda .95; internal microsteps have gamma=lambda=1.
Original FP32 PPO, LR3e-4, clip.2, 4 epochs/batch256, value coefficient.5, entropy.01,
gradient clip.5, observation/action/rules interfaces unchanged. All 9 models receive
128 updates of 2048 microsteps: 1152 updates, 2359296 samples. Update/parent/A-B-C order.
Fixed 32-game schedule and four-seat groups exactly as generalist-factorial-protocol.md;
25% games contain train Evolver, no new snapshots, teacher, search or curriculum.

Per-update decision categories split forced/nonforced, report distinct rollout row counts,
semantic commits, optimization-row-weighted actor/value loss, entropy, KL and clipping.
At 1/32/64/128 inspect first minibatch shared encoder actor/weighted-value gradients without
stepping an optimizer or drawing RNG. Diagnostic toggle must preserve full next-update state.
Completed games replay existing actions for first-six-round opportunities, builds, population,
productive capacity, sales, positive-cash passes and cash ledger. These are diagnostics,
not extra on-policy samples and not inputs to the policy.

DEV: final D1-D8 H_role, 9 new + P0/P1/P2 + E6/Strategic, 352 each =4928.
Sensitivity sample/argmax: 12 conditions, D1/D2/D3/D7, four scenes/four seats =1536.
At64: 9 new H_role on D1/D2/D3/D7, four scenes/four seats =576. D2 indices
0/8/16/24, others0/2/4/6 from final scenario list; parent baselines are final baseline
rows, not extra games. DEV total7040, no crossplay. Midpoint never selects or extends.

Same three-category equal weighting and four-seat scene blocks as prior protocol.
10000 paired stratified bootstrap, parent paths synchronously resampled. Mechanisms B-A,
C-B: gain>=.10, all3 positive, two-comparison Bonferroni97.5% CI lower>0.
Practical A/B/C vs paired P: gain>=.10, all3 positive, three-candidate98.333333% CI lower>0;
D2 gain>=.20, all3 positive, win gain>=.05; each family and sensitivity-mode/focal-D2
point guardrail >=-.10. Guardrails do not prove statistical noninferiority.
Select worst-family rank, macro rank, then A/B/C; retain all3 parents, numerical tie1e-12.
Only eligible candidates admit the unchanged3584 TEST and original confirmation rules.
No TEST result flows back into tuning. Reward/margin improvement alone is not strength.

Qualification: A mathematical path equivalence; clocks, bootstrap/terminal/ties/bounds;
all3 objectives full updates, collection137/optimization7 interruption, F cold next-update
equivalence; discrete exact/FP32 atol=rtol1e-5. Nine initial parent/empty-Adam/RNG identities;
diagnostic on/off full-state equivalence; hidden-state perturbation, real Mayor/storage
nonzero cursors; native duplicate supervisor/timeout/write interruption/resource/exit tests.
Qualification and production counts separate. Preserve old failures and cumulative causes.

One learner/two workers/four environments. Existing 6GiB process-tree ceiling, 6GiB system
available floor, CUDA allocated/peak4GiB/free1.5GiB, C/D/F free15/30/15GiB remain.
Native bounded units600s train/300s four-seat eval,120s reclaim, complete D/F checkpoints
each update. Local committed frozen source is the start gate; normal push retries once,
then PUSH_PENDING does not block otherwise authorized computation. Full estimate is
progress-only, never an admission veto. Original scientific source and old manifests sealed.

Beijing2026-11-09: repair07:00, science07:30, report08:00, normal writes/Git08:10,
external witness08:20, every owned process exited08:30. Real same-chat30minute heartbeat,
Sol/xhigh identity, unique controller, ordinary engineering repair/requalify/local commit
then continue; scientific identity/definition/integrity issues stop affected dispatch.
Completion requires report, D/F SHA inventories, Git evidence and independent late-writer
exit proof before heartbeat deletion. No main/Tag/promotion/deployment. Missing work is
reported explicitly, never reduced and called complete.
