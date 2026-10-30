# External mixed-table evaluation

User request: put the three external opponents at one table for 100 games;
use F21M as the fourth player. Preserve the imported decision logic, use the
authoritative four-player, three-coin engine and respect hidden information.
User expects to turn off the computer around noon on 2026-10-30 (Asia/Shanghai).

## Execution plan

1. Verify assets and F21M s0M update 64 (fixed repeat, no result-based selection).
2. Implement and test observation/action bridges. Standalone native-engine smoke
   results are not mixed-table results. Do not silently replace imported policies.
3. Run engineering games on separate seeds, check legality, information boundary,
   replay and actual throughput. Search-budget and adapter differences must be
   documented before any scored games.
4. Freeze tested code/protocol in a local development-branch commit before the
   scored evaluation. Follow docs/training-standard.md section 6 and
   docs/experiment-operations.md for input verification and recoverable output.
5. Run 100 games with balanced seat rotation, save each complete game and report
   first-place credit, rank, scores, decision time and limitations. Final seed and
   budget protocol must be frozen before results are inspected.
6. Stop computation by 2026-10-30T11:50:00+08:00, preserve completed work, and
   report any incomplete qualification/evaluation honestly. No training, promotion,
   main merge, tag, or automatic restart of historical jobs is authorized.

Current prerequisite: all three external opponents previously ran independently;
none has yet passed the shared-engine mixed-table bridge qualification.
