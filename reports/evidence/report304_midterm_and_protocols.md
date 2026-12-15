# Supplementary protocols and midterm results

[Final project report](../report304_PUERTO_RICO_FINAL_PROJECT.md) · [Experiment index](report304_experiment_index.md)

This supplement preserves the scientific content of historical planning and execution records that also contained local scheduling details. The original administrative notes remain local. The three linked result files are byte-for-byte copies of the original summaries, checked against their archived SHA-256 digests. These studies used different experimental units. They cannot be added to the final matched sample.

## Early representation study

- **P08** was an identical copy of the [PPO baseline results in R09](../09_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md).
- **P23** continued the registered V2 versus V3 observation experiment after verifying the running environment. The original controls and comparison survived the interruption. See the [continuation report](../26_STAGE_F7_CONTROLLED_V2_VS_V3_PPO_ABLATION_COMPLETION_REPORT.md).
- **P24** isolated encoder throughput and semantic equivalence before additional policy training. This engineering step did not authorize optimizer updates. See the [encoder evaluation](../27_STAGE_F7_1_R2_R3_R4_ENCODER_PERFORMANCE_OPTIMIZATION_REPORT.md) and [eventual policy comparison](../28_STAGE_F7_CONTROLLED_V2_V3_PPO_ABLATION_FINAL_REPORT.md).

## Midterm research questions

| Local records | Technical scope | Research evidence |
|---|---|---|
| P190 and P191 | Describe the four-player environment, initial learning results, observed limitations and follow-up questions | [Class overview](../report261_BILINGUAL_CLASS_MIDTERM_REPORT.md) and [research progress](../report262_BILINGUAL_RESEARCH_PROGRESS.md) |
| P192 and R263 | Compare public memory, bounded search and expert selection under separate controls | The three protocols and matched summaries below |
| P193 and R264 | Execute and independently check the three midterm studies | The three original JSON summaries below |
| P194 and R265 | Move from choosing whether to accept one expert suggestion to predicting the value of any legal role | [Role value protocol](https://github.com/1106266806/puerto-rico-rl/blob/65a08a7e02afe47b9aff3ebb52f12b99126d33d4/docs/midterm-role-q-72.md) |
| P195 and R266 | Use 72 new role positions to evaluate the predicted ordering against the original PPO policy and a fixed search budget | [Held-out evaluation](https://github.com/1106266806/puerto-rico-rl/blob/65a08a7e02afe47b9aff3ebb52f12b99126d33d4/reports/report267_MIDTERM_ROLE_Q_72_HOLDOUT_RESULT.md) |

### Recent public events

[Registered history pilot](https://github.com/1106266806/puerto-rico-rl/blob/914ff08cba20c3a547aaaea0cd7d3b31bd0ffcde/docs/p3-midterm-public-history.md) · [Paired history estimates](report304_history.json)

Two recent rounds of public events were compared with zero history while retaining the original parent policies as anchors. Across six trained endpoints the pilot completed 96 PPO updates and 864 development games. The history condition gained 0.0104 ranks against the zero-history condition (95% paired CI −0.1008 to +0.1319) and lost 0.1215 places to the original parent (CI for gain −0.2118 to −0.0347). This development result did not qualify for the reserved evaluation. It extends the earlier engineering record with a measured development comparison.

### Short search

[Paired short-search design](https://github.com/1106266806/puerto-rico-rl/blob/3d244a6db94a15187e95c4b68a4336d4ce4b535f/docs/f21-short-search-paired-dev.md) · [Matched search estimates](report304_search.json)

Three parent policies, three lineups, two opening seeds and four focal seats yielded 72 matched pairs. The nominal three-second search made 1,553 effective decisions and seven fallbacks across 1,560 calls. Its average rank was 2.0556 against 1.5000 without search. Ties counted as first in this pilot. The number of first-place finishes fell from 49 to 31. The score margin against the highest-scoring opponent declined by 5.5972 VP. We treated these results as descriptive because the openings came from only two seeds. The separate [terminal-rollout feasibility study](../168_F21_FINITE_SEARCH_VALIDATION_REPORT.md) used another implementation and did not dispatch its planned full-game test.

### Expert advice with repeated labels

[Matched expert-guidance protocol](https://github.com/1106266806/puerto-rico-rl/blob/de0d1741f07d2689ceddd02d0dd67cd0685f9349/docs/midterm-e6-continuation.md) · [Four-arm estimates](report304_advice.json)

The revised selector used eight rollout repetitions at each of 384 positions. The confirmation comprised 576 matched scenarios with four policies, totaling 2,304 games. The primary outcome was focal VP minus the mean VP of the other three seats.

| Eight-repetition selector compared with | Relative VP gain | Adjusted 98⅓% interval | Rank gain |
|---|---:|---:|---:|
| Keep the parent move | +0.5498 | [+0.0966, +1.0340] | +0.0729 |
| Accept one expert move | +0.0804 | [−0.6200, +0.8204] | +0.0174 |
| Two-repetition selector | +0.0503 | [−0.3129, +0.3868] | +0.0035 |

Only the first comparison cleared its lower-bound criterion. The complete acceptance rule required all three. The eight-repetition selector was retained for analysis only.

### Role value screening

The 72-position study split 48 training positions and 24 unseen positions. It used 402 position–role combinations and 1,608 simulated terminal continuations. On the unseen positions, the learned model achieved 36.8% ranking agreement, the frozen PPO policy 53.8% and a fixed four-batch search 48.2%. The paired estimate for the model relative to PPO was −16.9 percentage points (adjusted 98.75% CI −32.5 to −2.2). The full-game follow-up was not triggered. Later experiments in the course report used new labels and substantially larger datasets.

## Original result digests

| File | SHA-256 |
|---|---|
| report304_history.json | `37e8426e1834e8c2863ef0dd8acffc7f76b84e1cb7a334744cc771cf696d1078` |
| report304_search.json | `8f0fd1b08e3c2cd9bea357679bba81239baf9b6ebfbdea5f9ff2b3fe3c3084fd` |
| report304_advice.json | `2a8a038e3b2776000293b8e6d5df0d757273f9d6aa78b38dfd39651668227ac2` |
