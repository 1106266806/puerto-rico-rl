# External opponent deployment

User authorization (2026-10-30): download the identified Puerto Rico AIs, adapt
TAG's four-player initial money from two to three doubloons, and determine whether
they can run locally as future training opponents. Try deployment before choosing
alternatives.

Scope: TAG, PuertoRico_AI_Competition, Puerto Rico Evolver and its Tropic Euro
lineage. Preserve upstream archives, record source identities and licenses, use
isolated dependencies, and run bounded engineering smoke games. Do not start PPO
training, modify existing runs, change our authoritative engine, promote a model,
or merge main. Smoke results demonstrate operability, not opponent strength or
full rules equivalence. Any adapter must respect rules-visible information.

Execution: interactive engineering session, one game worker, no GPU training;
each smoke subprocess has a timeout and action cap. Downloads and runtime assets
live outside the disposable worktree in the primary repository's ignored
`runs/external_opponents/`. Track small deployment tools and reports in the
isolated `codex/external-opponent-deployment` branch. Keep original user files intact.
