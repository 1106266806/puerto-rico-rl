# F42 offline retention and engineering audit

Status: COMPLETE. Protocol: stage_f42_offline_retention_audit_v1.
Error: none.

Scientific new games/inference/training samples/PPO updates: 0. Engineering instruments are counted separately.
H recommended; F21 default; candidate NOT_SELECTED_BY_DESIGN; CONFIRM NOT_PLANNED; promotion NOT_AUTHORIZED.
Learning effect NOT_EVALUATED. This is post-hoc descriptive analysis, not independent confirmation.

## Engineering
- G1: PASS, 12 commands, 6544.475s
- G5: PASS, 12 commands, 6268.932s

## Actual engineering instruments
[
  {
    "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f42-offline-retention-audit\\\u6ce2\u591a\u9ece\u5404\\runs\\engineering_validation\\stage_f42_offline_retention_audit\\instrument_g1_e02e1e23\\instrument_result.json",
    "sha256": "2B7E9F2CA51B7EC6DE1816E54E789B51B745C422EB8A20B8CDC83875B0603E5B",
    "instrument_updates": 12,
    "recovery_validation_updates": 4,
    "legacy_reference_updates": 1,
    "evaluation_games": 224,
    "recorded_replay_games": 224,
    "source_hash": "E374852D8562543D55BC803B4C735BA90D4C265EFF784217188DAF5A4CA04926"
  },
  {
    "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f42-offline-retention-audit\\\u6ce2\u591a\u9ece\u5404\\runs\\engineering_validation\\stage_f42_offline_retention_audit\\instrument_g5_7b816340\\instrument_result.json",
    "sha256": "0631C9F20F1C29A9AC365A9AE45039028ADBCF678AC094B869BA8705ED8007E7",
    "instrument_updates": 12,
    "recovery_validation_updates": 4,
    "legacy_reference_updates": 1,
    "evaluation_games": 224,
    "recorded_replay_games": 224,
    "source_hash": "E374852D8562543D55BC803B4C735BA90D4C265EFF784217188DAF5A4CA04926"
  },
  {
    "path": "C:\\Users\\Lenovo\\.codex\\worktrees\\f42-offline-retention-audit\\\u6ce2\u591a\u9ece\u5404\\runs\\engineering_validation\\stage_f42_offline_retention_audit\\instrument_targeted_8c323b3d\\instrument_result.json",
    "sha256": "10461C1D6EB62AB9A6CB0212E445A866AAD6F0CC6BA7BDAD6C797AE5F91F4573",
    "instrument_updates": 12,
    "recovery_validation_updates": 4,
    "legacy_reference_updates": 1,
    "evaluation_games": 224,
    "recorded_replay_games": 224,
    "source_hash": "3E46C4EB4B8BDF3924D9E1296BE30AB365A44BFBD69879C693664531AE58F8D6"
  }
]

## Seed/seat stability
Rank gain = H rank minus C rank; first gain = C minus H. Four seats are averaged before resampling 16 evaluation seed clusters. All comparisons share the same draws and H baseline.

|Table|Endpoint|Rank gain / 95% descriptive interval|First gain / interval|Rank LOO range / flips|
|---|---|---|---|---|
|X01|OLD_s0C|-0.109375 / [-0.312500, +0.093750]|-0.140625 / [-0.250000, -0.015625]|[-0.150000, -0.066667] / 0|
|X01|OLD_s1C|-0.109375 / [-0.328125, +0.109375]|-0.093750 / [-0.234375, +0.046875]|[-0.166667, -0.066667] / 0|
|X01|OLD_s2C|+0.015625 / [-0.125000, +0.156250]|-0.046875 / [-0.156250, +0.046875]|[-0.033333, +0.050000] / 1|
|X02|OLD_s0C|+0.125000 / [-0.015625, +0.312500]|+0.062500 / [-0.031250, +0.171875]|[+0.050000, +0.150000] / 0|
|X02|OLD_s1C|+0.109375 / [-0.078125, +0.343750]|+0.046875 / [-0.093750, +0.187500]|[+0.016667, +0.150000] / 0|
|X02|OLD_s2C|+0.015625 / [-0.171875, +0.234375]|-0.031250 / [-0.156250, +0.093750]|[-0.066667, +0.050000] / 2|
|M13_EXPERT_TRIPLE|OLD_s0C|+0.062500 / [-0.093750, +0.234375]|+0.062500 / [-0.078125, +0.218750]|[+0.016667, +0.100000] / 0|
|M13_EXPERT_TRIPLE|OLD_s1C|+0.046875 / [-0.078125, +0.171875]|+0.062500 / [-0.062500, +0.171875]|[+0.016667, +0.083333] / 0|
|M13_EXPERT_TRIPLE|OLD_s2C|+0.046875 / [-0.093750, +0.171875]|+0.031250 / [-0.093750, +0.140625]|[+0.016667, +0.083333] / 0|
|D01|OLD_s0C|+0.156250 / [+0.062500, +0.250000]|+0.140625 / [+0.046875, +0.218750]|[+0.133333, +0.183333] / 0|
|D01|OLD_s1C|+0.187500 / [+0.109375, +0.265625]|+0.171875 / [+0.093750, +0.250000]|[+0.166667, +0.200000] / 0|
|D01|OLD_s2C|+0.093750 / [-0.016016, +0.203125]|+0.078125 / [-0.031250, +0.187500]|[+0.066667, +0.116667] / 0|

## Interpretation of X01 sensitivity
- OLD_s0C/rank_gain: point=-0.109375, LOO range=[-0.150000,-0.066667], sign flips=0, negative seats=3/4.
- OLD_s0C/first_gain: point=-0.140625, LOO range=[-0.166667,-0.116667], sign flips=0, negative seats=4/4.
- OLD_s1C/rank_gain: point=-0.109375, LOO range=[-0.166667,-0.066667], sign flips=0, negative seats=3/4.
- OLD_s1C/first_gain: point=-0.093750, LOO range=[-0.116667,-0.066667], sign flips=0, negative seats=3/4.
- OLD_s2C/rank_gain: point=+0.015625, LOO range=[-0.033333,+0.050000], sign flips=1, negative seats=1/4.
- OLD_s2C/first_gain: point=-0.046875, LOO range=[-0.066667,-0.016667], sign flips=0, negative seats=2/4.
A stable leave-one-seed-out sign only describes this fixed dataset; it is not independent confirmation or an equivalence test.
Last-place rate includes the final tied competition-rank group; raw rank-four rate is separate. Original rank and first-place fields remain unchanged.

## X01 seed and seat detail
All seeds and seats are shown; no favorable subset is selected.
- OLD_s0C per-seat rank gains: [0.0, -0.0625, -0.125, -0.25]; first gains: [-0.1875, -0.1875, -0.0625, -0.125].
- OLD_s0C per-seed four-seat rank gains: [0.5, 0.5, -0.25, 0.0, -0.25, -0.5, 0.5, -0.5, 0.25, 0.5, 0.0, -0.75, -0.25, -0.75, -0.25, -0.5].
- OLD_s0C per-seed four-seat first gains: [0.25, 0.25, -0.25, 0.0, -0.25, -0.25, 0.0, -0.25, 0.25, 0.0, 0.0, -0.5, -0.25, -0.5, -0.25, -0.5].
- OLD_s0C all rank LOO estimates: [-0.15, -0.15, -0.1, -0.11666666666666667, -0.1, -0.08333333333333333, -0.15, -0.08333333333333333, -0.13333333333333333, -0.15, -0.11666666666666667, -0.06666666666666667, -0.1, -0.06666666666666667, -0.1, -0.08333333333333333]; all first LOO: [-0.16666666666666666, -0.16666666666666666, -0.13333333333333333, -0.15, -0.13333333333333333, -0.13333333333333333, -0.15, -0.13333333333333333, -0.16666666666666666, -0.15, -0.15, -0.11666666666666667, -0.13333333333333333, -0.11666666666666667, -0.13333333333333333, -0.11666666666666667].
- OLD_s1C per-seat rank gains: [-0.125, -0.3125, 0.125, -0.125]; first gains: [-0.1875, -0.25, 0.125, -0.0625].
- OLD_s1C per-seed four-seat rank gains: [0.5, 0.5, -0.5, -0.75, 0.0, -0.75, -0.75, -0.25, 0.25, 0.75, 0.25, -0.5, -0.25, 0.0, -0.25, 0.0].
- OLD_s1C per-seed four-seat first gains: [0.25, 0.25, -0.5, -0.5, 0.0, -0.5, -0.25, -0.25, 0.25, 0.25, 0.25, -0.5, -0.25, 0.0, 0.0, 0.0].
- OLD_s1C all rank LOO estimates: [-0.15, -0.15, -0.08333333333333333, -0.06666666666666667, -0.11666666666666667, -0.06666666666666667, -0.06666666666666667, -0.1, -0.13333333333333333, -0.16666666666666666, -0.13333333333333333, -0.08333333333333333, -0.1, -0.11666666666666667, -0.1, -0.11666666666666667]; all first LOO: [-0.11666666666666667, -0.11666666666666667, -0.06666666666666667, -0.06666666666666667, -0.1, -0.06666666666666667, -0.08333333333333333, -0.08333333333333333, -0.11666666666666667, -0.11666666666666667, -0.11666666666666667, -0.06666666666666667, -0.08333333333333333, -0.1, -0.1, -0.1].
- OLD_s2C per-seat rank gains: [0.1875, 0.0, 0.25, -0.375]; first gains: [0.0, -0.125, 0.1875, -0.25].
- OLD_s2C per-seed four-seat rank gains: [0.25, 0.25, 0.0, 0.0, -0.25, -0.25, 0.0, 0.0, 0.25, 0.75, 0.0, -0.5, 0.0, -0.5, 0.25, 0.0].
- OLD_s2C per-seed four-seat first gains: [0.0, 0.0, 0.0, 0.0, -0.25, -0.25, -0.25, 0.0, 0.25, 0.25, 0.0, -0.5, 0.0, -0.25, 0.25, 0.0].
- OLD_s2C all rank LOO estimates: [0.0, 0.0, 0.016666666666666666, 0.016666666666666666, 0.03333333333333333, 0.03333333333333333, 0.016666666666666666, 0.016666666666666666, 0.0, -0.03333333333333333, 0.016666666666666666, 0.05, 0.016666666666666666, 0.05, 0.0, 0.016666666666666666]; all first LOO: [-0.05, -0.05, -0.05, -0.05, -0.03333333333333333, -0.03333333333333333, -0.03333333333333333, -0.05, -0.06666666666666667, -0.06666666666666667, -0.05, -0.016666666666666666, -0.05, -0.03333333333333333, -0.06666666666666667, -0.05].

## Fixed H-margin bands for X01 and D01
Bands describe H probability rankings, not action value or errors.
- X01/OLD_s0C: 512 states in 64 games; margin bins {'0..0.02': {'disagreements': 6, 'states': 18}, '0.02..0.10': {'disagreements': 34, 'states': 86}, '0.10..1': {'disagreements': 33, 'states': 408}}.
- X01/OLD_s1C: 512 states in 64 games; margin bins {'0..0.02': {'disagreements': 9, 'states': 18}, '0.02..0.10': {'disagreements': 37, 'states': 86}, '0.10..1': {'disagreements': 24, 'states': 408}}.
- X01/OLD_s2C: 512 states in 64 games; margin bins {'0..0.02': {'disagreements': 9, 'states': 18}, '0.02..0.10': {'disagreements': 36, 'states': 86}, '0.10..1': {'disagreements': 25, 'states': 408}}.
- D01/OLD_s0C: 512 states in 64 games; margin bins {'0..0.02': {'disagreements': 15, 'states': 34}, '0.02..0.10': {'disagreements': 33, 'states': 104}, '0.10..1': {'disagreements': 64, 'states': 374}}.
- D01/OLD_s1C: 512 states in 64 games; margin bins {'0..0.02': {'disagreements': 18, 'states': 34}, '0.02..0.10': {'disagreements': 40, 'states': 104}, '0.10..1': {'disagreements': 51, 'states': 374}}.
- D01/OLD_s2C: 512 states in 64 games; margin bins {'0..0.02': {'disagreements': 16, 'states': 34}, '0.02..0.10': {'disagreements': 52, 'states': 104}, '0.10..1': {'disagreements': 48, 'states': 374}}.

## Same H-origin role states
6127 / 141141 legal greedy differences reproduced. Legal-only metrics are recomputed from preserved vectors; the invalid historical field is ignored.

|Table|Endpoint|Greedy difference|C probability on H preferred action|H action probability drop|TV|KL|
|---|---|---|---|---|---|---|
|D01|OLD_s0C|0.218750|0.531428|0.034667|0.137475|0.085443|
|D01|OLD_s1C|0.212891|0.510133|0.055963|0.140896|0.079931|
|D01|OLD_s2C|0.226562|0.532449|0.033646|0.130920|0.069761|
|M13_EXPERT_TRIPLE|OLD_s0C|0.154297|0.652650|0.020098|0.128330|0.083629|
|M13_EXPERT_TRIPLE|OLD_s1C|0.136719|0.644333|0.028415|0.120845|0.062513|
|M13_EXPERT_TRIPLE|OLD_s2C|0.138672|0.659771|0.012977|0.132125|0.075333|
|X01|OLD_s0C|0.142578|0.661037|-0.005783|0.109482|0.061806|
|X01|OLD_s1C|0.136719|0.635815|0.019439|0.133108|0.071953|
|X01|OLD_s2C|0.136719|0.653274|0.001980|0.131338|0.071562|
|X02|OLD_s0C|0.148438|0.679414|0.021731|0.107372|0.067321|
|X02|OLD_s1C|0.144531|0.668147|0.032999|0.100553|0.049764|
|X02|OLD_s2C|0.166016|0.677239|0.023906|0.115466|0.062004|

Complete per-seat, per-seed, rank-distribution, margin-bin and origin-specific results are in analysis_result.json.
FIRST4/LAST4 sampling does not cover the entire middle game. Close probability rankings are not action-value estimates. Natural trajectories diverge; associations cannot establish causal action mistakes.
A lower KL alone does not establish improvement. No new C/K endpoints exist; beta 0.20 remains untested for learning outcomes.

## Evidence bindings
- analysis_result.json: AC9D2C1F42A5F393FE856430361142ED888B54B2A49A0EF38FDA2A7A65B79B99
- independent_numeric_audit.json: 9B1223BF863AB6CF8F271576E54550813AFB25A500F55D089400F44B69876490
- history_audit.json: BC2C78C63F79CAF29482DA691D42E7202FCDE6B7218624B911CC4F51835C0E20
- source_manifest.json: FD817CD08B96B87A06D3E09310E77545C58FCCD3DBEFA6EE209630D1FB49CEEE
- input_manifest.json: 086421D1D70CBD91C507BDF20682031CD853EA96629517E987F31FE34FAD8393
- budget.json: 4F17B5C612A265CFFCD9FE3CF11064434ABA7BB3E8F55F96085146D803D22E0C

## Safety and version
Final safety requires external native exit checks of the last writer and observer; this report is not self-issued sleep authorization.
Branch: codex/stage-f42-offline-retention-audit.
Source commit: 4702094b028b770b215e061ff93a83e4e6de3054.
No main merge/tag/deployment. Raw/model assets are local ignored files, not GitHub model backups.
Prompt: prompts/85_STAGE_F42_OFFLINE_RETENTION_AUDIT_PROMPT.md.
