# F21 v2 engineering repair and training handoff

The executed repair specification is archived in Prompt 47. This task repairs
the runtime and validates it; it does not start a new pilot or formal experiment.
F21 v1 remains an invalid historical experiment at commit `8a3c8f0`, with its
original run directory untouched.

## Implementation checkpoints

1. Capture the historical file hashes and engineering start time. Work on
   `codex/stage-f21-v2-runtime-repair`.
2. Share the worker lifecycle between training and evaluation. Dispatch only
   after READY, verify worker and lease identities, reconcile disk commits after
   reaping interrupted workers, and persist recovery allowances.
3. Rebuild checkpoint receipts, milestones and progress from the authoritative
   generation pointer. Preserve unknown timing as unknown.
4. Separate engineering preflight from the experiment clock. Instrument tests
   use isolated identities and independent seed evidence.
5. Exercise the actual controllers, failure boundaries, subsequent A/B updates
   after process recovery, and whole-game evaluation. Run full quality checks.
6. Archive Report 50 with actual results and timing; commit and push only this
   task's files. Do not merge main or create a tag.

## Entry points

`python scripts/train_stage_f21.py --mode preflight --workers 4` performs
engineering verification and writes `PREPARATION_READY.json` under
`runs/engineering_validation/stage_f21_v2/`. It does not create the experimental
manifest or allocate the formal seed namespaces.

After the user starts the next experiment, Sol may use
`python scripts/train_stage_f21.py --mode all --workers 4`. That entry verifies
the prepared source and input identities before creating the new 18-hour
manifest under `runs/ppo_baseline/stage_f21_role_exploration_v2/`.
An existing manifest retains its original clock. An INVALID execution cannot
be resumed. A changed source identity requires engineering revalidation.

The target remains six runs with 1,048,576 learner samples each, 2,048 samples
per update and 65,536 samples per scheduling segment. DEV remains endpoint-only
(4,368 games); HOLDOUT remains 34,944 games. Pilot is independently initialized
from D0 and never supplies formal training weights. D0 remains champion.

The final engineering report, not this implementation checklist, is the source
of truth for whether preparation passed and whether the future entry is ready.
