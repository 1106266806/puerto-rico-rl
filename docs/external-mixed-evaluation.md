# External mixed-table screening 01

This is an exploratory **100-game shared-core adapter evaluation**, not a native
upstream tournament, training run, expert certification or model promotion.
The user selected F21M as the fourth seat and expects to switch off the computer
around noon on 2026-10-30 (Asia/Shanghai).

## Fixed population and identities

- Standard four-player Basic Game, three initial coins, authoritative existing core.
- F21M: s0M, update 64, 131072 additional training samples, original parent update
  512; checkpoint SHA256
  `f953857d8ec575c25b8d36004677d70092e813d2efae7c1ac78485380986b639`.
  Repeat zero is fixed in advance; results do not describe all three repeats.
- Evolver: pinned original workbook, converted Python procedures, worksheet row 6
  from P1–P4 according to occupied absolute seat. No best-row selection from results.
  All decisions use the legacy procedures, checked against our legal action mask.
  Unsupported outputs fail the run; there is no alternative/random fallback.
- Competition: original `agents/base.py` and `agents/mcts_agent.py` at source commit
  `f533fb258242baa5d11f435d607a83f522819b92`, Max-N UCT implementation unmodified.
- TAG: official v4 JAR SHA256
  `5e3ddd8023d4ba76de03cec7fd684f520d11cb09c78ab972fe5e2180f6b9c48f`;
  official MCTS implementation with shared-core Java/Python callbacks.
- Both search variants: 60 iterations, 40 rollout steps, maximum tree depth 40 for
  TAG. TAG uses UCB_Tuned, OneTree, Open_Loop, progressive widening 2 / exponent
  0.2 and LeaderHeuristic. This replaces the standalone smoke's 40 ms budget.
- Schema-3 Mayor/storage micro-actions differ from upstream action granularity.
  TAG's macro ActionHeuristic001 formulas are mapped, including upstream quirks;
  Mayor occupancy value and storage price are extended linearly to count actions.
  Its native simulation model and native action interface are **not** retained.
  Competition likewise searches our schema-3 actions and shared-core scores.
  Thus names explicitly include `shared`; rankings apply to these budgeted variants.

Seeds: 9200300..9200324, each with four cyclic seat rotations. Every policy appears
in every absolute seat 25 times. Six base order permutations cycle across seed
blocks; 25 is not divisible by six, so opponent adjacency is approximately balanced.
There are **25 independent seed blocks**, not 100 independent seeds. Engineering
seeds start at 9100300 and never contribute to these scores.

Policy seed is game seed * 100 + index, with offsets 0/1/2 for Evolver/Competition/
TAG; Evolver's VB seed is reduced modulo 2**24, as required by its original RNG.
F21M uses deterministic masked argmax. Each game gets fresh policy state.

## Information and validation

Evolver accepts only filtered observations. Opponent VP totals are reconstructed
from public earning events. Search roots replace the real RNG, seed and hidden
plantation order; clones preserve one sampled world for a decision. Remaining
tile multiset/discard identities are public-recall quantities. No future hidden
order or actual opponent secret VP fields are used to evaluate a move.
Tests perturb hidden order/RNG/VP and require identical sampled states; branch
clones cannot mutate the live engine. The fast advance wrapper is checked against
the existing environment step for a complete game, including micro-state equality.

Every counted game must terminate, pass basic invariants and exactly reproduce
its terminal state hash by replaying semantic actions in the authoritative core.
The parent validates the replay and score again before committing a receipt.
Failures stop new dispatch; failed/uncommitted games are never dropped from the
fixed 100-game population or replaced with easier seeds.

## Execution and recovery

Reuse `experiment_ops.native` Job, kernel lock, native deadline and atomic receipt
helpers. At most two CPU worker processes, Torch/BLAS one thread each. No GPU and
no changes to another training process. A per-game native ceiling is 600 seconds;
dispatch requires that ceiling plus ten seconds fit before compute end. This is
an enforced bound, not an estimate of typical duration.

Current window: compute ends **2026-10-30 11:50 +08:00**, report/content by 11:55,
final writing/exit by 11:58. Dispatch and native Job supervision enforce the
compute end even if the chat is interrupted. No background heartbeat or overnight
restart is requested. Further execution uses a newly authorized window identity,
the original configuration and verified receipts; closed windows remain closed.

Before formal scoring, commit all execution code/tests/protocol locally, verify
the source closure against the commit, and freeze SHA256 inventories. GitHub push
is independent under training-standard section 6. Inputs use persistent primary
and separate backup copies; checkpoint restore from the existing C: backup is
actually loaded. Generated opponent assets and results stay out of Git. C: and D:
volumes are recorded, but independent physical-device protection is not claimed.

Each completed game is atomically published, copied and verified in the backup,
then accepted by matching immutable receipts in both locations. On continuation,
recheck receipt hash, configuration, seed/seat identity and replay before skipping
a completed game. A fully written result without a receipt is validated and
backed up before recovery; incomplete pending files never count. Backup failure
stops dispatch. No automatic retries of unknown scientific/identity failures.

Report shared first-place credit (1 / tied winners after the standard tie break),
average competition rank, average score, paired score margin, seat breakdown and
decision/elapsed costs. Confidence intervals, if reported, resample whole seed
blocks and require complete four-rotation blocks. Partial progress is descriptive
only and never used for promotion or selecting a stronger model/checkpoint.
