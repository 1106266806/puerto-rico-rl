# F24 frozen pool curriculum

F24 compares standard PPO continuation from the fixed F21 r0A endpoint under
two opponent curricula. A uses the frozen F4 five-bucket curriculum. B reserves
20% learner samples for the frozen r0A/r1A/r2A pool; both arms set extra role
entropy to zero. Three paired training repetitions start from the same parent
model and Adam state. No model is promoted automatically.

The experiment clock is the existing manifest under
`runs/ppo_baseline/stage_f24_frozen_pool_curriculum/manifest.json`, beginning
2026-09-28 02:10:45.349 Beijing time. Evaluation dispatch ends at 09:00 and
all computation must stop by 10:00. The script never resets that clock.

After engineering validation, run `python scripts/train_stage_f24.py --mode
preflight --workers 4`. Only when G1 and remote backup pass, run `python
scripts/train_stage_f24.py --mode all --workers 4`. `--mode status` is read-only.
`--mode pause` stops dispatch, drains in-flight units and reports safe closure
only after the controller lock is released. Resuming uses the same `all` command
and the original clock.

Six pilots each take 16,384 samples. Complete pilot and 336-shard timing
calibration choose one fixed target, 131,072 or 262,144 samples per run, using
the frozen 1.25 safety margin. If neither fits, status is
`BUDGET_INSUFFICIENT`. Formal runs advance together at 65,536-sample barriers.
The terminal exploratory evaluation uses the parent and six endpoints across
28 tables, 24 new seeds and four focal seats: 4,704 atomic shards. Effects are
hidden until all shards are complete. Labels are exploratory because there are
only 24 evaluation seeds. Checkpoint `latest.json` is the sole training commit
point; derived receipts, milestones and progress are rebuilt after a crash.

The absolute watchdog supervises only the registered controller and its own
descendants. It does not alter operating-system sleep settings or power down
the computer. Result reports must distinguish wall time from summed worker
activity and mark unknown measurements as null.
