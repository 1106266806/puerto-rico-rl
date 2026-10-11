# F31 readonly postprocessing repair

Actual user request (2026-10-11):
> 修复一下为什么出问题，以及之前的数据可能可以继续用吗，毕竟还是少了很多小时的

Authorized scope: diagnose and repair the failed readonly mechanism analysis;
reuse verified existing F31 endpoints, fixed intermediate milestones, all 14784
four-seat evaluation shards, and the eight historical F29 parent shards.
No new PPO updates, games, seeds, training window, checkpoint selection or promotion.
Keep frozen execution sources, original NEEDS_HANDOFF, manifests, leases, failure,
closure, Report81 and delivery records immutable. New postprocessing has separate
source commit, output directory, process ownership, validation and report.
Original absolute deadlines remain: scientific work by 2026-10-12 12:00 BJT,
mechanism/statistics by 11:30; no extension. Each run bounded to at most 1800 s.

Plan:
1. Verify failure, G5 evidence, original data and source identity.
2. Add a separate strict checkpoint-loading adapter and readonly entrypoint;
   preserve original estimands, bootstrap draws, tables and thresholds.
3. Reproduce the None-optimizer bug; regression-test exact weights/RNG preservation,
   mismatch rejection, and unchanged copied scientific function bodies.
4. Commit verified code locally; verify Git blobs before actual postprocessing.
5. Run bounded existing-data mechanism and summary, then independent raw-shard
   multiplicity/einsum audit (799 intervals, 1232 absolute, 183 method points).
6. Compare original byte hashes and mtimes before/after, verify process exits,
   archive a new Report82 and commit/push only current task files.

Failure: mechanism passed optimizer=None to load_checkpoint, which unconditionally
calls optimizer.load_state_dict. G1/G5 covered training and evaluation but lacked
an end-to-end intermediate-checkpoint mechanism load regression.
