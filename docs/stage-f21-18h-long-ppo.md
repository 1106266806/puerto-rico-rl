# F21 18-hour PPO execution record

The exact executed specification is archived as
`prompts/46_STAGE_F21_18H_LONG_PPO_EXECUTION_PROMPT.md`. The frozen protocol is
`stage_f21_role_exploration_v1`; its run directory is
`runs/ppo_baseline/stage_f21_role_exploration/`.

F21 uses the unchanged D0 checkpoint and PPO configuration. Arm A continues
standard PPO; arm B uses F20's early role entropy with the same model, Adam,
reward, curriculum, and opponents. The three paired replicates would each
train for 1,048,576 additional learner samples. Four workers, each with one
Torch thread, run 512-step × four-environment updates. Only the endpoint would
be evaluated on DEV and HOLDOUT; N/4 and N/2 are immutable checkpoints.

The implementation keeps F21 orchestration and transaction state in the three
new F21 scripts. `latest.json` is the sole update commit marker. A generation
not referenced by that pointer is quarantined on retry; a damaged committed
generation is invalid. A four-seat evaluation shard is committed only after
all seats terminate and its identity and outcomes validate.

The first F21 v1 run stopped at G2. Six pilot clones completed their 48 updates
and 98,304 learner samples. Evaluation committed two of 156 pilot shards before
the controller raised `F21 duplicate eval worker READY`. The parent dispatched
to a worker before consuming its initial READY and then rejected that READY as
duplicate. Since the executable source had been frozen before pilot, this run
is `INVALID`; no formal training, DEV, or HOLDOUT task was dispatched. Do not
resume this manifest or treat pilot outcomes as learning evidence. The exact
traceback, immutable hashes, shard inventory, and handoff are in the ignored
F21 run directory. A corrected scheduler requires a new protocol/source
identity and a new manifest after independent review.

The final report is `reports/49_STAGE_F21_18H_LONG_PPO_EXECUTION_REPORT.md`.
