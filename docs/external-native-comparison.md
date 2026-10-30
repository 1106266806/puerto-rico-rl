# Native action comparison 01

Authorized scope: prompt 130. Isolated candidate; old baseline files and old
100-game experiment remain unchanged. No training or pool admission.

## Qualification

Restore native worker-by-worker, crop-deduplicated Mayor choices; original
Competition windrose/warehouse ordering versus TAG warehouse-first ordering.
Automatic forced steps do not consume search depth. Complete decisions are
translated to the existing schema-3 micro sequence and committed through core.
No authoritative rules or observation schema changes.

Differential oracle uses Competition f533fb2 original engine functions and AST
of original valid_action_mask (unchanged function), plus actual official TAG
v4 JAR 5e3ddd8023d4ba76de03cec7fd684f520d11cb09c78ab972fe5e2180f6b9c48f.
Ten random complete games per dialect test intermediate actions; all 0/1/2
counts of three goods plus two tobacco barrels, with 0..3 warehouse slots,
exercise storage boundaries. Compare terminal plans, TAG action heuristic,
clone isolation, replay and invariants. These establish the tested decision
translation, not equality of the upstream engines' different overall rules.
TAG's native heuristic costs small market=2/small warehouse=2 are retained for
worker placement; actual prices remain our catalog's 1/3.

## Fixed small comparison

Two arms: baseline geometry and native geometry. Both use original Competition
Max-N UCT and TAG v4 MCTS, rollout/tree depth 40, existing heuristic/selection
parameters. The Competition loop changes only its iteration stopping condition;
TAG uses native BUDGET_TIME. F21M s0M u64 and Evolver row6 remain fixed.

8 scored full games: one new seed 9400300, four cyclic seat rotations, paired
baseline/candidate in each rotation. Even rotations baseline first, odd rotations
candidate first. Policy RNG seed is seed+rotation (TAG +1). Only one seed block:
descriptive screening, no confidence or strength recovery/promotion claim.
Simultaneously replacing both search players measures joint table impact and
does not identify each change's independent causal effect.

Each search policy gets **0.300 seconds per complete semantic decision**,
divided among its remaining micro choices. Both arms use the same allowance;
forced decisions need no search. This is equal time allowance, not guaranteed
identical realized CPU/wall time. One indivisible rollout can overrun; record
actual semantic-decision and full-game times. No claiming exact cost matching
if measured costs differ. Separate engineering seed9300300, 0.050 seconds,
one game per arm; never combine with scored data.

## Freeze, persistence and safety

Local validated commit and SHA inventories precede execution. Reuse pinned
assets and verified independent backups from EXTERNAL_MIXED_100_01/frozen01;
copy new Java classes/source inventories and outputs to persistent primary
D:/PuertoRicoArtifacts/EXTERNAL_NATIVE_COMPARE_01 and independent backup
C:/Users/Lenovo/PuertoRicoArtifactBackup/EXTERNAL_NATIVE_COMPARE_01.
Existing restore/load qualification is inherited only for unchanged input bytes.
New source/binary copies are actually restored and rehashed before scored work.

Reuse experiment_ops.native Job guard, Deadline, atomic publish and copy_verified.
One process at a time, one Torch/BLAS thread, no GPU. Each game ceiling180sec;
dispatch only if ceiling+10sec fits before compute cutoff14:00 +08:00.
Unknown exit, replay, identity or backup failure stops subsequent dispatch.
No automatic scientific retries. Every accepted game has full semantic replay,
final hash, scores, timing, config identity, and an independent verified backup.
The two engineering full games test the actual entry point before scored work.
Original native guard timeout/kill-tree/atomic-write qualifications are inherited
from the unchanged prior runner; no new lifecycle mechanism is introduced.

Report scores, paired change, wins/ranks and actual time; preserve partial or
failed records. GitHub push is separate from local compute admission.
