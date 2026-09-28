# F24 frozen pool curriculum

The recorded v2 run is terminal `INVALID`: paired workers raced while writing
the same initialization temporary file. It must not be restarted or have its
terminal record removed. The repaired F24 writer uses a private temporary file
per writer and atomically links it into place without replacing a winner.
Concurrent equivalent content succeeds after verification; conflicting or
damaged content still fails. This repair does not change training or RNG logic.
Repair validation uses independent INSTRUMENT directories; a future experiment
needs a separately authorized identity and freshly validated preparation.
That identity is v3, with a separate manifest and deadline at 12:30 Beijing
time on September 29, 2026. The v2 seed manifest and failure evidence are
checked by their original byte hashes; every v2 namespace is reserved. Pilot
initialization did happen in v2, but no update was committed and its episode
cursor was not persisted, so actual seed use has no reliable upper bound.

F24 compares standard PPO continuation from the fixed F21 r0A endpoint under
two opponent curricula. A uses the frozen F4 five-bucket curriculum. B reserves
20% learner samples for the frozen r0A/r1A/r2A pool; both arms set extra role
entropy to zero. Three paired training repetitions start from the same parent
model and Adam state. No model is promoted automatically.

The v3 clock is fixed by the manifest under
`runs/ppo_baseline/stage_f24_frozen_pool_curriculum_v3/manifest.json`.
Evaluation ends by 11:30 Beijing time on September 29, 2026; dispatch ends
by 11:15, validation ends by 12:25 and owned computation stops by 12:30. Resuming the
controller retains the manifest's original `started_at`. The v1 directory and
its terminal `NEEDS_HANDOFF` state and the v2 `INVALID` remain historical evidence.

After engineering validation, run `python scripts/train_stage_f24.py --mode
preflight --workers 4`. After G1, a verified local Git commit of frozen sources
is required. A failed GitHub push is recorded as `PUSH_PENDING` and does not
prevent `python scripts/train_stage_f24.py --mode all --workers 4`.
`--mode status` is read-only.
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
