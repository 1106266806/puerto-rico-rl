# Learning to Play Four-Player Puerto Rico Under Partial Observation

**Graduate LLM Course · Final Project Report**

| Team member | Project responsibilities |
|---|---|
| Yan Kaifeng | Simulator development, research on candidate methods and experiment design |
| Liu Zhiyuan | Centralized training environment and model training on his personal computer |
| Zhang Zhengping | Simulator development, research on candidate methods and experiment design |
| Ying Le | Simulator development, research on candidate methods and experiment design |

All four members jointly defined the research questions, technical design and experimental plan. The table follows the division of work in our proposal. The simulator, research and design responsibilities were shared.

[Project repository](https://github.com/1106266806/puerto-rico-rl) · [Research branch](https://github.com/1106266806/puerto-rico-rl/tree/codex/next-generation-ai) · [Experiment archive](evidence/report304_experiment_index.md) · [Final results and paired observations](evidence/report303_results.json)

## Abstract

In a four-player game of *Puerto Rico*, each move can help or hurt other players as well as the player who makes it. An agent that plays the entire game must weigh immediate gains, anticipate how opponents will respond, and plan production that may take several rounds to pay off. We built a simulator for the original four-player game to study how well learned policies transfer to new opponent lineups. Our work progressed from masked reinforcement learning, through limited search and entity representations, to a Transformer that scores every legal action. A policy that appeared strong against three fixed opponents won only one of 64 games in a broader opponent sample. We therefore trained a full policy on 445,070 non-forced choices from automated play and evaluated it under matched game conditions.

On 256 held-out scenarios, our selected four-layer policy improved mean rank from 2.875 to 2.344 against the previous full-policy baseline. In a separate 1,024-scenario experiment, replacing one randomly drawn teacher with our policy improved its mean rank by **0.170 places** (95% paired confidence interval **0.087 to 0.252**) and raised its fractional first-place share from **25.59% to 29.15%**. Most of the measured improvement over the earlier learned baseline was recovered by replacing decisions outside role selection. Additional PPO training delivered no clear benefit in the independent replication. These results support the value of representing production constraints and learning across the whole game. Our evaluation covers automated opponents only.

## 1  The problem and our simulator

### 1.1  Why this game

An AGX game-agent competition inspired us to build a fourth player for a strategy game our group enjoys. The original four-player Basic Game has seven roles. Four are selected in a round. The player selecting a role receives a privilege, while the other players usually take the same type of action in turn. An unchosen role accumulates money, changing its appeal in the next round. Victory points come from shipping, buildings and endgame bonuses under the [published rules](https://www.riograndegames.com/wp-content/uploads/2013/02/Puerto-Rico-Rules.pdf).

Consider a player with a staffed indigo plantation, an unstaffed small indigo plant and one additional worker to place. Assigning the worker to the plant makes indigo production possible. A subsequent sale can finance another building, while shipping the indigo instead can earn points directly. Choosing when to produce also changes what opponents can ship. Three properties make the learning problem difficult. Rewards arrive late, opponents respond to the policy, and the legal choices vary substantially by phase.

We asked three questions. Can a network trained from terminal rewards transfer beyond its training opponents? Can limited lookahead or a better representation identify high-value decisions? Finally, can a policy trained to score legal alternatives throughout a game outperform a randomly sampled member of its own demonstration population?

### 1.2  From a board to an auditable trajectory

We implemented a headless rules engine for the original four-player game, including all 49 building copies. A separate web client lets a human and bots use the same transitions as training. The engine advances until an actor must decide, lists legal semantic actions, validates the selected action, applies it and records public events. The RL adapter maps the action to stable identifiers. Worker allocation and storage are decomposed into bounded steps, then the completed plan is checked by the engine. In an optional building decision the legal set includes Pass. A compulsory shipment cannot be skipped.

| Component | What the player or researcher can do | Integrity check |
|---|---|---|
| Rules engine | Resolve roles, production, shipping and endgame scoring | Reject illegal actions and settle at the end of the triggering round |
| Observation adapter | Read the public board and the acting player's own information | Hide rival VP chips, the future plantation order and the random seed |
| Web simulator | Play against configured policies and inspect the event history | Use the same legal decisions and authoritative transitions as training |
| Replay system | Recreate a game from its initial conditions and semantic actions | Compare the final score, ranking and terminal state hash |

This separation let us test the policy's information boundary. The selected full policy was checked on 48,196 focal steps in the primary evaluation, including 30,401 non-forced choices with hidden-input perturbation checks. We also replayed paired branches to verify that their observations and actions agreed up to the intervention. The selected model is an exported research candidate. The playable interface and the default opponent remain separately versioned.

[Rules and implementation notes](../docs/rules-reference.md) · [Engine](../src/puerto_rico/core) · [RL adapter](../src/puerto_rico/rl) · [Inference verification](report303_FULL_POLICY_STRENGTH_SPRINT.md)

## 2  Related work and experimental design

### 2.1  Ideas we tested

Dreżewski and Klęczar [1] studied artificial opponents specifically for *Puerto Rico*. Their work motivated a game-specific question for us. When we change the way an agent assigns workers, buys buildings or selects roles, do its final standings change? OpenSpiel [2] illustrates the broader value of a common game interface for studying imperfect information. We built a dedicated engine so we could check individual decisions against the tabletop rules.

PPO [3] and generalized advantage estimation [4] offer a practical way to learn from delayed terminal rewards. Invalid action masking [5] is especially relevant when phases expose different sets of actions. Multi-agent research on policy populations [6] motivated our tests against both fixed and sampled opponents. AlphaZero [7] showed how learned evaluation and search can interact in board games. Here a single role may benefit three competitors, and the future deck is hidden. We therefore tested whether search could complete enough fair comparisons under a fixed budget before attempting deployment.

The Transformer [8] and relational reinforcement learning [9] suggested encoding entities and their interactions. The open-source SpireNet project [10] prompted a further change in how we read the network output. Its documented architecture connects a legal action to the entities that define it. We adapted that idea to our own board representation and action space. Sequential imitation can expose a learner to states outside the demonstrator's experience [11], so we evaluated each learned policy by letting it play entire games. We also evaluated outcome forecasts separately from action selection, following the distinction between prediction accuracy and calibration [12].

### 2.2  What counts as improvement

For a four-player terminal outcome we assign rank 1 plus the number of players strictly ahead after the official tie-break. The tie-break uses remaining goods plus doubloons. If players are still tied for first, each receives a share of 1 divided by the number of joint winners. Relative VP equals the focal player's score minus the mean score of the other three. **Lower rank is better. Positive rank gain favors the new policy.**

$$
\Delta_r = \frac{1}{n}\sum_{i=1}^n (r_{i,\mathrm{reference}}-r_{i,\mathrm{candidate}}).
$$

A matched scenario fixes the opening, focal seat and opponents' random initialization. Each policy then plays autonomously, so a different move can produce a different response. In experiments that rotated all four seats, we resampled entire seeds and retained the linked seats and lineups. In the final sampled-pool comparisons we resampled paired scenarios within focal seat. This preserves the experimental unit and avoids counting the two arms or repeated decisions as independent observations.

We separated training, model selection and evaluation. Where a pilot later supplied training data we used new games for subsequent tests. Earlier studies used different ruleset revisions, opponent pools and first-place conventions. We report each comparison within its own design and keep the later fractional first-place measure separate from the early recorded first-place frequency.

## 3  Stage I  Learning from terminal rewards

### 3.1  The original neural policy

We began with a shared multilayer perceptron (MLP), two hidden layers of 128 units, a policy head and a value head. The policy assigned a logit to each action identifier. An illegal action received zero probability. For observation $o$ and legal set $L(o)$, the probability of a legal move was

$$
\pi_\theta(a\mid o)= \frac{\exp z_\theta(o,a)}{\sum_{b\in L(o)}\exp z_\theta(o,b)}.
$$

A value estimate provides a baseline for evaluating the sampled move. PPO compares the new and old probabilities through their ratio $\rho_t$. Its clipped objective limits the incentive for a large change in one update.

$$
J_{\mathrm{clip}} = \mathbb{E}_t\left[\min\left(\rho_t\hat A_t,\mathrm{clip}(\rho_t,1-\epsilon,1+\epsilon)\hat A_t\right)\right].
$$

The early experiments used a learning rate of 0.0003, discount 0.99, GAE parameter 0.95 and clipping width 0.2. We trained three reward conditions against random legal players for one million environment steps each, with 490 updates per condition and one common training seed. Rank reward gave a linear score across finishing groups. Winner reward credited joint winners. VP gap measured the distance to the table leader. Their numerical scales differ.

| Objective | Completed training games | First 20 updates | Last 20 updates | First-place frequency at 1M vs random |
|---|---:|---:|---:|---:|
| Rank | 4,521 | −0.055 | +0.867 | 44.05% |
| Winner | 4,485 | 0.427 | 0.770 | 62.30% |
| VP gap | 3,850 | −5.846 | −0.658 | 60.71% |

![Training return by reward function](evidence/report297_returns.svg)

*Figure 1. Individual updates and trailing averages weighted by completed games. Each panel uses the units of its own reward. The curves describe the early MLP experiments.*

### 3.2  Why training return was insufficient

We evaluated frozen checkpoints on 63 seeds with four seat rotations per point. Against random opponents the rank-trained policy finished first in 11.11% of games at 100,000 steps, 68.25% at 500,000 and 44.05% at one million. The winner-trained policy reached 62.30% against random opponents but only 0.79% against three Strategic bots on a separate seed set. Both opponents and seeds changed between those evaluations. Even the best point on a learning curve gave little guidance about a different table.

![Frozen checkpoint strength against random and strategic opponents](evidence/report297_strength.svg)

*Figure 2. Nine checkpoint evaluations covering 2,268 games. Missing points correspond to evaluations that were never run.*

Continuing the rank checkpoint with an opponent curriculum improved mean rank by 0.418 against three Strategic bots, although it still finished at 3.379 on average. Introducing limited self-play later cost 10.94 percentage points of first-place frequency against that lineup. These results changed our development process. We began retaining older policies as benchmarks and checking whether an apparent improvement survived changes in opponents.

[Reward baselines](09_PPO_STAGE_C_BASELINE_STRENGTHENING_REPORT.md) · [Strategic holdout](10_PPO_STAGE_C_STRATEGIC_HOLDOUT_REPORT.md) · [Curriculum](13_PPO_STAGE_D_OPPONENT_CURRICULUM_TRAINING_FINAL_REPORT.md) · [Self-play](14_PPO_STAGE_E_LIMITED_SELF_PLAY_REPORT.md) · [Reconstructed training records](report297_FINAL_PROJECT_RESEARCH_EVIDENCE.md)

## 4  Stage II  Search, public history and entity representations

The first agents could exploit weak play. They still struggled to compare plans whose benefits appeared several rounds later. We explored three ways to give the decision process more information. Search could estimate the consequences of a move, a history encoder could retain public events, and attention could represent dependencies among entities on the current board.

### 4.1  What could search resolve within a move

A fair search must compare candidate actions under compatible hidden worlds. Spending the entire budget on one move could make an incomplete comparison look decisive. In an initial terminal-rollout test we required at least two complete candidate batches on 23 of 24 positions within ten seconds each. Only two positions qualified. We stopped before the planned 432-game comparison. This result established a computational bottleneck and left playing strength unmeasured for that version.

We then tested a separate, shorter search with a three-second budget and a frozen value function at truncated leaves. This implementation reached a median of ten complete batches per decision. Across 72 pairs of games it improved placement 12 times, tied 25 times and lost ground 35 times. Only two opening seeds were used, so we treat this comparison as descriptive. The reference averaged **1.500** and search averaged **2.056**. Including ties, first-place finishes fell from 49 to 31. Of 94,243 candidate rollouts, only 4,046 reached a terminal outcome. The remaining 95.71% relied on the learned value estimate. Search overrode the original move in 899 of 1,560 decisions. A small error in comparing two leaves could therefore affect play repeatedly. The experiment did not isolate the effects of horizon, value error and the override rule.

### 4.2  What the policy could remember or infer

The public-history pilot encoded the previous two completed rounds. A matched control supplied zero history. This distinction mattered because observations could include publicly observed shipments while retaining the secrecy of other players' VP holdings. After 96 PPO updates across six endpoints and 864 development games, the rank gain was **+0.010** (95% CI −0.101 to +0.132). Relative to the unchanged parent the history variant lost 0.122 places. The pilot did not justify opening its reserved test.

We also crossed two architectures with two opponent pools. A generalist MLP and an entity Transformer each trained against a fixed pool or a pool augmented with historical snapshots. The entity model used attention between board entities and produced a fixed vector of action scores. The attention operation aggregates information according to learned pairwise compatibility.

$$
\mathrm{Attention}(Q,K,V) = \mathrm{softmax}\left(\frac{QK^\top}{\sqrt{d_k}}\right)V.
$$

A query representing a player can weight a commodity or ship differently as the player's inventory changes. This capacity is useful only if training produces the right comparisons. With three seeds per condition and 96 updates per seed, the study used 1,152 updates and 2,359,296 learner microsteps. The 8,096 development games comprised 5,984 primary evaluation games, 1,920 sensitivity games and 192 cross-play games. In the primary comparison, the fixed-pool Transformer placed **0.202 ranks worse** than its MLP counterpart (adjusted 98⅓% interval for gain −0.398 to −0.027). Adding snapshots gave gains of +0.037 for the MLP and +0.136 for the Transformer, both uncertain. Parameter counts differed. None of these four implementations qualified for the reserved evaluation.

| Additional controlled study | Observed effect | Interpretation |
|---|---|---|
| Separate critic versus shared critic | +0.122 rank, 95% CI [−0.011, +0.243] | Insufficient evidence of a gain |
| GAE parameter 1.00 versus 0.95 | −0.111 rank, 95% CI [−0.319, +0.111] | Longer credit assignment remained uncertain |
| Learned selector at first expert disagreement | +0.520 relative VP, 97.5% CI [−0.139, +1.169] in 576 scenarios | Selectively accepting advice missed the threshold |
| Frozen economic adjustment on the mixed lineup | +0.328 rank, 95% CI [+0.219, +0.443] in a 1,536-game study | The first-place protection criterion on the standard lineup failed |

[Terminal search](168_F21_FINITE_SEARCH_VALIDATION_REPORT.md) · [Short search and history pilot](evidence/report304_midterm_and_protocols.md) · [Architecture study](report230_GENERALIST_FACTORIAL_FINAL_DELIVERY.md) · [Critic](report237_CRITIC_SEPARATION_FINAL_DELIVERY.md) · [GAE](report272_FINAL_PROJECT_ROADMAP_AND_NIGHT_AUDIT.md) · [Advice](report258_E6_PUBLIC_ADVICE_SELECTION_RESULT.md) · [Economic adjustment](evidence/report274_economic_confirmation_96.json)

### 4.3  A successful intervention and a misleading win rate

We selected a strong frozen policy, s0M, and asked whether combining models only during the Mayor's worker allocation could improve it. At each allocation step, three frozen policies voted by averaging their probabilities over legal moves. The action with the largest average was executed. All other decisions remained with s0M. We call this the **Mayor ensemble** (N08_Y).

We tested 48 reserved seeds, four lineups and all four seats for both policies, giving 768 matched pairs. The familiar lineups were three Strategic bots and a mixed table of E1973, s0M and Strategic. The reserved trios were E6, s1M and s2M in the first lineup and E6, E1996 and E1910 in the second. Here E followed by a number denotes a particular historical Evolver strategy. The gain had to reach 0.10 with a positive lower confidence bound and satisfy lineup-specific retention checks. A bootstrap over complete seeds used 10,000 draws.

| Opponents | Reference rank | Ensemble rank | Gain with 95% CI | First-place share before → after |
|---|---:|---:|---|---:|
| Three Strategic bots | 1.375 | 1.354 | +0.021 [−0.068, +0.120] | 73.70% → 76.56% |
| Mixed table | 2.151 | 1.948 | +0.203 [+0.036, +0.365] | 34.11% → 46.09% |
| Reserved lineup 1 | 3.151 | 2.896 | +0.255 [+0.156, +0.359] | 0.00% → 0.00% |
| Reserved lineup 2 | 2.474 | 2.448 | +0.026 [−0.063, +0.115] | 2.08% → 2.08% |
| **Equal-weight mean** | **2.288** | **2.161** | **+0.126 [+0.066, +0.185]** | **27.47% → 31.18%** |

The relative VP margin rose from +0.32 to +1.61. On the two reserved lineups, rank improved by 0.141 while first-place share stayed at 1.04%. Against the first reserved lineup alone, 26 pairs moved from third to second and 14 from fourth to second. These are genuine improvements even though none created a win. The withheld objects were lineups. Some individual policies were already familiar.

A development replay illustrates how a change in staffing can propagate. In round two the ensemble moved a worker from tobacco to a small indigo plant. It produced indigo in round three and shipped it in round four. Later, the ensemble bought a Customs House while the reference bought a large sugar mill. The ensemble finished first with 60 VP and the reference second with 48. In a counterexample the ensemble delayed its Factory, shipped fewer goods and fell from second to fourth. After the first difference both policies and their opponents remained free to react. The examples illustrate a sequence of consequences without attributing every later point to one worker.

We next added a rule for the Settler phase that matched plantations to available processing capacity. This **capacity policy** (N09_P) achieved 66.41% first-place share against a particular trio of Evolver opponents in development. When the newer simulator independently sampled three Evolver 1.52 opponents for each game, it finished first **once in 64 games** and placed third or fourth 60 times. The opponent interface and seeds also changed. This discovery made random-pool evaluation central to our final study.

[Mayor confirmation and capacity study](report296_FINAL_PROJECT_NOON_RESULTS.md) · [Replay evidence](evidence/report296_dev.json) · [Random-pool pilot](report299_N09_RANDOM_EVOLVER_PILOT.md)

## 5  Stage III  From legal candidate scoring to a full policy

### 5.1  What we learned from SpireNet

Our first Transformer changed how the board was represented while retaining fixed action outputs. SpireNet's technical documentation [10] describes a different design choice. A shared scorer relates each legal action to its source, target and global state. The project also separates action preferences from outcome predictions. These ideas raised two practical questions for our game. Could a shared scorer compare buying a mill with passing? Could it learn when a different role would improve the final result?

We adapted the principle to Puerto Rico in stages. We began with a frozen, playable baseline, replaced one type of decision at a time, and then trained a policy across all decision types. We used our own observations, labels and models. The games have different objectives, so their win rates have no direct numerical comparison.

### 5.2  Scoring buildings including Pass

For each of 768 training positions we evaluated every legal building action, including Pass, producing 6,354 terminal branches. The fixed-identifier head and the per-candidate head had 5,720 and 5,725 parameters respectively. Both used the same data, three replicas and 512 updates per replica. We evaluated three policies on 128 new seeds, four lineups and four seats, for **6,144 complete games**.

| Builder policy | Mean rank on the two primary lineups | First-place share | Mean rank across all four lineups |
|---|---:|---:|---:|
| Frozen Mayor ensemble | 1.650 | 59.67% | 2.223 |
| Fixed action head | 1.924 | 46.58% | 2.406 |
| Shared candidate head | 2.281 | 32.57% | 2.656 |

The two primary lineups were the familiar Strategic and mixed tables. The candidate head lost 0.631 places to the original policy (97.5% interval for gain −0.723 to −0.540). To understand the loss, we located the first different purchase in 1,024 matched primary games. In 811 pairs both policies bought a building but picked different ones. These pairs accounted for 0.510 of the overall 0.631-place deficit. Passing when the reference bought a building accounted for another 0.121. Excessive skipping was part of the problem. Most of the deficit appeared in games where the policies disagreed about **what to buy**. This grouping is descriptive because later decisions also changed.

### 5.3  Finding a useful role and knowing when to switch

At 192 independent positions we simulated every legal role under four compatible continuations, selected a proposed alternative, and evaluated it under four separate continuations. Subsequent play reverted to the frozen policy. This procedure changed 67 decisions and gained 0.163 places on average (95% CI 0.105 to 0.221). It quantified an opportunity accessible to a simulation procedure. A deployed network would have to recognize the opportunity using only the current observation.

We trained an MLP and a two-layer Transformer on the same 768 positions and 4,189 role labels. The models had 85,250 and 85,505 trainable parameters respectively. Each used three replicas with 512 updates per replica. The network predicted the difference in final rank between each role and the original choice. An alternative had to clear a predicted gain of 0.10. The input contained 15 rows of 159 features covering the public board, four players, seven roles and three ships. Every available role was scored. Passing is illegal in this phase.

| Method | Changed decisions among 192 positions | Better / same / worse among changes | Mean one-step rank gain |
|---|---:|---:|---:|
| Simulation-based selection | 67 | 46 / 10 / 11 | +0.163 |
| MLP | 6 | 0 / 4 / 2 | −0.012 |
| Two-layer Transformer | 11 | 1 / 4 / 6 | −0.035 |

The Transformer retained the original choice in 42 of the 46 positions where the simulation procedure found a successful improvement. About 78% of its gap to the procedure arose in positions where it kept the original choice. In another **6,144 complete games**, the primary-lineup mean ranks were 1.661 for the frozen policy, 1.666 for the MLP and 1.663 for the Transformer. The latter changed play in 575 of 1,024 primary pairs, with 119 better, 329 unchanged and 127 worse. Both missed opportunities and weak choices after switching mattered.

[Builder results](report285_N08_Y_BUILDER_SCORING_RESULT.md) · [First differing purchase](report286_N08_Y_BUILDER_REPLAY_DIAGNOSTICS.md) · [Role opportunities](report288_N08_Y_ROLE_OPPORTUNITY_SCREEN_RESULT.md) · [Training](report289_N08_Y_ROLE_TRAINING_RESULT.md) · [Full games](report290_N08_Y_ROLE_CONFIRMATION_RESULT.md) · [Role replay audit](report291_N08_Y_ROLE_REPLAY_DIAGNOSTICS.md)

### 5.4  Depth, width and training data

We first held the 768 positions fixed and compared three networks on 384 unseen positions. The two-layer, width-64 model had 85,505 parameters. A four-layer, width-64 model had 152,449. Increasing the two-layer width to 88 gave 155,585 parameters, providing a near parameter-matched comparison. Their gains on common simulation-identified opportunities, averaged across all positions, were +0.1113, +0.0957 and +0.1074. Neither larger model passed the criterion for a full-game evaluation.

A second study varied the data budget. We used nested training sets, three replicas per condition, 2,048 updates per replica, batch size 32 and Huber regression. The same 768 unseen positions were used in all six conditions. For the first pair of columns, simulation identified where to consider a change. For the second pair, the network itself had to decide whether the predicted gain justified switching.

| Training positions | Ranking gain, 2 layers | Ranking gain, 4 layers | Deployed threshold, 2 layers | Deployed threshold, 4 layers |
|---:|---:|---:|---:|---:|
| 768 | +0.0687 | +0.0697 | −0.0166 | −0.0319 |
| 1,536 | +0.0837 | +0.0781 | +0.0088 | −0.0208 |
| 3,072 | +0.0859 | +0.0954 | +0.0007 | −0.0023 |

![Role selection as a function of dataset size](evidence/report298_scale.svg)

*Figure 3. More examples improved alternative ranking at both depths. The effect of actually applying the switch remained close to zero at the largest scale.*

The extra gain attributable to depth as the dataset grew was +0.0085 places (98.75% CI −0.0410 to +0.0588). The planned 10,240-game follow-up remained unopened because the prespecified criterion failed. Even a four-layer model trained to imitate sampled opponents' roles changed 66.76% of role decisions without improving rank in 24 fresh pairs. This moved our attention to what happens **after a role is chosen**.

[Depth and width](report293_N08_Y_ROLE_DEPTH_WIDTH_RESULT.md) · [Data scaling](report298_ROLE_DATA_SCALE_RESULT.md) · [Role imitation](report300_N09_FOUR_LAYER_EVOLVER_CLONING.md)

### 5.5  A four-layer policy for the whole game

We used one model for all non-forced choices. The encoder receives 14 rows of 128 features. One row represents the global decision, four describe players, five describe commodities, three represent ships and one tracks progress within a composite action. Player and commodity rows summarize buildings and production. The model does not assign a separate token to each physical building. Four pre-normalized Transformer blocks use width 64, four attention heads, a feed-forward width of 128 and no dropout. The complete model has **186,562 parameters**.

The network combines the encoded global decision, focal player and composite-action progress into a context vector $h$. Each candidate vector $c_a$ adds a learned action embedding to a projection of 32 action attributes. A shared neural network takes the candidate, the context and their elementwise interaction.

$$
s_\theta(o,a)=\mathrm{MLP}\left([c_a,\ h,\ c_a\odot h]\right).
$$

The model evaluates the engine's legal set, including an optional Pass, and masks padding. At evaluation it takes the largest legal score. During imitation training it minimizes the weighted negative log probability of the demonstrated action $a_i$.

$$
\mathcal L_{\mathrm{BC}}=-\frac{\sum_i w_i \log \pi_\theta(a_i\mid o_i)}{\sum_i w_i}.
$$

The first full-policy pilot used 52 demonstration games and a separate 12-game validation set. Adding 32 games of PPO produced mean rank 3.500 on 24 new scenarios. In a second pilot with fresh scenarios, scaling demonstrations from 52 to 132 games under the same 32-game PPO budget moved mean rank from 3.417 to 2.917. Increasing PPO to 128 games gave 2.958. These small pilots justified a larger experiment while leaving the independent effect of data volume unresolved.

**Final training set.** We combined the 132 earlier demonstration games, the three automated opponent seats from 128 earlier PPO games, and 768 new four-teacher games. This provided 1,028 training games with 445,070 informative choices. The 12 validation games contributed 3,995 choices. We excluded 269,300 forced steps across the two splits. Each observation preceded the demonstrated move. No human trajectory entered training. In the rank-weighted variant, the demonstrator's eventual rank affected only its loss weight, never the policy input.

| Variant | Change from the preceding control | Training or selection |
|---|---|---|
| Plain | Original features with the expanded dataset and revised optimizer schedule | Unweighted imitation |
| Public | Add visible staffing, matched production capacity and role opportunities | Same data, initialization and batch order as Plain |
| Elite | Weight demonstrations by finishing rank | Weights 2.00, 1.25, 0.75 and 0.50 for places 1 through 4 |
| Repeat | Repeat Public with a different initialization and order | Sensitivity to one additional seed |
| PPO 64 and PPO 256 | Fine-tune the best imitation candidate on sampled games | Fixed checkpoints after 64 and 256 games |
| Pair | Learn from paired single-action interventions | 640 training pairs and 128 validation pairs |
| Distill | Match the average soft predictions of three trained policies | One student, temperature 1.3, six training epochs |

The first four variants used AdamW, batch size 512, weight decay 0.01, gradient clipping at 1 and 12 epochs. The cosine learning rate decreased from 0.0008 to 0.00008. We selected an epoch for each by minimum unweighted validation cross-entropy. **Elite** reached 92.17% imitation accuracy with cross-entropy 0.2300 at epoch 10. Distill had higher validation accuracy at 92.67%, yet Elite played better in development. Predicting the teacher's move and gaining rank are distinct objectives.

For PPO fine-tuning, $m$ denotes the VP margin over the mean opponent score. Every sampled decision in a game received the same terminal target

$$
R = (2.5-r)/1.5 + 0.25\,\mathrm{clip}(m/20,-1,1).
$$

This training used the standardized difference between the terminal target and the saved value estimate. We clipped probability ratios to [0.8, 1.2], added 0.5 times the mean squared value error to the loss, and subtracted 0.005 times policy entropy. With 16 games per collection batch, two optimization passes, 128 samples per minibatch and learning rate 0.00003, the 256-game run supplied 29,101 decisions and 470 optimizer steps.

![Imitation and subsequent reinforcement learning](evidence/report303_learning.svg)

*Figure 4. Imitation validation and the subsequent PPO run. We used a separate set of complete games to select the policy for evaluation.*

[Model implementation](../scripts/full_evolver_policy.py) · [Visible features](../scripts/sprint_features.py) · [PPO loss](../scripts/full_evolver_games.py) · [First pilot](report301_FULL_TRANSFORMER_BC_PPO.md) · [Scaling pilot](report302_FULL_TRANSFORMER_SCALE.md) · [Training protocol](../prompts/prompt232_FULL_POLICY_LEARNING_ARMS.md)

## 6  Final results

### 6.1  A locked comparison against sampled opponents

We evaluated eight candidates on 64 development scenarios, with 16 per focal seat. The earlier 132-game policy served as a reference only. We selected the lowest mean rank, resolving ties by fractional first-place share, relative VP and finally name order. Elite ranked 2.156 and earned 37.50% of first-place shares in development. We froze that checkpoint before comparing it on **256 previously held-out scenarios**. Each scenario assigned the focal seat and sampled three Evolver 1.52 opponents using the newer simulator's selection procedure. Each focal seat appeared 64 times. We reused the same scenario across the four arms, giving 1,024 full games.

| Focal policy | Mean rank ↓ | Fractional first-place share ↑ | Mean VP | Relative VP |
|---|---:|---:|---:|---:|
| Historical capacity policy (N09_P) | 3.539 | 0.78% | 33.54 | −11.38 |
| 52 demonstrations and 32 PPO games | 3.289 | 5.47% | 37.32 | −8.22 |
| 132 demonstrations and 32 PPO games | 2.875 | 12.50% | 43.78 | −2.18 |
| **Selected full policy (Elite)** | **2.344** | **27.93%** | **46.88** | **+2.55** |

We prespecified three comparisons, each requiring an estimated gain of at least 0.10 places and a positive lower interval bound. Intervals use 20,000 paired bootstrap draws stratified by seat, with 98⅓% coverage per contrast to account for the three comparisons.

| Prespecified comparison | Rank gain | Adjusted interval |
|---|---:|---:|
| Elite over the 132-game baseline | **+0.531** | **[+0.328, +0.734]** |
| Elite over the historical capacity policy | +1.195 | [+1.018, +1.367] |
| 132-game baseline over the 52-game baseline | +0.414 | [+0.242, +0.578] |

All three comparisons cleared the threshold. The historical policy's 0.78% share on these scenarios is consistent with the earlier warning from the 64-game pilot. The contrast between Elite and the previous learned baseline combines changes in data, representation, objective and training schedule. More specific attribution requires separate comparisons.

### 6.2  Did a student outperform a randomly drawn teacher

A first-place share above 25% alone is a weak benchmark. Each seat can have a different initial advantage. In a separate follow-up we generated **1,024 new scenarios**, 256 for each focal seat. We first played a table of four randomly sampled Evolver policies. We then replaced only the focal policy with the frozen Elite model, keeping the opening and three opponents matched. This directly estimates what happens when the learned policy takes a random teacher's seat. The procedure permits a strategy row to recur across games.

| Focal policy on the fresh scenarios | Mean rank | First-place share | Mean VP | Relative VP |
|---|---:|---:|---:|---:|
| Randomly sampled teacher | 2.498 | 25.59% | 45.53 | +0.47 |
| **Elite** | **2.328** | **29.15%** | **47.09** | **+2.59** |
| Elite with 256 additional PPO games | 2.326 | 30.03% | 47.74 | +2.86 |

**Elite gained 0.170 places over the random teacher** (95% CI +0.087 to +0.252). It finished higher in 391 matched pairs, at the same rank in 334 and lower in 299. The estimated gain was positive in all four seats, ranging from +0.070 to +0.297. Its first-place share improved by 3.56 percentage points (descriptive 95% CI +0.20 to +6.93), and its relative VP margin improved by 2.11 points. These estimates concern a draw from the tested population. They do not imply that Elite beats every individual teacher.

The PPO checkpoint had appeared promising in a secondary comparison on the original 256 scenarios, with a gain of 0.133 over Elite. We evaluated that checkpoint again using the same new openings as the teacher replacement study, reusing the Elite arm. The resulting gain was **+0.002** (95% CI −0.069 to +0.074). The upper endpoint falls below the prespecified 0.10-place target. We retained the imitation policy as our principal research result.

![Independent teacher replacement and PPO replication](evidence/report303_replication.svg)

*Figure 5. Teacher replacement and the PPO follow-up share the same 1,024 Elite games. All three policies were evaluated on the same openings.*

### 6.3  Which changes contributed most

We evaluated eight method contrasts on the same 256 scenarios used for the main comparison. Intervals are adjusted to 99.375% per contrast. These analyses help explain the result and reuse openings already present in the main study.

| Candidate over reference | Rank gain | Adjusted interval |
|---|---:|---:|
| Expanded Plain over 132-game baseline | +0.270 | [+0.055, +0.484] |
| Public over Plain | +0.270 | [+0.063, +0.473] |
| Elite over Public | −0.008 | [−0.219, +0.203] |
| Repeat over Public | −0.074 | [−0.279, +0.133] |
| PPO 64 over Elite | −0.031 | [−0.191, +0.125] |
| PPO 256 over Elite | +0.133 | [−0.064, +0.330] |
| Pair over Elite | +0.039 | [−0.066, +0.150] |
| Distill over Elite | +0.023 | [−0.137, +0.188] |

Plain changed the demonstration count, optimizer configuration and use of PPO together. Public versus Plain isolates a more precise change. Both models saw the same examples in the same order from the same initialization. Adding visible production and staffing features improved rank by 0.270. The weighting scheme alone had no clear incremental benefit. Elite's selection in development therefore supports the selected package without establishing the superiority of rank weighting.

We also exchanged role selection and the remaining decisions between the 132-game baseline and Elite. This measured how much of the improvement survived when only one part of the learned policy changed.

| Role selection | All other choices | Mean rank | Gain over baseline with 98.75% CI where prespecified |
|---|---|---:|---|
| Earlier baseline | Earlier baseline | 2.875 | Reference |
| Elite | Earlier baseline | 2.789 | +0.086 [−0.109, +0.285] |
| Earlier baseline | Elite | 2.379 | +0.496 [+0.289, +0.703] |
| Elite | Elite | 2.344 | +0.531 from the primary comparison |

![Role selection versus all remaining actions](evidence/report303_role_swap.svg)

*Figure 6. The largest clearly supported change came from replacing the rest of the policy. The gain from adding Elite's role choice to that hybrid was +0.035 [−0.180, +0.250].*

A role decides which opportunities exist. Its value still depends on how the policy staffs buildings, manages production, trades and ships. This experiment explains why improving the role scorer alone could leave whole-game performance almost unchanged. The policies encounter different later positions, so the two partial gains cannot be interpreted as independent additive contributions.

### 6.4  What the agent learned to buy

In a broad intervention study we changed a single choice to a runner-up candidate and then restored the frozen policy. Across 768 pairs the alternative did better 152 times, tied 460 times and did worse 156 times. The overall rank difference was −0.018. We then studied one interpretable early-game decision under an explicit eligibility rule.

For the first 256 eligible openings, the focal player could buy a small indigo or sugar production building matching a plantation, buy a different building, or legally pass. We replayed all three alternatives from the same position, restoring Elite immediately after that action. Buying the matching mill averaged rank 2.461, the model's best other building 2.629 and passing 2.816. The mill gained **0.355** places over passing (97.5% CI +0.160 to +0.551). The comparison against another purchase was inconclusive at +0.168 [−0.027, +0.359]. Elite already chose the matching mill in 253 of the 256 positions. For this subset the experiment explains an existing preference and offers little room for a new override.

### 6.5  Changing tables and estimating the chance of winning

On separate transfer tests with 64 scenarios per lineup, Elite earned 95.31% first-place share against the historical Evolver trio, 92.19% on the mixed table, 84.38% against three Strategic bots and 21.88% against three copies of the stronger E6 benchmark. The older 132-game baseline actually earned 98.44% against the historical trio. Model ordering depends on the lineup. In a direct match with all four policies present, 48 seeds and four seat rotations gave 192 games. Elite earned 45.57% of first-place shares, the sampled teacher 36.46%, the previous full policy 17.97% and the historical capacity policy 0%. Direct competition answers a different question from replacing one player while holding three opponents fixed.

A separate predictor estimated the acting player's eventual first-place share immediately before role selection. A move probability is a preference among legal actions. It cannot be read as the probability of winning the game. We trained a logistic model on 62 visible statistics and a small MLP on those statistics plus 64 frozen features from Public. We used 640 games to fit the forecast heads and 128 to validate them. The frozen Public encoder had already seen all 768 demonstration games. We reserved 192 fresh four-teacher games for the final forecast test.

| Evaluation population | Number of role decisions | Constant 0.25 | Logistic model | Neural predictor |
|---|---:|---:|---:|---:|
| Four sampled teachers | 12,208 | 0.18750 | 0.15082 | **0.14296** |
| Elite in the primary test | 4,049 | 0.20019 | 0.16020 | **0.15484** |

Entries are mean squared errors against fractional first-place outcomes, with lower values preferred. The additional neural features and nonlinear model reduced error on teacher games. We then ran an exploratory transfer check on Elite's decisions, resampling entire games to account for repeated decisions within a game. The estimated improvement over logistic regression had a confidence interval crossing zero. These forecasts are useful for replay analysis. They were evaluated independently of action selection and were never a source of extra information for the playing policy.

[Method ablations](evidence/report303_ablation.svg) · [Early building interventions](evidence/report303_early_building.svg) · [Transfer](evidence/report303_transfer.svg) · [Forecast calibration](evidence/report303_calibration.svg)

## 7  Discussion and conclusions

**What transferred.** The Mayor ensemble improved mean placement even against two reserved lineups, where it rarely won. The later full policy gained 0.531 places over the earlier learned baseline, and the fresh teacher replacement test showed a smaller but positive gain of 0.170. These are gains against different references. Neither can be added to the earlier Mayor result. Our strongest controlled evidence within the final family concerns the additional visible production features and the effect of changing the policy outside role selection.

**Why depth alone was an incomplete explanation.** A deeper role model could fit its training labels better while retaining the old action at the most useful opportunities. The full policy also saw many more decisions and learned the consequences of a role through demonstrated play in subsequent phases. A model that recognizes a good opportunity to produce still needs a viable staffing and shipping plan. The model swap made that distinction observable in whole games. We did not train an equally scaled, equally featured full-policy MLP against the last Transformer. The final results therefore leave the architecture-only question open.

**Limitations.** The first PPO curves use a single training seed per condition. The final comparisons measure variability over sampled games for frozen checkpoints. They do not capture the entire variation from retraining. The validation set for imitation contains only 12 games, and many decisions from one game are correlated. Repeated strategy rows are possible in the teacher pool. History and search remained experimental. Human play and human imitation were planned in the proposal but were excluded from the completed study. We make no claim about performance against experienced people.

**Next experiment.** We would compare a full-policy MLP and a Transformer on the same 1,028-game training set, matching parameter count, legal candidates, optimizer steps and visible features. We would repeat each training run with independent seeds and reserve entire strategy families for evaluation. This would separate the effect of attention from the effects of decision coverage, representation and familiarity with the teacher population.

The most informative result for our original goal is the matched replacement experiment. When we gave the learned agent the same seat and opponents as a random teacher, it achieved **mean rank 2.328 and 29.15% fractional first-place share**. The result gives us a measurable benchmark for a future fourth player and a reproducible way to test whether the next version is actually stronger.

## References

1. R. Dreżewski and M. Klęczar (2018). [Artificial Intelligence Techniques for the Puerto Rico Strategy Game](https://home.agh.edu.pl/~drezew/papers/drezewski2018artificial.pdf). Springer.
2. M. Lanctot et al. (2019). [OpenSpiel — A Framework for Reinforcement Learning in Games](https://arxiv.org/abs/1908.09453). arXiv 1908.09453.
3. J. Schulman, F. Wolski, P. Dhariwal, A. Radford and O. Klimov (2017). [Proximal Policy Optimization Algorithms](https://arxiv.org/abs/1707.06347). arXiv 1707.06347.
4. J. Schulman, P. Moritz, S. Levine, M. Jordan and P. Abbeel (2015). [High-Dimensional Continuous Control Using Generalized Advantage Estimation](https://arxiv.org/abs/1506.02438). arXiv 1506.02438.
5. S. Huang and S. Ontañón (2020). [A Closer Look at Invalid Action Masking in Policy Gradient Algorithms](https://arxiv.org/abs/2006.14171). arXiv 2006.14171.
6. M. Lanctot et al. (2017). [A Unified Game-Theoretic Approach to Multiagent Reinforcement Learning](https://arxiv.org/abs/1711.00832). NeurIPS.
7. D. Silver et al. (2017). [Mastering Chess and Shogi by Self-Play with a General Reinforcement Learning Algorithm](https://arxiv.org/abs/1712.01815). AlphaZero preprint.
8. A. Vaswani et al. (2017). [Attention Is All You Need](https://arxiv.org/abs/1706.03762). NeurIPS.
9. V. Zambaldi et al. (2018). [Relational Deep Reinforcement Learning](https://arxiv.org/abs/1806.01830). arXiv 1806.01830.
10. YuuLuo. [SpireNet technical documentation](https://github.com/YuuLuo/spirenet/blob/main/README.zh-CN.md). Open-source implementation and engineering reference.
11. S. Ross, G. Gordon and D. Bagnell (2011). [A Reduction of Imitation Learning and Structured Prediction to No-Regret Online Learning](https://proceedings.mlr.press/v15/ross11a.html). AISTATS, PMLR 15, 627–635.
12. C. Guo, G. Pleiss, Y. Sun and K. Q. Weinberger (2017). [On Calibration of Modern Neural Networks](https://proceedings.mlr.press/v70/guo17a.html). ICML, PMLR 70, 1321–1330.

## Appendix A  Research archive and verification

The [GitHub repository](https://github.com/1106266806/puerto-rico-rl) contains the simulator and research code. The [project research branch](https://github.com/1106266806/puerto-rico-rl/tree/codex/next-generation-ai) and [experiment index](evidence/report304_experiment_index.md) connect the paper to protocols, implementation branches, positive and negative results, and the original analyses. Historical working labels are retained in those records to make individual runs traceable.

| Question | Protocol or source | Data and results |
|---|---|---|
| How did PPO learn? | [Reconstruction](../scripts/course_ppo_evidence.py) | [Training updates](evidence/report297_updates.csv) and [checkpoints](evidence/report297_checkpoints.csv) |
| Did additional information help? | [Midterm methods and scope](evidence/report304_midterm_and_protocols.md) | [History](evidence/report304_history.json), [short search](evidence/report304_search.json), [expert advice](evidence/report304_advice.json) |
| Did the Mayor intervention transfer? | [Paired design](report295_FINAL_PROJECT_NOON_PLAN.md) | [Sealed four-lineup estimates](evidence/report296_confirm.json) |
| Did the role network benefit from scale? | [Nested design](report294_N08_Y_ROLE_DATA_SCALE_DESIGN.md) | [Three data budgets and controls](report298_ROLE_DATA_SCALE_RESULT.md) |
| How was the final policy chosen? | [Selection and primary comparisons](../prompts/prompt231_FULL_POLICY_STRENGTH_SPRINT.md) | [Per-game results](evidence/report303_games.csv) and [aggregate estimates](evidence/report303_results.json) |
| Which decisions account for the gain? | [Swap protocol](../prompts/prompt241_ROLE_SWAP.md) | [Intervention pairs](evidence/report303_interventions.csv) and [three building choices](evidence/report303_building.csv) |
| Does the gain replicate? | [Teacher replacement](../prompts/prompt242_RANDOM_TEACHER_REPLACEMENT.md) and [PPO replication](../prompts/prompt245_INDEPENDENT_PPO_REPLICATION.md) | [Paired results](evidence/report303_replication.svg) and [direct arena](evidence/report303_arena.csv) |
| How can a reader inspect the estimates? | [Independent verifier](../scripts/sprint_recheck.py) | [Offline dashboard](evidence/report303_dashboard.html) and [probability explorer](evidence/report303_probability.html) |

The final full-policy study recorded **11,200 completed game trajectories**. The count comprises 1,216 new demonstration, PPO and forecast-test games, 1,600 development and primary games, 2,304 additional ablation and swap games, 960 transfer and direct-arena games, 2,048 intervention branches and 3,072 fresh replication games. Several games share an opening. This total measures computation. Each statistical comparison uses its own matched sample size. Earlier studies are counted separately.

To reproduce the final paired summaries from the compact evidence, use Python 3.12 with NumPy in the research checkout.

```bash
git clone --branch codex/next-generation-ai --single-branch https://github.com/1106266806/puerto-rico-rl.git
cd puerto-rico-rl
python scripts/sprint_recheck.py
```

The verifier recalculates the model selection, seat balance, paired point estimates, intervention counts and bootstrap intervals. To use the interactive exhibits, open their HTML files locally after downloading the evidence directory. The [evidence manifest](report303_FULL_POLICY_STRENGTH_SPRINT.md) records model identity, file hashes and the separate replay checks. Trained weights, large replay stores, private student records and machine-specific execution logs are excluded from the public archive. The compact data support statistical verification without retraining.
