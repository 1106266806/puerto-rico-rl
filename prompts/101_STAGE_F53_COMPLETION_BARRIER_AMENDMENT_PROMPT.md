# F53 completion barrier amendment
This is a frozen-source-development correction within the user's authorized event-barrier repair,
not a new experiment or extension. Prompt100 remains byte-identical and its original SHA is retained.
The initial test dispatch gate could hide a production pre-READY dispatch defect by making jobs
unavailable. Replace that test-only design with:
- Keep next_job completely unchanged and continuously available.
- Permit the first READY worker to dispatch and commit while all later READY gates are held.
- Release subsequent READY events only after that first commit; end the test only once all workers
  have been observed READY and every original exactly-once/cleanup assertion has passed.
- The real evaluation fixture extends only its completion predicate, never next_job.
- Add causal regressions: exactly one READY before first DISPATCH/COMMITTED, exact READY permutation,
  all original eight unique commits and four retired workers, and callback job availability identity.
No original assertion, production scheduler branch, timeout or raw SHA is weakened.
The earlier development full-body runs and all failures/stops remain separately preserved.
All latest-candidate preflight evidence must be identified explicitly; no cross-candidate PASS.
Protocol, T0, Oct23 08:30 hard deadline, Sol6.1/xhigh/Standard, quota >50 authorization,
sealed CAL640/DEV6400, no science and single V1/V2 rules remain exactly as Prompt100.
