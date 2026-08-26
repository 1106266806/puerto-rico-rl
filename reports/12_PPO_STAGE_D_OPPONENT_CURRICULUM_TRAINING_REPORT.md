# PPO Stage D Opponent Curriculum Training Report — PAUSED

Date: 2026-08-26  
Prompt: prompts/10_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_PROMPT.md  
Branch: feature/ppo-stage-d-curriculum  
Ruleset: basic-4p-v1  
Reward: terminal_rank

## Status

Stage 1 and Stage 2 passed their promotion gates. Stage 3 was started and has a verified checkpoint at global step 1,150,000, but the requested final holdout and Stage 3 promotion gate are pending. Work is paused.

The safe resume point is:

~~~
checkpoint: runs/ppo_baseline/stage_d_curriculum/phase3/pause_continuation_1050000_to_1150000/checkpoints/step_001150000.pt
global_env_steps: 1,150,000
update_count: 567
episode_cursor: 5,705
sha256: 38DDBD9ADD6CB2058759F9AF45D3DC85E34FE9592011C2540AC2B5CA9C390F1A
optimizer_state_entries: 8
action_schema_version: 3
observation_schema_version: 2
ruleset_version: basic-4p-v1
reward_type: terminal_rank
~~~

The pause state is recorded at runs/ppo_baseline/stage_d_curriculum/pause_state.json. From the repository root, the one-command continuation is:

~~~powershell
python scripts/resume_stage_d.py
~~~

It resumes from the checkpoint above, writes to phase3/resume_after_pause_1150000_to_1300000, and runs the remaining 150,000 steps to the configured Stage 3 target of 1,300,000. The checkpoint sidecar SHA-256 and metadata were verified before pausing.

The requested pause time was 17:55 local time. The safe checkpoint was written at 17:59:17 because the bounded continuation reached its checkpoint boundary during the pause window. No Python training process remains. No incomplete state is used as the resume point.

## Frozen starting point and protocol

Stage D started from the frozen Stage C champion:

~~~
id: A_terminal_rank_500k
global step: 500,000
checkpoint: runs/ppo_baseline/stage_c_20260826_terminal_rank/checkpoints/step_000500000.pt
sha256: 48D445D4F07E3A650372F2DB9976FCDD151F936C5F66A8F098E4828A472960CD
~~~

The base PPO configuration remained the Stage C terminal-rank configuration: shared 128-128 ReLU MLP, action masking, persistent PPO lanes, canonical seat handling, and full optimizer/policy/value checkpoint recovery. Frozen opponent candidates were A, B, and C, with RandomBot (R) and StrategicHeuristicBot (S). Training uses base + stride * episode_id with base 700000 and stride 1000003.

The new evaluation seed sets are disjoint from the Stage C/C5 ranges and from one another. Stage 1 used 11000/17000, Stage 2 used 12000/18000, Stage 3 uses 13000/19000, final holdout uses 14000, determinism uses 15000, and recovery uses 16000.

## Stage 1 — R+R+S

Training resumed from 500,000 and added 250,000 environment steps, ending at 750,000. All five configured checkpoints were written. Fixed-seed milestone validation selected 550,000 rather than the latest checkpoint because later checkpoints degraded on D+RRR.

| checkpoint | SHA-256 |
|---:|---|
| 550,000 | E75AF1AD5C25672EA5263A0E014CB1E052F22916C7F08FF54B0EBBE297B40481 |
| 600,000 | 7AA5139F2BAEEED7EEA4D0F1763DB839EE1155633E8CCBEEC3B0043F0A879804 |
| 650,000 | 2FFEEC7D18D0638FF7978DB05F495477572688E8D17FB33B12667ADA181C6793 |
| 700,000 | 156D9888DF21518B08BB517002223DC6C5A719597F03BB6C264DE2DE20973290 |
| 750,000 | 7646C3BB8AFBF9829593A85AFF9C62B159EBFBD3AD5C8DD155C8A35A7997A1DC |

The selected 550,000 checkpoint was evaluated on 64 fresh seeds against frozen A.

| protocol | D first | D rank | D VP | D margin | delta first | rank improvement | delta VP | delta margin |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| D+RRR | 0.7454 | 1.3717 | 39.761 | -1.632 | +0.0404 | +0.0378 | +4.266 | +0.067 |
| D+SRR | 0.0560 | 2.0195 | 40.521 | -19.393 | +0.0384 | +0.0495 | +5.220 | +5.965 |

Training health was clean: 125 PPO updates, 250,000 samples, 0 NaN, 0 Inf, 0 illegal actions, and 0 empty masks. Learner seat counts were 304/304/304/304. R/R/S opponent seat coverage was balanced to approximately 100% for every seat.

Promotion gate: PASS.

## Stage 2 — R+S+S

Stage 2 resumed from the selected 550,000 checkpoint and added 250,000 steps, ending at 800,000. Fixed-seed milestone validation covered 600,000 through 800,000; 800,000 was selected because it was the only checkpoint with clear simultaneous improvement on D+SSR and D+SSS while recovering D+RRR.

Selected checkpoint SHA-256:

~~~
6E2FA28FD403D6B890AF6E19ABFECCADD75FA815F8E4CCBBFCA3BCD2B7BCBE51
~~~

The selected checkpoint was evaluated on 64 seeds for all four Stage 2 protocols against frozen A.

| protocol | D first | D rank | D VP | D margin | delta first | rank improvement | delta VP | delta margin |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| D+RRR | 0.7122 | 1.4421 | 31.047 | -1.552 | +0.0208 | -0.0221 | -4.327 | +0.271 |
| D+SRR | 0.1556 | 1.9049 | 40.053 | -14.647 | +0.1419 | +0.1641 | +4.287 | +10.501 |
| D+SSR | 0.1055 | 2.5332 | 36.595 | -13.511 | +0.0996 | +0.4245 | +5.448 | +11.182 |
| D+SSS | 0.0586 | 3.1523 | 32.383 | -11.609 | +0.0586 | +0.6758 | +6.563 | +10.113 |

Stage 2 training health was clean: 125 PPO updates, 250,000 samples, 0 NaN, 0 Inf, 0 illegal actions, and 0 empty masks. The R+S+S distribution contained 1,311 episodes, with learner seat counts 328/328/327/328 and full opponent seat coverage.

The two-process deterministic check produced identical evaluation-row hashes for all four protocols:

~~~
D+RRR  88996BB9276B3B12E2D489783CED0647D212C91C13FA116573C8A64A4648E0C0
D+SRR  1C268766F36C1B6ED453D9D88152A96C514AA8A4321E6F1E22AFF9DCEAC81DBE
D+SSR  79BE8EE19EA138B1046ABED4C2EAB267AD29F2FDCE9259A0811288CEB9CDDC4E
D+SSS  D311DDD4306A8487F1752D017DD54E385EDB512E1E55008D67A66F553560954D
~~~

The two-segment recovery check passed. The first segment ended at 804,096 and the second at 808,192; global step, update count, episode cursor, optimizer state, reward type, and schema continuity all passed, with 8 optimizer state entries in both loaded checkpoints.

Promotion gate: PASS.

## Stage 3 progress — mixed opponents

Stage 3 was started from 800,000 with the configured seven compositions:

~~~
S+A+B, S+A+C, S+B+C, R+A+S, R+B+S, R+C+S, A+B+C
~~~

Complete checkpoints were written at 900,000 and 1,050,000. A bounded pre-pause continuation from 1,050,000 to 1,150,000 completed and wrote the safe checkpoint listed above. The continuation consumed 100,000 samples and covered all seven compositions. Its health counters were all zero.

The remaining 150,000 steps, Stage 3 checkpoint selection, Stage 3 gate, and final holdout matrix were intentionally not run before the pause.

## Files and commands added

- configs/ppo_stage_d.json: curriculum phases, frozen candidates, seed namespaces, milestones, and gate configuration.
- src/puerto_rico/rl/stage_d.py: scheduler, balanced assignments, rollout collection, health accounting, and promotion gate.
- scripts/train_stage_d.py: full-state Stage D training and milestone checkpoints.
- scripts/evaluate_stage_d.py: balanced multi-protocol evaluation, baseline comparison, and learner-only mode.
- scripts/validate_stage_d_recovery.py: optimizer/global-step/schema continuity validation.
- scripts/resume_stage_d.py: one-command continuation from pause_state.json.
- tests/training/test_stage_d_curriculum.py: curriculum, seed isolation, assignment, and gate tests.

Focused validation performed before pausing:

~~~
pytest tests/training/test_stage_d_curriculum.py -q       PASS (8 passed)
ruff check Stage D sources and tests                       PASS
mypy scripts/resume_stage_d.py                            PASS
~~~

The full repository test/lint/type/rollout/final-holdout suite remains pending until work is resumed and Stage 3 is complete.

## Git and backup state at pause

Current branch: feature/ppo-stage-d-curriculum  
main: not modified  
Formal tag: none created or modified  
Prompt archive used: prompts/10_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_PROMPT.md  
Report archive: reports/12_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_REPORT.md

Commits created on the development branch include:

~~~
50006e6 feat: add Stage D opponent curriculum infrastructure
6416f20 test: support Stage D milestone-only evaluation
ab1280d test: add Stage D milestone validation seeds
1bff509 fix: allow bounded Stage D recovery runs
1ab6404 fix: permit Stage D checkpoint recovery
f976471 test: strengthen Stage D evaluation and recovery validation
e982002 feat: add one-click Stage D resume helper
~~~

The latest push attempt was interrupted by a GitHub TLS connection reset. The code commits remain local and should be pushed with ordinary git push when connectivity is available. Large runs artifacts are intentionally ignored by Git; their paths and SHA-256 values are recorded above and in pause_state.json.

