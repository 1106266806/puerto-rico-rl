# F55S update lease clock recovery

Authority: prompts/105_STAGE_F55S_LEASE_CLOCK_RECOVERY_PROMPT.md.
Independent protocolv3/window0003. F55R is immutable FAILED_FORMAL_TRAINING/NOT_ASSESSED.

Root-cause evidence: Windows Kernel-General event1 records a system wall-clock step from 2026-10-24T12:39:09.499670800Z to 12:39:08.331390900Z (-1.1682799s), immediately before the s2U validation failure at12:39:08.7434552Z. Old validation incorrectly requires raw wall now>=wall dispatched_at. Original failed lease was not persisted; do not claim its unavailable exact timestamp. Reproduce the same rejection in an isolated actual child using original source; verify real repaired U/R rollout/optimizer/store updates and restore under rollback.

Previous full body/instrument/pilot exercised genuine updates but did not inject a time-service rollback. The compound exception also omitted which clock inequality failed and the failed lease. New tests must cover this gap, unit monotonic expiry despite frozen/rolled-back wall time, forward absolute cutoff, owner/window/source mismatch, no late commit, and native cutoff.

New admission and scientific quantities unchanged. New prepare/seed/history/binding/qualification/freeze/Q1/bank/pilot/CAL are independent, never copied PASS from F55R. Old measured qualification and full conservative budget suggest approximately25h plus repair overhead from initial execution, leaving planning margin before26Oct08:30; only fresh complete pilot/CAL/Q1 and the one new budget can admit formal work. Earlier new frozen leases always win.


The first complete real child regression set passed11/33 phases on candidate02, including the unmodified original SHA02275D01BA6D99A5B1473EB7A1DB1E5FCB944C3E200002DA49EA346A866FF01F rejection and actual U/R worker updates/recovery. This is development evidence, not a full-candidate qualification or scientific result. Candidate01 failed first because an engineering temporary path was outside the permitted runs subtree; its source/logs remain intact. Candidate03 additionally covers clock initialization UNKNOWN without masking the original worker exception, authenticated original source SHA and full restored environment values.

The transaction store accepts an optional commit_guard; legacy callers preserve the original path. F55S flushes a proposed pointer, checks the exact immutable lease immediately before atomic pointer replacement, and leaves a rejected proposal uncommitted. The current stage_f40 source is explicitly selected in the authenticated routing manifest; old worktrees remain unchanged. Original Windows event73102 XML SHA DA9F2FA77BCA53EEA60CC98FCEB5CA7991D89196E28340998943DBB9DE124AC7 is retained with73105/73107 and original failure copies.


Candidate04's65 contracts/195 phases all passed, but full compatibility correctly rejected a legacy discovery scope mismatch: the newly introduced read-only F55R descriptor was included in the F51-era discovered execution contexts. Candidate05 explicitly excludes that later descriptor from each older discovery scope while the current F55S registry continues to authenticate all15 contexts. The registry, original fixtures, seeds and original SHA authorities are not rebuilt. Old coverage checks remain exact and still reject unrecognized contexts.
