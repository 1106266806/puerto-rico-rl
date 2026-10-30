# F21_FINITE_SEARCH_01

Authorized 2026-10-30. No weight training, promotion, default replacement or next window.
Executor: actual gpt-6.1-sol/xhigh, one main agent. Missing service_tier means default only.
Window: Asia/Shanghai 2026-11-02: network/new model repair 07:30, compute 07:45,
content 08:00, writers 08:10, independent witness 08:20, all native processes 08:30.
Heartbeat every 30 minutes, quiet unless a meaningful change, failure or completion.

Fixed inputs are Report161 s0M/s1M/s2M final endpoints, original config and receipts.
All three are retained. Frozen rules, reward, schemas and weights are unchanged.
Only CHOOSE_ROLE and CHOOSE_BUILDING_OR_PASS invoke root Monte Carlo search.
Other decisions and simulated future focal decisions use the original fixed policy.
Role candidates: every legal action. Building candidates: top four masked logits,
legal pass, one independently seeded remaining action, deduplicated; original action included.
10-second profile: stop dispatch by 9.5s, at most eight complete comparison batches.
30-second offline profile: stop dispatch by 29.5s, at most 32 complete batches.
Two complete batches minimum, otherwise explicitly return the original action.
Each batch shares sampled hidden future and independently sampled fixed opponent policies
across candidates. Opponent pool: Strategic/SLD_v3/QB_v3/HHE_v3, independent by seat.
Rollouts terminate under the original engine; objective is minimum mean competition rank.
Tie order: original action, descending original logit, stable action id.
No value-head leaf shortcut or intermediate resource reward. Exceptions are errors, not fallbacks.

Search accepts an allowlisted public context and public-memory tracker only. It never
receives real seed, RNG state, hidden deck order, opponents' secret fields or policy labels.
Public scoring history reconstructs VP; discard/reshuffle history reconstructs hidden
plantation multisets. Missing/inconsistent history refuses search. New public-memory
capability is part of the enhanced system, not attributed solely to thinking depth.

DEV: three models x S/E/M2 x six new seeds x four seats = 216 no-search games.
Extract two distinct-game first eligible roots in each model/table/kind/round-bin cell:
rounds 1-5, 6-10, >=11; 108 contexts. Deterministic seed/seat/action order; shortages
are reported, never silently replaced or counted as complete.
Performance gate: 24 balanced DEV contexts, ten-second effective coverage >=95%,
all integrity and latency gates. Failure prevents HOLDOUT, but offline diagnostics continue.
Analyze all 108 roots with original/10s/30s actions; eight independent terminal
continuations for each distinct action, separate search/evaluation random domains.
HOLDOUT, only after gates: three models x S/E/M2 x six unseen seeds x four seats
x original/10s = 432 games, 216 enhanced. M2 six permutations each once per split.
All real trajectories replay exactly. Search recomputation reuses saved complete batch
count and random streams, not the original wall time.
Paired 10,000 bootstrap over model and seed blocks, seats blocked, tables equal weight.
Positive rank effect = baseline rank minus enhanced rank. Expansion signal: >=0.10,
at least two model effects positive, no table point loss >0.10 rank or >5pp first rate.
Initial statistical support additionally requires main 95% lower bound >0.
Six seeds are exploratory; no result authorizes training or promotion.

At most two total compute workers shared with other chats, one Torch thread each.
2GiB per worker, 6GiB total, 4GiB available system reserve; use one worker if needed.
Two independent local artifact copies, each with 10GiB reserve. Models/raw are not Git backups.
Initialization <=300s, unit <=900s, absolute/monotonic cutoff and native Job reclamation.
Code gates require local Git identity and byte-exact frozen source. Ordinary bounded push
is independent; two attempts maximum. Preserve old 33 prompts, main, tags and history.
Repairs inherit stable root-cause counts; no hot edits to frozen computation. Unknown
science, numeric, identity, hidden-information or safety errors preserve and escalate.
Final writer cannot attest its own exit; independent native identity/lock witness required.
