# F31：固定其他决策约束，仅加强角色选择

执行状态 **NEEDS_HANDOFF**；学习证据 **NOT_ASSESSED**；promotion_status=NOT_AUTHORIZED。
U：角色/其他均0.10；R：仅choose_role为0.30，其他0.10；不归一化、不重复乘beta。
原F21 r0A权重及完整Adam，lr0.000075、20%原冻结池；五对重复，每路524288样本。
父SHA256=580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349；父2348576样本/update1153。
本轮测试固定角色加强方案；总KL损失和梯度不保证相同，父策略不是正确动作标签。

首次起点：2026-10-10T17:45:40.023+08:00；关闭：2026-10-11T16:59:32.310+08:00；总墙钟：83632.286秒。
首次起点UTC：2026-10-10T09:45:40.023740+00:00；关闭UTC：2026-10-11T08:59:32.310134+00:00。
用户硬截止：2026-10-12T13:00:00.000+08:00；生产结束11:30、全部计算12:00、禁新网络12:45、凭证12:55、回收12:59。
worker完整累计活动时间未独立量测，null；update曲线保留全部rollout/PPO/reference/checkpoint耗时。

|阶段|样本|update|分片|评测局数|
|---|---:|---:|---:|---:|
|PILOT|327680|160|—|—|
|FORMAL|5242880|2560|—|—|
|calibration|—|—|504/504|2016|
|evaluation|—|—|14784/14784|59136|

## 未完成验收与真实失败
训练、校准及正式评测的完整性状态由上述实际计数及PASS凭证确定；最终机制、汇总或独立统计验收缺失，所以学习证据仍为NOT_ASSESSED。
本轮所有14784分片已完成，G1/G5各8命令均PASS；这不等于实验最终验收通过。
```json
{
  "at": 1791709170.3557146,
  "error": "'NoneType' object has no attribute 'load_state_dict'",
  "error_type": "AttributeError",
  "learning_evidence_status": "NOT_ASSESSED",
  "status": "NEEDS_HANDOFF",
  "traceback": "Traceback (most recent call last):\n  File \"D:\\spark\\编程练习\\波多黎各\\scripts\\train_stage_f31.py\", line 3009, in main\n    result = run_all(root, args.workers)\n  File \"D:\\spark\\编程练习\\波多黎各\\scripts\\train_stage_f31.py\", line 2846, in run_all\n    summary = evaluation.summarize_complete(root)\n  File \"D:\\spark\\编程练习\\波多黎各\\scripts\\evaluate_stage_f31.py\", line 973, in summarize_complete\n    mechanism = same_state_mechanism(root)\n  File \"D:\\spark\\编程练习\\波多黎各\\scripts\\evaluate_stage_f31.py\", line 1052, in same_state_mechanism\n    load_checkpoint(path, model, None, config)\n    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^\n  File \"D:\\spark\\编程练习\\波多黎各\\src\\puerto_rico\\rl\\ppo.py\", line 460, in load_checkpoint\n    optimizer.load_state_dict(payload[\"optimizer_state\"])\n    ^^^^^^^^^^^^^^^^^^^^^^^^^\nAttributeError: 'NoneType' object has no attribute 'load_state_dict'\n",
  "window_id": "0001"
}
```
首次G1正常失败修复重验机会未使用。当前错误发生于源码冻结、全部生产完成及G5通过之后，不能套用冻结前G1重验规则。
根因：same_state_mechanism调用load_checkpoint(path, model, None, config)，但ppo.load_checkpoint对optimizer调用load_state_dict。只读机制加载接口不匹配；失败不表示已产生模型收益证据。
原执行源码、状态、checkpoint、Adam、种子、分片、timing、receipt及barrier均保留；未修改冻结代码、未重启控制器、未重新生成游戏或训练。
下一缺口：新的明确修复/只读后处理授权、经独立验证的机制加载修复、三固定里程碑机制、完整汇总和独立统计审计。当前不自动恢复、不延长截止、不晋级。
三比较R-U/R-PARENT/U-PARENT及全部28桌：NOT_ASSESSED；五重复保留改善与全部保护门槛：NOT_ASSESSED。
|桌型|R-U|R-PARENT|U-PARENT|
|---|---|---|---|
|M1_RRR|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M2_SSS|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M3_D0_3|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M4_ABC|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M5_S_OLD_D0_A|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M6_S_NEW_D0_A|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M7_S_OLD_SLD_QB|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M8_S_NEW_SLD_QB|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M9_S_OLD_QB_HHE|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M10_S_NEW_QB_HHE|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M11_S_OLD_SLD_HHE|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M12_S_NEW_SLD_HHE|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|M13_EXPERT_TRIPLE|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|X01|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|X02|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|X03|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|X04|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|X05|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|X06|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|X07|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|X08|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|X09|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|D01|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|D02|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|D03|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|H01|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|H02|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|
|H03|NOT_ASSESSED|NOT_ASSESSED|NOT_ASSESSED|

主22桌≥0.10/CI下界>0；4/5正且全部≥-0.10；R-U池CI下界≥-0.10；R-PARENT池≥0.10/CI下界>0；六保护桌排名/首位下界；28桌全部点与宏平均门槛，全部未评估。
机制原F29八父片/32局及十路131072/262144/524288三个固定里程碑：NOT_ASSESSED；没有新增游戏。
方法仍冻结为5rep×48seed交叉bootstrap10000次/30030，固定终点绝对CI seed-only；本交付未运行或伪造缺失的统计。

公平屏障：8/8；里程碑：80/80。
```json
[
  {
    "level": 65536,
    "sha256": "2FE4FF971FD4D855F4C58D46B584DA2FBB33E64533E4BF5B784B20B13CA2DC7D",
    "status": "PASS"
  },
  {
    "level": 131072,
    "sha256": "A9C8968DCA8A1262A598B4BE982531DE063D94DB9AB7703F610BA227B0A6D298",
    "status": "PASS"
  },
  {
    "level": 196608,
    "sha256": "717D9AC9082BDC07509CBEE85F156C4107FD2CEE5BFED0ABB46DD800D11D70A8",
    "status": "PASS"
  },
  {
    "level": 262144,
    "sha256": "81000A679D7E797CF78F13BED03F9FCC26E8199CBDB5FE0EDD600316167DBFE6",
    "status": "PASS"
  },
  {
    "level": 327680,
    "sha256": "514B5D6F6D47ECEBF9B8F1D02D545E6A6C0EBCED84536FC71A8476043D3BEECE",
    "status": "PASS"
  },
  {
    "level": 393216,
    "sha256": "12787D820BF7067433F3B40DCCDBF93D615101470CF38601B1BBCB396A3F32B9",
    "status": "PASS"
  },
  {
    "level": 458752,
    "sha256": "8C769C1A43EB5F56CE3E510F36D02107BEAE1881CF4778DF998DCD9A2616D6C9",
    "status": "PASS"
  },
  {
    "level": 524288,
    "sha256": "59B715AD3FF357404C5B02715875274E138E39CA9406DDD28614A080A8C4B1ED",
    "status": "PASS"
  }
]
```
独立完整性审计：
```json
{
  "status": "PASS",
  "validations": {
    "g1": {
      "command_seconds": 5669.635143280029,
      "commands": 8,
      "status": "PASS"
    },
    "g5": {
      "command_seconds": 6545.171944618225,
      "commands": 8,
      "status": "PASS"
    }
  },
  "exact_statistical_recalculation": false
}
```

## 十路进度、课程与恢复
```json
[
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 5825,
      "CONVERSION_CHALLENGE": 2140,
      "EXPERT_CONTROL": 3563,
      "FROZEN_POOL": 5939,
      "MIXED_STRATEGIC_EXPERT": 9196,
      "STRATEGIC_DUAL": 6105
    },
    "checkpoint_seconds": 2.0135742999846116,
    "checkpoint_sha256": "2083565A12BD4A30E72773B6D0C7E96E49AC3EF3F3BD44DB628358AB7CEA5E69",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 7,
            "D0+A+B": 7,
            "D0+A+C": 7,
            "D0+B+C": 7,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 6
          },
          "episode_count": 48,
          "learner_seats": {
            "0": 13,
            "1": 12,
            "2": 11,
            "3": 12
          },
          "percentage_training": 0.177764892578125,
          "sample_count": 5825
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 4,
            "S_NEW+D0+C": 4,
            "S_OLD+D0+B": 4
          },
          "episode_count": 12,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "percentage_training": 0.0653076171875,
          "sample_count": 2140
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 5,
            "SLD_v3+HHE_v3+D0": 6,
            "SLD_v3+QB_v3+D0": 6,
            "SLD_v3+QB_v3+HHE_v3": 6
          },
          "episode_count": 23,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 5,
            "3": 6
          },
          "percentage_training": 0.108734130859375,
          "sample_count": 3563
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 10,
            "P0+P1+P2": 9,
            "P1+P1+P1": 9,
            "P2+P2+P2": 9
          },
          "episode_count": 37,
          "learner_seats": {
            "0": 9,
            "1": 10,
            "2": 9,
            "3": 9
          },
          "percentage_training": 0.181243896484375,
          "sample_count": 5939
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 11,
            "S_NEW+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 6,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+QB_v3": 11
          },
          "episode_count": 49,
          "learner_seats": {
            "0": 12,
            "1": 12,
            "2": 13,
            "3": 12
          },
          "percentage_training": 0.2806396484375,
          "sample_count": 9196
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_OLD+S_OLD": 6
          },
          "episode_count": 36,
          "learner_seats": {
            "0": 9,
            "1": 8,
            "2": 10,
            "3": 9
          },
          "percentage_training": 0.186309814453125,
          "sample_count": 6105
        }
      },
      "total_samples": 32768
    },
    "kind": "PILOT",
    "milestones": 0,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.1,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s0U",
    "samples": 32768,
    "telemetry": {
      "completed_games": 201,
      "ppo_update_seconds": 68.78389229986351,
      "reference_forward_seconds": 2.2774401999777183,
      "role_samples": 3329,
      "rollout_seconds": 504.4327134997584
    },
    "updates": 16,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 6082,
      "CONVERSION_CHALLENGE": 2175,
      "EXPERT_CONTROL": 3784,
      "FROZEN_POOL": 6146,
      "MIXED_STRATEGIC_EXPERT": 8586,
      "STRATEGIC_DUAL": 5995
    },
    "checkpoint_seconds": 2.071452699950896,
    "checkpoint_sha256": "8C53F4F199A1BC21DCD805DDB05802B6DFB057D1C5BCE698D8BE80F5D1A76B9C",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 7,
            "D0+A+B": 8,
            "D0+A+C": 7,
            "D0+B+C": 7,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 7
          },
          "episode_count": 50,
          "learner_seats": {
            "0": 13,
            "1": 12,
            "2": 13,
            "3": 12
          },
          "percentage_training": 0.18560791015625,
          "sample_count": 6082
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 4,
            "S_NEW+D0+C": 4,
            "S_OLD+D0+B": 4
          },
          "episode_count": 12,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "percentage_training": 0.066375732421875,
          "sample_count": 2175
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 6,
            "SLD_v3+HHE_v3+D0": 6,
            "SLD_v3+QB_v3+D0": 6,
            "SLD_v3+QB_v3+HHE_v3": 6
          },
          "episode_count": 24,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 6,
            "3": 6
          },
          "percentage_training": 0.115478515625,
          "sample_count": 3784
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 10,
            "P0+P1+P2": 9,
            "P1+P1+P1": 9,
            "P2+P2+P2": 9
          },
          "episode_count": 37,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 10,
            "3": 9
          },
          "percentage_training": 0.18756103515625,
          "sample_count": 6146
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 5,
            "S_OLD+QB_v3+HHE_v3": 5,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+QB_v3": 11
          },
          "episode_count": 46,
          "learner_seats": {
            "0": 12,
            "1": 12,
            "2": 10,
            "3": 12
          },
          "percentage_training": 0.26202392578125,
          "sample_count": 8586
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_OLD+S_OLD": 6
          },
          "episode_count": 36,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 9,
            "3": 9
          },
          "percentage_training": 0.182952880859375,
          "sample_count": 5995
        }
      },
      "total_samples": 32768
    },
    "kind": "PILOT",
    "milestones": 0,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.3,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s0R",
    "samples": 32768,
    "telemetry": {
      "completed_games": 201,
      "ppo_update_seconds": 90.2444481998682,
      "reference_forward_seconds": 2.422367599909194,
      "role_samples": 3349,
      "rollout_seconds": 506.1616621998837
    },
    "updates": 16,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 5846,
      "CONVERSION_CHALLENGE": 2140,
      "EXPERT_CONTROL": 3799,
      "FROZEN_POOL": 6455,
      "MIXED_STRATEGIC_EXPERT": 8653,
      "STRATEGIC_DUAL": 5875
    },
    "checkpoint_seconds": 2.0902125000720844,
    "checkpoint_sha256": "FAC7C1ECAF2F741CEC0A2BCB30D9F586BE0517E6AA36FDD15096D64E09C16710",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 7,
            "D0+A+B": 8,
            "D0+A+C": 7,
            "D0+B+C": 7,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 7
          },
          "episode_count": 50,
          "learner_seats": {
            "0": 13,
            "1": 12,
            "2": 12,
            "3": 13
          },
          "percentage_training": 0.17840576171875,
          "sample_count": 5846
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 5,
            "S_NEW+D0+C": 4,
            "S_OLD+D0+B": 4
          },
          "episode_count": 13,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 4,
            "3": 3
          },
          "percentage_training": 0.0653076171875,
          "sample_count": 2140
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 6,
            "SLD_v3+HHE_v3+D0": 6,
            "SLD_v3+QB_v3+D0": 6,
            "SLD_v3+QB_v3+HHE_v3": 7
          },
          "episode_count": 25,
          "learner_seats": {
            "0": 6,
            "1": 7,
            "2": 6,
            "3": 6
          },
          "percentage_training": 0.115936279296875,
          "sample_count": 3799
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 10,
            "P0+P1+P2": 9,
            "P1+P1+P1": 10,
            "P2+P2+P2": 10
          },
          "episode_count": 39,
          "learner_seats": {
            "0": 9,
            "1": 10,
            "2": 11,
            "3": 9
          },
          "percentage_training": 0.196990966796875,
          "sample_count": 6455
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 11,
            "S_NEW+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 6,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+QB_v3": 11
          },
          "episode_count": 49,
          "learner_seats": {
            "0": 13,
            "1": 12,
            "2": 12,
            "3": 12
          },
          "percentage_training": 0.264068603515625,
          "sample_count": 8653
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 5,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_OLD+S_OLD": 6
          },
          "episode_count": 35,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 8,
            "3": 9
          },
          "percentage_training": 0.179290771484375,
          "sample_count": 5875
        }
      },
      "total_samples": 32768
    },
    "kind": "PILOT",
    "milestones": 0,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.1,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s1U",
    "samples": 32768,
    "telemetry": {
      "completed_games": 207,
      "ppo_update_seconds": 68.1702056999784,
      "reference_forward_seconds": 2.395905299927108,
      "role_samples": 3360,
      "rollout_seconds": 509.2998871001182
    },
    "updates": 16,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 7265,
      "CONVERSION_CHALLENGE": 1985,
      "EXPERT_CONTROL": 2216,
      "FROZEN_POOL": 6108,
      "MIXED_STRATEGIC_EXPERT": 9178,
      "STRATEGIC_DUAL": 6016
    },
    "checkpoint_seconds": 2.118902300018817,
    "checkpoint_sha256": "4DDE23A283CE6CE4A1EAF7EB33BB45FB6FEB9A95D4C892AC1BE921FEA71227E5",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 9,
            "D0+A+B": 9,
            "D0+A+C": 9,
            "D0+B+C": 9,
            "D0+D0+A": 9,
            "D0+D0+B": 8,
            "D0+D0+C": 8
          },
          "episode_count": 61,
          "learner_seats": {
            "0": 16,
            "1": 15,
            "2": 13,
            "3": 17
          },
          "percentage_training": 0.221710205078125,
          "sample_count": 7265
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 4,
            "S_NEW+D0+C": 3,
            "S_OLD+D0+B": 4
          },
          "episode_count": 11,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 2,
            "3": 3
          },
          "percentage_training": 0.060577392578125,
          "sample_count": 1985
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+QB_v3+HHE_v3": 4
          },
          "episode_count": 13,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 4,
            "3": 3
          },
          "percentage_training": 0.067626953125,
          "sample_count": 2216
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 10,
            "P0+P1+P2": 9,
            "P1+P1+P1": 10,
            "P2+P2+P2": 10
          },
          "episode_count": 39,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 11,
            "3": 10
          },
          "percentage_training": 0.1864013671875,
          "sample_count": 6108
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 11,
            "S_NEW+SLD_v3+HHE_v3": 6,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 6,
            "S_OLD+SLD_v3+HHE_v3": 11,
            "S_OLD+SLD_v3+QB_v3": 11
          },
          "episode_count": 51,
          "learner_seats": {
            "0": 13,
            "1": 13,
            "2": 14,
            "3": 11
          },
          "percentage_training": 0.28009033203125,
          "sample_count": 9178
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_OLD+S_OLD": 7
          },
          "episode_count": 37,
          "learner_seats": {
            "0": 9,
            "1": 10,
            "2": 9,
            "3": 9
          },
          "percentage_training": 0.18359375,
          "sample_count": 6016
        }
      },
      "total_samples": 32768
    },
    "kind": "PILOT",
    "milestones": 0,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.3,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s1R",
    "samples": 32768,
    "telemetry": {
      "completed_games": 208,
      "ppo_update_seconds": 86.48579609999433,
      "reference_forward_seconds": 2.2112137000076473,
      "role_samples": 3416,
      "rollout_seconds": 491.5924536996754
    },
    "updates": 16,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 7320,
      "CONVERSION_CHALLENGE": 2119,
      "EXPERT_CONTROL": 2021,
      "FROZEN_POOL": 6364,
      "MIXED_STRATEGIC_EXPERT": 8740,
      "STRATEGIC_DUAL": 6204
    },
    "checkpoint_seconds": 2.029395799851045,
    "checkpoint_sha256": "0200547C5D6A4F6DFAC59C88B41B187D36D8B45F513FF307DCBC0A42D85E00D2",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 9,
            "D0+A+B": 10,
            "D0+A+C": 9,
            "D0+B+C": 9,
            "D0+D0+A": 9,
            "D0+D0+B": 9,
            "D0+D0+C": 9
          },
          "episode_count": 64,
          "learner_seats": {
            "0": 15,
            "1": 16,
            "2": 17,
            "3": 16
          },
          "percentage_training": 0.223388671875,
          "sample_count": 7320
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 4,
            "S_NEW+D0+C": 3,
            "S_OLD+D0+B": 4
          },
          "episode_count": 11,
          "learner_seats": {
            "0": 2,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "percentage_training": 0.064666748046875,
          "sample_count": 2119
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+QB_v3+HHE_v3": 3
          },
          "episode_count": 12,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "percentage_training": 0.061676025390625,
          "sample_count": 2021
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 10,
            "P0+P1+P2": 9,
            "P1+P1+P1": 10,
            "P2+P2+P2": 9
          },
          "episode_count": 38,
          "learner_seats": {
            "0": 10,
            "1": 9,
            "2": 9,
            "3": 10
          },
          "percentage_training": 0.1942138671875,
          "sample_count": 6364
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 5,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+QB_v3": 11
          },
          "episode_count": 47,
          "learner_seats": {
            "0": 13,
            "1": 12,
            "2": 11,
            "3": 11
          },
          "percentage_training": 0.2667236328125,
          "sample_count": 8740
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_OLD+S_OLD": 6
          },
          "episode_count": 36,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 9,
            "3": 9
          },
          "percentage_training": 0.1893310546875,
          "sample_count": 6204
        }
      },
      "total_samples": 32768
    },
    "kind": "PILOT",
    "milestones": 0,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.1,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s2U",
    "samples": 32768,
    "telemetry": {
      "completed_games": 204,
      "ppo_update_seconds": 68.1198550000554,
      "reference_forward_seconds": 2.2586208002176136,
      "role_samples": 3454,
      "rollout_seconds": 485.6364137995988
    },
    "updates": 16,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 5954,
      "CONVERSION_CHALLENGE": 2177,
      "EXPERT_CONTROL": 3613,
      "FROZEN_POOL": 6294,
      "MIXED_STRATEGIC_EXPERT": 8484,
      "STRATEGIC_DUAL": 6246
    },
    "checkpoint_seconds": 2.015371399698779,
    "checkpoint_sha256": "875979707C5F67A067E3CA0EA665FB2689F334864C3E5806BC4E5E5E22F0F9E4",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 7,
            "D0+A+B": 8,
            "D0+A+C": 7,
            "D0+B+C": 7,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 7
          },
          "episode_count": 50,
          "learner_seats": {
            "0": 12,
            "1": 13,
            "2": 12,
            "3": 13
          },
          "percentage_training": 0.18170166015625,
          "sample_count": 5954
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 4,
            "S_NEW+D0+C": 4,
            "S_OLD+D0+B": 4
          },
          "episode_count": 12,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "percentage_training": 0.066436767578125,
          "sample_count": 2177
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 6,
            "SLD_v3+HHE_v3+D0": 6,
            "SLD_v3+QB_v3+D0": 6,
            "SLD_v3+QB_v3+HHE_v3": 6
          },
          "episode_count": 24,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 6,
            "3": 6
          },
          "percentage_training": 0.110260009765625,
          "sample_count": 3613
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 10,
            "P0+P1+P2": 9,
            "P1+P1+P1": 10,
            "P2+P2+P2": 9
          },
          "episode_count": 38,
          "learner_seats": {
            "0": 10,
            "1": 9,
            "2": 10,
            "3": 9
          },
          "percentage_training": 0.19207763671875,
          "sample_count": 6294
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 5,
            "S_OLD+QB_v3+HHE_v3": 5,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+QB_v3": 11
          },
          "episode_count": 46,
          "learner_seats": {
            "0": 13,
            "1": 11,
            "2": 11,
            "3": 11
          },
          "percentage_training": 0.2589111328125,
          "sample_count": 8484
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_OLD+S_OLD": 7
          },
          "episode_count": 37,
          "learner_seats": {
            "0": 8,
            "1": 10,
            "2": 10,
            "3": 9
          },
          "percentage_training": 0.19061279296875,
          "sample_count": 6246
        }
      },
      "total_samples": 32768
    },
    "kind": "PILOT",
    "milestones": 0,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.3,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s2R",
    "samples": 32768,
    "telemetry": {
      "completed_games": 203,
      "ppo_update_seconds": 85.17351329966914,
      "reference_forward_seconds": 2.1228604002390057,
      "role_samples": 3317,
      "rollout_seconds": 505.0452174001839
    },
    "updates": 16,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 5651,
      "CONVERSION_CHALLENGE": 2274,
      "EXPERT_CONTROL": 3512,
      "FROZEN_POOL": 6758,
      "MIXED_STRATEGIC_EXPERT": 8480,
      "STRATEGIC_DUAL": 6093
    },
    "checkpoint_seconds": 1.9971286000218242,
    "checkpoint_sha256": "87F70521D8F44A85A93C07095EB792484C42FB1D38D808A5E4FEBFC9FAD6C28C",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 7,
            "D0+A+B": 7,
            "D0+A+C": 7,
            "D0+B+C": 7,
            "D0+D0+A": 7,
            "D0+D0+B": 6,
            "D0+D0+C": 6
          },
          "episode_count": 47,
          "learner_seats": {
            "0": 12,
            "1": 11,
            "2": 12,
            "3": 12
          },
          "percentage_training": 0.172454833984375,
          "sample_count": 5651
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 4,
            "S_NEW+D0+C": 4,
            "S_OLD+D0+B": 4
          },
          "episode_count": 12,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "percentage_training": 0.06939697265625,
          "sample_count": 2274
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 5,
            "SLD_v3+HHE_v3+D0": 5,
            "SLD_v3+QB_v3+D0": 6,
            "SLD_v3+QB_v3+HHE_v3": 6
          },
          "episode_count": 22,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 5,
            "3": 5
          },
          "percentage_training": 0.107177734375,
          "sample_count": 3512
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 11,
            "P0+P1+P2": 10,
            "P1+P1+P1": 10,
            "P2+P2+P2": 10
          },
          "episode_count": 41,
          "learner_seats": {
            "0": 9,
            "1": 11,
            "2": 11,
            "3": 10
          },
          "percentage_training": 0.20623779296875,
          "sample_count": 6758
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 5,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+QB_v3": 11
          },
          "episode_count": 47,
          "learner_seats": {
            "0": 12,
            "1": 11,
            "2": 12,
            "3": 12
          },
          "percentage_training": 0.2587890625,
          "sample_count": 8480
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 5,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_OLD+S_OLD": 6
          },
          "episode_count": 35,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 8,
            "3": 9
          },
          "percentage_training": 0.185943603515625,
          "sample_count": 6093
        }
      },
      "total_samples": 32768
    },
    "kind": "PILOT",
    "milestones": 0,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.1,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s3U",
    "samples": 32768,
    "telemetry": {
      "completed_games": 200,
      "ppo_update_seconds": 66.25183449999895,
      "reference_forward_seconds": 2.0908053998136893,
      "role_samples": 3280,
      "rollout_seconds": 503.0004040002823
    },
    "updates": 16,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 5876,
      "CONVERSION_CHALLENGE": 3678,
      "EXPERT_CONTROL": 1982,
      "FROZEN_POOL": 6192,
      "MIXED_STRATEGIC_EXPERT": 8801,
      "STRATEGIC_DUAL": 6239
    },
    "checkpoint_seconds": 2.0298375003039837,
    "checkpoint_sha256": "A7E9FF13D0DB932DED6B6E7ECEF778A8025C112A02A2E6CC78BF7BE0CE524CE6",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 7,
            "D0+A+B": 8,
            "D0+A+C": 7,
            "D0+B+C": 7,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 7
          },
          "episode_count": 50,
          "learner_seats": {
            "0": 12,
            "1": 13,
            "2": 13,
            "3": 12
          },
          "percentage_training": 0.1793212890625,
          "sample_count": 5876
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 7,
            "S_NEW+D0+C": 7,
            "S_OLD+D0+B": 7
          },
          "episode_count": 21,
          "learner_seats": {
            "0": 6,
            "1": 5,
            "2": 5,
            "3": 5
          },
          "percentage_training": 0.11224365234375,
          "sample_count": 3678
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 2,
            "SLD_v3+HHE_v3+D0": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+QB_v3+HHE_v3": 3
          },
          "episode_count": 11,
          "learner_seats": {
            "0": 3,
            "1": 2,
            "2": 3,
            "3": 3
          },
          "percentage_training": 0.06048583984375,
          "sample_count": 1982
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 10,
            "P0+P1+P2": 9,
            "P1+P1+P1": 10,
            "P2+P2+P2": 9
          },
          "episode_count": 38,
          "learner_seats": {
            "0": 9,
            "1": 10,
            "2": 9,
            "3": 10
          },
          "percentage_training": 0.18896484375,
          "sample_count": 6192
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 6,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+QB_v3": 11
          },
          "episode_count": 48,
          "learner_seats": {
            "0": 12,
            "1": 12,
            "2": 12,
            "3": 12
          },
          "percentage_training": 0.268585205078125,
          "sample_count": 8801
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_OLD+S_OLD": 7
          },
          "episode_count": 37,
          "learner_seats": {
            "0": 10,
            "1": 9,
            "2": 9,
            "3": 9
          },
          "percentage_training": 0.190399169921875,
          "sample_count": 6239
        }
      },
      "total_samples": 32768
    },
    "kind": "PILOT",
    "milestones": 0,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.3,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s3R",
    "samples": 32768,
    "telemetry": {
      "completed_games": 201,
      "ppo_update_seconds": 86.35963170020841,
      "reference_forward_seconds": 2.228199699893594,
      "role_samples": 3338,
      "rollout_seconds": 492.07261729997117
    },
    "updates": 16,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 7234,
      "CONVERSION_CHALLENGE": 2130,
      "EXPERT_CONTROL": 2031,
      "FROZEN_POOL": 5911,
      "MIXED_STRATEGIC_EXPERT": 8859,
      "STRATEGIC_DUAL": 6603
    },
    "checkpoint_seconds": 1.9597301996545866,
    "checkpoint_sha256": "930BFF91F50A424017D0307B4E6BE248C8E5654599F1917B72E016906A108D94",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 9,
            "D0+A+B": 10,
            "D0+A+C": 9,
            "D0+B+C": 9,
            "D0+D0+A": 9,
            "D0+D0+B": 9,
            "D0+D0+C": 9
          },
          "episode_count": 64,
          "learner_seats": {
            "0": 16,
            "1": 17,
            "2": 15,
            "3": 16
          },
          "percentage_training": 0.22076416015625,
          "sample_count": 7234
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 4,
            "S_NEW+D0+C": 4,
            "S_OLD+D0+B": 4
          },
          "episode_count": 12,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "percentage_training": 0.06500244140625,
          "sample_count": 2130
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+QB_v3+HHE_v3": 3
          },
          "episode_count": 12,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "percentage_training": 0.061981201171875,
          "sample_count": 2031
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 10,
            "P0+P1+P2": 9,
            "P1+P1+P1": 9,
            "P2+P2+P2": 9
          },
          "episode_count": 37,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 10,
            "3": 9
          },
          "percentage_training": 0.180389404296875,
          "sample_count": 5911
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 5,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+QB_v3": 11
          },
          "episode_count": 47,
          "learner_seats": {
            "0": 12,
            "1": 11,
            "2": 12,
            "3": 12
          },
          "percentage_training": 0.270355224609375,
          "sample_count": 8859
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_OLD+S_OLD": 7
          },
          "episode_count": 37,
          "learner_seats": {
            "0": 10,
            "1": 9,
            "2": 9,
            "3": 9
          },
          "percentage_training": 0.201507568359375,
          "sample_count": 6603
        }
      },
      "total_samples": 32768
    },
    "kind": "PILOT",
    "milestones": 0,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.1,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s4U",
    "samples": 32768,
    "telemetry": {
      "completed_games": 205,
      "ppo_update_seconds": 64.61759679950774,
      "reference_forward_seconds": 1.9201938001206145,
      "role_samples": 3396,
      "rollout_seconds": 467.5319650998572
    },
    "updates": 16,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 6119,
      "CONVERSION_CHALLENGE": 3661,
      "EXPERT_CONTROL": 2027,
      "FROZEN_POOL": 6403,
      "MIXED_STRATEGIC_EXPERT": 8220,
      "STRATEGIC_DUAL": 6338
    },
    "checkpoint_seconds": 1.859357799985446,
    "checkpoint_sha256": "678EC24A5B938EC21B6D4A9518068B8A70D035353767F9A9875FCCDC6B8D47A7",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 7,
            "D0+A+B": 8,
            "D0+A+C": 7,
            "D0+B+C": 7,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 7
          },
          "episode_count": 50,
          "learner_seats": {
            "0": 13,
            "1": 13,
            "2": 11,
            "3": 13
          },
          "percentage_training": 0.186737060546875,
          "sample_count": 6119
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 7,
            "S_NEW+D0+C": 7,
            "S_OLD+D0+B": 7
          },
          "episode_count": 21,
          "learner_seats": {
            "0": 5,
            "1": 6,
            "2": 5,
            "3": 5
          },
          "percentage_training": 0.111724853515625,
          "sample_count": 3661
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+QB_v3+HHE_v3": 3
          },
          "episode_count": 12,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "percentage_training": 0.061859130859375,
          "sample_count": 2027
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 10,
            "P0+P1+P2": 9,
            "P1+P1+P1": 10,
            "P2+P2+P2": 10
          },
          "episode_count": 39,
          "learner_seats": {
            "0": 10,
            "1": 9,
            "2": 11,
            "3": 9
          },
          "percentage_training": 0.195404052734375,
          "sample_count": 6403
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 5,
            "S_OLD+QB_v3+HHE_v3": 5,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+QB_v3": 10
          },
          "episode_count": 45,
          "learner_seats": {
            "0": 10,
            "1": 12,
            "2": 12,
            "3": 11
          },
          "percentage_training": 0.2508544921875,
          "sample_count": 8220
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 7,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6,
            "S_OLD+S_NEW+D0": 7,
            "S_OLD+S_OLD+S_OLD": 7
          },
          "episode_count": 39,
          "learner_seats": {
            "0": 11,
            "1": 9,
            "2": 9,
            "3": 10
          },
          "percentage_training": 0.19342041015625,
          "sample_count": 6338
        }
      },
      "total_samples": 32768
    },
    "kind": "PILOT",
    "milestones": 0,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.3,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s4R",
    "samples": 32768,
    "telemetry": {
      "completed_games": 202,
      "ppo_update_seconds": 80.47284909978043,
      "reference_forward_seconds": 2.182629000162706,
      "role_samples": 3369,
      "rollout_seconds": 463.3631496998714
    },
    "updates": 16,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 105153,
      "CONVERSION_CHALLENGE": 42874,
      "EXPERT_CONTROL": 41156,
      "FROZEN_POOL": 104455,
      "MIXED_STRATEGIC_EXPERT": 147143,
      "STRATEGIC_DUAL": 83507
    },
    "checkpoint_seconds": 63.700463401852176,
    "checkpoint_sha256": "EBFF8D1973361CDF83386F936B4E1F85C0BA32588A1ADFE5790A94D43E2CDE2C",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 126,
            "D0+A+B": 126,
            "D0+A+C": 126,
            "D0+B+C": 126,
            "D0+D0+A": 126,
            "D0+D0+B": 126,
            "D0+D0+C": 126
          },
          "episode_count": 882,
          "learner_seats": {
            "0": 222,
            "1": 219,
            "2": 221,
            "3": 220
          },
          "percentage_training": 0.2005634307861328,
          "sample_count": 105153
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 79,
            "S_NEW+D0+C": 78,
            "S_OLD+D0+B": 79
          },
          "episode_count": 236,
          "learner_seats": {
            "0": 60,
            "1": 59,
            "2": 58,
            "3": 59
          },
          "percentage_training": 0.08177566528320312,
          "sample_count": 42874
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 59,
            "SLD_v3+HHE_v3+D0": 59,
            "SLD_v3+QB_v3+D0": 59,
            "SLD_v3+QB_v3+HHE_v3": 60
          },
          "episode_count": 237,
          "learner_seats": {
            "0": 59,
            "1": 61,
            "2": 57,
            "3": 60
          },
          "percentage_training": 0.07849884033203125,
          "sample_count": 41156
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 159,
            "P0+P1+P2": 158,
            "P1+P1+P1": 158,
            "P2+P2+P2": 158
          },
          "episode_count": 633,
          "learner_seats": {
            "0": 160,
            "1": 157,
            "2": 159,
            "3": 157
          },
          "percentage_training": 0.1992321014404297,
          "sample_count": 104455
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 179,
            "S_NEW+SLD_v3+HHE_v3": 90,
            "S_NEW+SLD_v3+QB_v3": 90,
            "S_OLD+QB_v3+HHE_v3": 90,
            "S_OLD+SLD_v3+HHE_v3": 179,
            "S_OLD+SLD_v3+QB_v3": 179
          },
          "episode_count": 807,
          "learner_seats": {
            "0": 201,
            "1": 204,
            "2": 203,
            "3": 199
          },
          "percentage_training": 0.2806529998779297,
          "sample_count": 147143
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 81,
            "S_OLD+S_NEW+A": 81,
            "S_OLD+S_NEW+B": 81,
            "S_OLD+S_NEW+C": 81,
            "S_OLD+S_NEW+D0": 81,
            "S_OLD+S_OLD+S_OLD": 81
          },
          "episode_count": 486,
          "learner_seats": {
            "0": 119,
            "1": 120,
            "2": 122,
            "3": 125
          },
          "percentage_training": 0.15927696228027344,
          "sample_count": 83507
        }
      },
      "total_samples": 524288
    },
    "kind": "FORMAL",
    "milestones": 8,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.1,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s0U",
    "samples": 524288,
    "telemetry": {
      "completed_games": 3277,
      "ppo_update_seconds": 947.1272360007279,
      "reference_forward_seconds": 32.57436630036682,
      "role_samples": 52453,
      "rollout_seconds": 6941.785626700614
    },
    "updates": 256,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 104599,
      "CONVERSION_CHALLENGE": 42267,
      "EXPERT_CONTROL": 42930,
      "FROZEN_POOL": 104565,
      "MIXED_STRATEGIC_EXPERT": 146485,
      "STRATEGIC_DUAL": 83442
    },
    "checkpoint_seconds": 63.09008179954253,
    "checkpoint_sha256": "27997ACA83AFC53972D31F427B9E5275E658F6EB27ECF09F1713E57084760813",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 125,
            "D0+A+B": 126,
            "D0+A+C": 125,
            "D0+B+C": 125,
            "D0+D0+A": 125,
            "D0+D0+B": 125,
            "D0+D0+C": 125
          },
          "episode_count": 876,
          "learner_seats": {
            "0": 220,
            "1": 221,
            "2": 217,
            "3": 218
          },
          "percentage_training": 0.1995067596435547,
          "sample_count": 104599
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 78,
            "S_NEW+D0+C": 77,
            "S_OLD+D0+B": 77
          },
          "episode_count": 232,
          "learner_seats": {
            "0": 59,
            "1": 58,
            "2": 59,
            "3": 56
          },
          "percentage_training": 0.08061790466308594,
          "sample_count": 42267
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 61,
            "SLD_v3+HHE_v3+D0": 61,
            "SLD_v3+QB_v3+D0": 61,
            "SLD_v3+QB_v3+HHE_v3": 62
          },
          "episode_count": 245,
          "learner_seats": {
            "0": 61,
            "1": 64,
            "2": 60,
            "3": 60
          },
          "percentage_training": 0.08188247680664062,
          "sample_count": 42930
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 160,
            "P0+P1+P2": 159,
            "P1+P1+P1": 160,
            "P2+P2+P2": 160
          },
          "episode_count": 639,
          "learner_seats": {
            "0": 163,
            "1": 158,
            "2": 157,
            "3": 161
          },
          "percentage_training": 0.19944190979003906,
          "sample_count": 104565
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 177,
            "S_NEW+SLD_v3+HHE_v3": 89,
            "S_NEW+SLD_v3+QB_v3": 89,
            "S_OLD+QB_v3+HHE_v3": 89,
            "S_OLD+SLD_v3+HHE_v3": 177,
            "S_OLD+SLD_v3+QB_v3": 177
          },
          "episode_count": 798,
          "learner_seats": {
            "0": 198,
            "1": 201,
            "2": 199,
            "3": 200
          },
          "percentage_training": 0.27939796447753906,
          "sample_count": 146485
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 82,
            "S_OLD+S_NEW+A": 81,
            "S_OLD+S_NEW+B": 81,
            "S_OLD+S_NEW+C": 81,
            "S_OLD+S_NEW+D0": 81,
            "S_OLD+S_OLD+S_OLD": 82
          },
          "episode_count": 488,
          "learner_seats": {
            "0": 119,
            "1": 118,
            "2": 127,
            "3": 124
          },
          "percentage_training": 0.15915298461914062,
          "sample_count": 83442
        }
      },
      "total_samples": 524288
    },
    "kind": "FORMAL",
    "milestones": 8,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.3,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s0R",
    "samples": 524288,
    "telemetry": {
      "completed_games": 3274,
      "ppo_update_seconds": 1202.7402495988645,
      "reference_forward_seconds": 33.412915900116786,
      "role_samples": 53215,
      "rollout_seconds": 6954.182457600022
    },
    "updates": 256,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 105129,
      "CONVERSION_CHALLENGE": 43011,
      "EXPERT_CONTROL": 42504,
      "FROZEN_POOL": 103981,
      "MIXED_STRATEGIC_EXPERT": 146090,
      "STRATEGIC_DUAL": 83573
    },
    "checkpoint_seconds": 63.82066690153442,
    "checkpoint_sha256": "B6ACD64E91031F8B57CC6C04407FA0BD08CFF0B0F396342CC149E624DFD8C9C9",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 126,
            "D0+A+B": 126,
            "D0+A+C": 126,
            "D0+B+C": 126,
            "D0+D0+A": 126,
            "D0+D0+B": 125,
            "D0+D0+C": 125
          },
          "episode_count": 880,
          "learner_seats": {
            "0": 222,
            "1": 228,
            "2": 217,
            "3": 213
          },
          "percentage_training": 0.2005176544189453,
          "sample_count": 105129
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 79,
            "S_NEW+D0+C": 78,
            "S_OLD+D0+B": 78
          },
          "episode_count": 235,
          "learner_seats": {
            "0": 59,
            "1": 58,
            "2": 58,
            "3": 60
          },
          "percentage_training": 0.08203697204589844,
          "sample_count": 43011
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 61,
            "SLD_v3+HHE_v3+D0": 61,
            "SLD_v3+QB_v3+D0": 62,
            "SLD_v3+QB_v3+HHE_v3": 62
          },
          "episode_count": 246,
          "learner_seats": {
            "0": 60,
            "1": 63,
            "2": 60,
            "3": 63
          },
          "percentage_training": 0.0810699462890625,
          "sample_count": 42504
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 159,
            "P0+P1+P2": 158,
            "P1+P1+P1": 159,
            "P2+P2+P2": 158
          },
          "episode_count": 634,
          "learner_seats": {
            "0": 162,
            "1": 154,
            "2": 158,
            "3": 160
          },
          "percentage_training": 0.19832801818847656,
          "sample_count": 103981
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 179,
            "S_NEW+SLD_v3+HHE_v3": 89,
            "S_NEW+SLD_v3+QB_v3": 90,
            "S_OLD+QB_v3+HHE_v3": 90,
            "S_OLD+SLD_v3+HHE_v3": 179,
            "S_OLD+SLD_v3+QB_v3": 179
          },
          "episode_count": 806,
          "learner_seats": {
            "0": 202,
            "1": 199,
            "2": 202,
            "3": 203
          },
          "percentage_training": 0.2786445617675781,
          "sample_count": 146090
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 83,
            "S_OLD+S_NEW+A": 83,
            "S_OLD+S_NEW+B": 83,
            "S_OLD+S_NEW+C": 82,
            "S_OLD+S_NEW+D0": 83,
            "S_OLD+S_OLD+S_OLD": 83
          },
          "episode_count": 497,
          "learner_seats": {
            "0": 120,
            "1": 123,
            "2": 129,
            "3": 125
          },
          "percentage_training": 0.15940284729003906,
          "sample_count": 83573
        }
      },
      "total_samples": 524288
    },
    "kind": "FORMAL",
    "milestones": 8,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.1,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s1U",
    "samples": 524288,
    "telemetry": {
      "completed_games": 3294,
      "ppo_update_seconds": 945.2833284995286,
      "reference_forward_seconds": 32.567530199186876,
      "role_samples": 52639,
      "rollout_seconds": 6949.090457200538
    },
    "updates": 256,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 104332,
      "CONVERSION_CHALLENGE": 41476,
      "EXPERT_CONTROL": 41494,
      "FROZEN_POOL": 105385,
      "MIXED_STRATEGIC_EXPERT": 147413,
      "STRATEGIC_DUAL": 84188
    },
    "checkpoint_seconds": 63.157876399345696,
    "checkpoint_sha256": "98985722890A29C68D4A4B51AA510CD8C6B8E190D7C07D09581A03F23D42F312",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 125,
            "D0+A+B": 125,
            "D0+A+C": 125,
            "D0+B+C": 125,
            "D0+D0+A": 125,
            "D0+D0+B": 125,
            "D0+D0+C": 124
          },
          "episode_count": 874,
          "learner_seats": {
            "0": 218,
            "1": 218,
            "2": 217,
            "3": 221
          },
          "percentage_training": 0.19899749755859375,
          "sample_count": 104332
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 77,
            "S_NEW+D0+C": 76,
            "S_OLD+D0+B": 77
          },
          "episode_count": 230,
          "learner_seats": {
            "0": 57,
            "1": 59,
            "2": 57,
            "3": 57
          },
          "percentage_training": 0.07910919189453125,
          "sample_count": 41476
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 59,
            "SLD_v3+HHE_v3+D0": 59,
            "SLD_v3+QB_v3+D0": 59,
            "SLD_v3+QB_v3+HHE_v3": 60
          },
          "episode_count": 237,
          "learner_seats": {
            "0": 58,
            "1": 61,
            "2": 59,
            "3": 59
          },
          "percentage_training": 0.07914352416992188,
          "sample_count": 41494
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 160,
            "P0+P1+P2": 159,
            "P1+P1+P1": 160,
            "P2+P2+P2": 159
          },
          "episode_count": 638,
          "learner_seats": {
            "0": 160,
            "1": 161,
            "2": 160,
            "3": 157
          },
          "percentage_training": 0.2010059356689453,
          "sample_count": 105385
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 179,
            "S_NEW+SLD_v3+HHE_v3": 89,
            "S_NEW+SLD_v3+QB_v3": 90,
            "S_OLD+QB_v3+HHE_v3": 90,
            "S_OLD+SLD_v3+HHE_v3": 178,
            "S_OLD+SLD_v3+QB_v3": 179
          },
          "episode_count": 805,
          "learner_seats": {
            "0": 205,
            "1": 198,
            "2": 199,
            "3": 203
          },
          "percentage_training": 0.28116798400878906,
          "sample_count": 147413
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 82,
            "S_OLD+S_NEW+A": 82,
            "S_OLD+S_NEW+B": 81,
            "S_OLD+S_NEW+C": 81,
            "S_OLD+S_NEW+D0": 82,
            "S_OLD+S_OLD+S_OLD": 82
          },
          "episode_count": 490,
          "learner_seats": {
            "0": 121,
            "1": 122,
            "2": 126,
            "3": 121
          },
          "percentage_training": 0.16057586669921875,
          "sample_count": 84188
        }
      },
      "total_samples": 524288
    },
    "kind": "FORMAL",
    "milestones": 8,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.3,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s1R",
    "samples": 524288,
    "telemetry": {
      "completed_games": 3270,
      "ppo_update_seconds": 1200.821449800511,
      "reference_forward_seconds": 33.009920999524184,
      "role_samples": 53104,
      "rollout_seconds": 6942.378246899811
    },
    "updates": 256,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 104510,
      "CONVERSION_CHALLENGE": 42156,
      "EXPERT_CONTROL": 43222,
      "FROZEN_POOL": 105012,
      "MIXED_STRATEGIC_EXPERT": 145852,
      "STRATEGIC_DUAL": 83536
    },
    "checkpoint_seconds": 61.95369679911528,
    "checkpoint_sha256": "F0FFF755A11190D257868B0C6DC848B6FAF4D6F2CF3D161935966A6E245FB80F",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 125,
            "D0+A+B": 125,
            "D0+A+C": 125,
            "D0+B+C": 125,
            "D0+D0+A": 125,
            "D0+D0+B": 124,
            "D0+D0+C": 124
          },
          "episode_count": 873,
          "learner_seats": {
            "0": 221,
            "1": 220,
            "2": 215,
            "3": 217
          },
          "percentage_training": 0.19933700561523438,
          "sample_count": 104510
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 76,
            "S_NEW+D0+C": 76,
            "S_OLD+D0+B": 76
          },
          "episode_count": 228,
          "learner_seats": {
            "0": 57,
            "1": 56,
            "2": 58,
            "3": 57
          },
          "percentage_training": 0.08040618896484375,
          "sample_count": 42156
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 63,
            "SLD_v3+HHE_v3+D0": 63,
            "SLD_v3+QB_v3+D0": 63,
            "SLD_v3+QB_v3+HHE_v3": 63
          },
          "episode_count": 252,
          "learner_seats": {
            "0": 64,
            "1": 61,
            "2": 63,
            "3": 64
          },
          "percentage_training": 0.08243942260742188,
          "sample_count": 43222
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 161,
            "P0+P1+P2": 160,
            "P1+P1+P1": 161,
            "P2+P2+P2": 161
          },
          "episode_count": 643,
          "learner_seats": {
            "0": 159,
            "1": 160,
            "2": 162,
            "3": 162
          },
          "percentage_training": 0.20029449462890625,
          "sample_count": 105012
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 177,
            "S_NEW+SLD_v3+HHE_v3": 88,
            "S_NEW+SLD_v3+QB_v3": 89,
            "S_OLD+QB_v3+HHE_v3": 89,
            "S_OLD+SLD_v3+HHE_v3": 176,
            "S_OLD+SLD_v3+QB_v3": 177
          },
          "episode_count": 796,
          "learner_seats": {
            "0": 193,
            "1": 201,
            "2": 202,
            "3": 200
          },
          "percentage_training": 0.27819061279296875,
          "sample_count": 145852
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 82,
            "S_OLD+S_NEW+A": 82,
            "S_OLD+S_NEW+B": 82,
            "S_OLD+S_NEW+C": 82,
            "S_OLD+S_NEW+D0": 82,
            "S_OLD+S_OLD+S_OLD": 82
          },
          "episode_count": 492,
          "learner_seats": {
            "0": 127,
            "1": 123,
            "2": 121,
            "3": 121
          },
          "percentage_training": 0.159332275390625,
          "sample_count": 83536
        }
      },
      "total_samples": 524288
    },
    "kind": "FORMAL",
    "milestones": 8,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.1,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s2U",
    "samples": 524288,
    "telemetry": {
      "completed_games": 3280,
      "ppo_update_seconds": 950.0776694009546,
      "reference_forward_seconds": 32.850013101124205,
      "role_samples": 52008,
      "rollout_seconds": 7040.894697299809
    },
    "updates": 256,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 105251,
      "CONVERSION_CHALLENGE": 41953,
      "EXPERT_CONTROL": 43091,
      "FROZEN_POOL": 104919,
      "MIXED_STRATEGIC_EXPERT": 145978,
      "STRATEGIC_DUAL": 83096
    },
    "checkpoint_seconds": 62.50352420040872,
    "checkpoint_sha256": "57A2DA383883EE3399600AB1B36C84C9A01727774ED71754BA6B25DD0040FA15",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 126,
            "D0+A+B": 127,
            "D0+A+C": 126,
            "D0+B+C": 126,
            "D0+D0+A": 126,
            "D0+D0+B": 126,
            "D0+D0+C": 126
          },
          "episode_count": 883,
          "learner_seats": {
            "0": 218,
            "1": 221,
            "2": 223,
            "3": 221
          },
          "percentage_training": 0.20075035095214844,
          "sample_count": 105251
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 76,
            "S_NEW+D0+C": 75,
            "S_OLD+D0+B": 76
          },
          "episode_count": 227,
          "learner_seats": {
            "0": 56,
            "1": 58,
            "2": 56,
            "3": 57
          },
          "percentage_training": 0.08001899719238281,
          "sample_count": 41953
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 62,
            "SLD_v3+HHE_v3+D0": 63,
            "SLD_v3+QB_v3+D0": 63,
            "SLD_v3+QB_v3+HHE_v3": 63
          },
          "episode_count": 251,
          "learner_seats": {
            "0": 65,
            "1": 63,
            "2": 62,
            "3": 61
          },
          "percentage_training": 0.08218955993652344,
          "sample_count": 43091
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 161,
            "P0+P1+P2": 160,
            "P1+P1+P1": 160,
            "P2+P2+P2": 160
          },
          "episode_count": 641,
          "learner_seats": {
            "0": 160,
            "1": 161,
            "2": 163,
            "3": 157
          },
          "percentage_training": 0.2001171112060547,
          "sample_count": 104919
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 177,
            "S_NEW+SLD_v3+HHE_v3": 89,
            "S_NEW+SLD_v3+QB_v3": 89,
            "S_OLD+QB_v3+HHE_v3": 89,
            "S_OLD+SLD_v3+HHE_v3": 177,
            "S_OLD+SLD_v3+QB_v3": 177
          },
          "episode_count": 798,
          "learner_seats": {
            "0": 201,
            "1": 198,
            "2": 197,
            "3": 202
          },
          "percentage_training": 0.2784309387207031,
          "sample_count": 145978
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 82,
            "S_OLD+S_NEW+A": 81,
            "S_OLD+S_NEW+B": 81,
            "S_OLD+S_NEW+C": 81,
            "S_OLD+S_NEW+D0": 82,
            "S_OLD+S_OLD+S_OLD": 82
          },
          "episode_count": 489,
          "learner_seats": {
            "0": 123,
            "1": 121,
            "2": 121,
            "3": 124
          },
          "percentage_training": 0.1584930419921875,
          "sample_count": 83096
        }
      },
      "total_samples": 524288
    },
    "kind": "FORMAL",
    "milestones": 8,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.3,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s2R",
    "samples": 524288,
    "telemetry": {
      "completed_games": 3285,
      "ppo_update_seconds": 1202.3905571999494,
      "reference_forward_seconds": 33.058681300492026,
      "role_samples": 53206,
      "rollout_seconds": 7016.924522400368
    },
    "updates": 256,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 105141,
      "CONVERSION_CHALLENGE": 41800,
      "EXPERT_CONTROL": 42588,
      "FROZEN_POOL": 104241,
      "MIXED_STRATEGIC_EXPERT": 146706,
      "STRATEGIC_DUAL": 83812
    },
    "checkpoint_seconds": 62.136978200636804,
    "checkpoint_sha256": "70FEB3C7C9CE0C3416596EBDF4BE2C210E9D7F1D1EA9DB3AC939CAB337F8E4FB",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 126,
            "D0+A+B": 127,
            "D0+A+C": 126,
            "D0+B+C": 126,
            "D0+D0+A": 126,
            "D0+D0+B": 126,
            "D0+D0+C": 126
          },
          "episode_count": 883,
          "learner_seats": {
            "0": 220,
            "1": 220,
            "2": 224,
            "3": 219
          },
          "percentage_training": 0.20054054260253906,
          "sample_count": 105141
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 76,
            "S_NEW+D0+C": 75,
            "S_OLD+D0+B": 75
          },
          "episode_count": 226,
          "learner_seats": {
            "0": 56,
            "1": 59,
            "2": 55,
            "3": 56
          },
          "percentage_training": 0.0797271728515625,
          "sample_count": 41800
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 61,
            "SLD_v3+HHE_v3+D0": 62,
            "SLD_v3+QB_v3+D0": 62,
            "SLD_v3+QB_v3+HHE_v3": 62
          },
          "episode_count": 247,
          "learner_seats": {
            "0": 62,
            "1": 61,
            "2": 62,
            "3": 62
          },
          "percentage_training": 0.08123016357421875,
          "sample_count": 42588
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 158,
            "P0+P1+P2": 157,
            "P1+P1+P1": 157,
            "P2+P2+P2": 157
          },
          "episode_count": 629,
          "learner_seats": {
            "0": 153,
            "1": 157,
            "2": 161,
            "3": 158
          },
          "percentage_training": 0.1988239288330078,
          "sample_count": 104241
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 178,
            "S_NEW+SLD_v3+HHE_v3": 89,
            "S_NEW+SLD_v3+QB_v3": 89,
            "S_OLD+QB_v3+HHE_v3": 89,
            "S_OLD+SLD_v3+HHE_v3": 178,
            "S_OLD+SLD_v3+QB_v3": 178
          },
          "episode_count": 801,
          "learner_seats": {
            "0": 207,
            "1": 201,
            "2": 193,
            "3": 200
          },
          "percentage_training": 0.2798194885253906,
          "sample_count": 146706
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 82,
            "S_OLD+S_NEW+A": 82,
            "S_OLD+S_NEW+B": 82,
            "S_OLD+S_NEW+C": 82,
            "S_OLD+S_NEW+D0": 82,
            "S_OLD+S_OLD+S_OLD": 83
          },
          "episode_count": 493,
          "learner_seats": {
            "0": 122,
            "1": 122,
            "2": 125,
            "3": 124
          },
          "percentage_training": 0.15985870361328125,
          "sample_count": 83812
        }
      },
      "total_samples": 524288
    },
    "kind": "FORMAL",
    "milestones": 8,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.1,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s3U",
    "samples": 524288,
    "telemetry": {
      "completed_games": 3275,
      "ppo_update_seconds": 949.398071300704,
      "reference_forward_seconds": 32.33041080099065,
      "role_samples": 52346,
      "rollout_seconds": 7021.538286100025
    },
    "updates": 256,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 104289,
      "CONVERSION_CHALLENGE": 42575,
      "EXPERT_CONTROL": 43033,
      "FROZEN_POOL": 103776,
      "MIXED_STRATEGIC_EXPERT": 146848,
      "STRATEGIC_DUAL": 83767
    },
    "checkpoint_seconds": 61.4637917005457,
    "checkpoint_sha256": "480E35CF02527C989B81B8F39CDEC88CB38B551B52A8FF4C6DFD65FB031DAEF2",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 126,
            "D0+A+B": 126,
            "D0+A+C": 126,
            "D0+B+C": 126,
            "D0+D0+A": 125,
            "D0+D0+B": 125,
            "D0+D0+C": 125
          },
          "episode_count": 879,
          "learner_seats": {
            "0": 218,
            "1": 225,
            "2": 222,
            "3": 214
          },
          "percentage_training": 0.1989154815673828,
          "sample_count": 104289
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 78,
            "S_NEW+D0+C": 77,
            "S_OLD+D0+B": 77
          },
          "episode_count": 232,
          "learner_seats": {
            "0": 59,
            "1": 57,
            "2": 56,
            "3": 60
          },
          "percentage_training": 0.08120536804199219,
          "sample_count": 42575
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 63,
            "SLD_v3+HHE_v3+D0": 63,
            "SLD_v3+QB_v3+D0": 63,
            "SLD_v3+QB_v3+HHE_v3": 63
          },
          "episode_count": 252,
          "learner_seats": {
            "0": 61,
            "1": 63,
            "2": 66,
            "3": 62
          },
          "percentage_training": 0.08207893371582031,
          "sample_count": 43033
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 158,
            "P0+P1+P2": 157,
            "P1+P1+P1": 158,
            "P2+P2+P2": 158
          },
          "episode_count": 631,
          "learner_seats": {
            "0": 159,
            "1": 157,
            "2": 154,
            "3": 161
          },
          "percentage_training": 0.19793701171875,
          "sample_count": 103776
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 178,
            "S_NEW+SLD_v3+HHE_v3": 89,
            "S_NEW+SLD_v3+QB_v3": 89,
            "S_OLD+QB_v3+HHE_v3": 89,
            "S_OLD+SLD_v3+HHE_v3": 178,
            "S_OLD+SLD_v3+QB_v3": 179
          },
          "episode_count": 802,
          "learner_seats": {
            "0": 201,
            "1": 196,
            "2": 203,
            "3": 202
          },
          "percentage_training": 0.28009033203125,
          "sample_count": 146848
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 82,
            "S_OLD+S_NEW+A": 82,
            "S_OLD+S_NEW+B": 82,
            "S_OLD+S_NEW+C": 82,
            "S_OLD+S_NEW+D0": 82,
            "S_OLD+S_OLD+S_OLD": 83
          },
          "episode_count": 493,
          "learner_seats": {
            "0": 125,
            "1": 124,
            "2": 121,
            "3": 123
          },
          "percentage_training": 0.1597728729248047,
          "sample_count": 83767
        }
      },
      "total_samples": 524288
    },
    "kind": "FORMAL",
    "milestones": 8,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.3,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s3R",
    "samples": 524288,
    "telemetry": {
      "completed_games": 3285,
      "ppo_update_seconds": 1203.3510884998832,
      "reference_forward_seconds": 33.21383069991134,
      "role_samples": 53336,
      "rollout_seconds": 7013.465759399696
    },
    "updates": 256,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 104507,
      "CONVERSION_CHALLENGE": 41668,
      "EXPERT_CONTROL": 42784,
      "FROZEN_POOL": 105286,
      "MIXED_STRATEGIC_EXPERT": 146288,
      "STRATEGIC_DUAL": 83755
    },
    "checkpoint_seconds": 56.86261439952068,
    "checkpoint_sha256": "B9BBC9BCB2A5E44183351D4726F5E37973257CCC1108F3C4BB4BE548141CE229",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 126,
            "D0+A+B": 126,
            "D0+A+C": 126,
            "D0+B+C": 126,
            "D0+D0+A": 126,
            "D0+D0+B": 126,
            "D0+D0+C": 125
          },
          "episode_count": 881,
          "learner_seats": {
            "0": 217,
            "1": 222,
            "2": 222,
            "3": 220
          },
          "percentage_training": 0.19933128356933594,
          "sample_count": 104507
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 76,
            "S_NEW+D0+C": 75,
            "S_OLD+D0+B": 76
          },
          "episode_count": 227,
          "learner_seats": {
            "0": 57,
            "1": 58,
            "2": 56,
            "3": 56
          },
          "percentage_training": 0.07947540283203125,
          "sample_count": 41668
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 62,
            "SLD_v3+HHE_v3+D0": 62,
            "SLD_v3+QB_v3+D0": 63,
            "SLD_v3+QB_v3+HHE_v3": 63
          },
          "episode_count": 250,
          "learner_seats": {
            "0": 62,
            "1": 62,
            "2": 61,
            "3": 65
          },
          "percentage_training": 0.08160400390625,
          "sample_count": 42784
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 159,
            "P0+P1+P2": 158,
            "P1+P1+P1": 159,
            "P2+P2+P2": 158
          },
          "episode_count": 634,
          "learner_seats": {
            "0": 157,
            "1": 162,
            "2": 158,
            "3": 157
          },
          "percentage_training": 0.20081710815429688,
          "sample_count": 105286
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 180,
            "S_NEW+SLD_v3+HHE_v3": 90,
            "S_NEW+SLD_v3+QB_v3": 90,
            "S_OLD+QB_v3+HHE_v3": 90,
            "S_OLD+SLD_v3+HHE_v3": 180,
            "S_OLD+SLD_v3+QB_v3": 180
          },
          "episode_count": 810,
          "learner_seats": {
            "0": 209,
            "1": 196,
            "2": 203,
            "3": 202
          },
          "percentage_training": 0.279022216796875,
          "sample_count": 146288
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 82,
            "S_OLD+S_NEW+A": 82,
            "S_OLD+S_NEW+B": 82,
            "S_OLD+S_NEW+C": 82,
            "S_OLD+S_NEW+D0": 82,
            "S_OLD+S_OLD+S_OLD": 82
          },
          "episode_count": 492,
          "learner_seats": {
            "0": 122,
            "1": 124,
            "2": 123,
            "3": 123
          },
          "percentage_training": 0.15974998474121094,
          "sample_count": 83755
        }
      },
      "total_samples": 524288
    },
    "kind": "FORMAL",
    "milestones": 8,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.1,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s4U",
    "samples": 524288,
    "telemetry": {
      "completed_games": 3290,
      "ppo_update_seconds": 851.1347048991593,
      "reference_forward_seconds": 29.260557901347056,
      "role_samples": 52897,
      "rollout_seconds": 6308.549109000363
    },
    "updates": 256,
    "worker_active_seconds": null
  },
  {
    "buckets": {
      "ANCHOR_HISTORICAL": 104568,
      "CONVERSION_CHALLENGE": 42138,
      "EXPERT_CONTROL": 41468,
      "FROZEN_POOL": 105128,
      "MIXED_STRATEGIC_EXPERT": 146806,
      "STRATEGIC_DUAL": 84180
    },
    "checkpoint_seconds": 56.58457050041761,
    "checkpoint_sha256": "33F494B6BD93AB029EA3C2A7DDD416C276D69B6D0F6BD6393CD5D02F43857206",
    "curriculum": {
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "composition_counts": {
            "A+B+C": 124,
            "D0+A+B": 125,
            "D0+A+C": 124,
            "D0+B+C": 124,
            "D0+D0+A": 124,
            "D0+D0+B": 124,
            "D0+D0+C": 124
          },
          "episode_count": 869,
          "learner_seats": {
            "0": 218,
            "1": 216,
            "2": 218,
            "3": 217
          },
          "percentage_training": 0.1994476318359375,
          "sample_count": 104568
        },
        "CONVERSION_CHALLENGE": {
          "composition_counts": {
            "S_NEW+D0+A": 78,
            "S_NEW+D0+C": 77,
            "S_OLD+D0+B": 77
          },
          "episode_count": 232,
          "learner_seats": {
            "0": 57,
            "1": 57,
            "2": 59,
            "3": 59
          },
          "percentage_training": 0.08037185668945312,
          "sample_count": 42138
        },
        "EXPERT_CONTROL": {
          "composition_counts": {
            "QB_v3+HHE_v3+D0": 60,
            "SLD_v3+HHE_v3+D0": 60,
            "SLD_v3+QB_v3+D0": 60,
            "SLD_v3+QB_v3+HHE_v3": 61
          },
          "episode_count": 241,
          "learner_seats": {
            "0": 60,
            "1": 61,
            "2": 60,
            "3": 60
          },
          "percentage_training": 0.07909393310546875,
          "sample_count": 41468
        },
        "FROZEN_POOL": {
          "composition_counts": {
            "P0+P0+P0": 160,
            "P0+P1+P2": 159,
            "P1+P1+P1": 159,
            "P2+P2+P2": 159
          },
          "episode_count": 637,
          "learner_seats": {
            "0": 161,
            "1": 162,
            "2": 159,
            "3": 155
          },
          "percentage_training": 0.2005157470703125,
          "sample_count": 105128
        },
        "MIXED_STRATEGIC_EXPERT": {
          "composition_counts": {
            "S_NEW+QB_v3+HHE_v3": 177,
            "S_NEW+SLD_v3+HHE_v3": 89,
            "S_NEW+SLD_v3+QB_v3": 89,
            "S_OLD+QB_v3+HHE_v3": 89,
            "S_OLD+SLD_v3+HHE_v3": 177,
            "S_OLD+SLD_v3+QB_v3": 177
          },
          "episode_count": 798,
          "learner_seats": {
            "0": 200,
            "1": 199,
            "2": 197,
            "3": 202
          },
          "percentage_training": 0.2800102233886719,
          "sample_count": 146806
        },
        "STRATEGIC_DUAL": {
          "composition_counts": {
            "S_NEW+S_NEW+S_NEW": 83,
            "S_OLD+S_NEW+A": 83,
            "S_OLD+S_NEW+B": 82,
            "S_OLD+S_NEW+C": 82,
            "S_OLD+S_NEW+D0": 83,
            "S_OLD+S_OLD+S_OLD": 83
          },
          "episode_count": 496,
          "learner_seats": {
            "0": 123,
            "1": 123,
            "2": 125,
            "3": 125
          },
          "percentage_training": 0.16056060791015625,
          "sample_count": 84180
        }
      },
      "total_samples": 524288
    },
    "kind": "FORMAL",
    "milestones": 8,
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "anchor_temperature": 1.0,
      "normalization": "NONE",
      "other_coefficient": 0.1,
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_coefficient": 0.3,
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "run": "s4R",
    "samples": 524288,
    "telemetry": {
      "completed_games": 3269,
      "ppo_update_seconds": 1083.2334637014428,
      "reference_forward_seconds": 29.848881000070833,
      "role_samples": 53057,
      "rollout_seconds": 6236.412735899794
    },
    "updates": 256,
    "worker_active_seconds": null
  }
]
```
完整曲线：D:\spark\编程练习\波多黎各\runs\ppo_baseline\stage_f31_role_only_parent_anchor\windows\0001\update_curves.json；SHA256=C5978C738EFE3A10C7692245C5F9A9264706301A72B094793EFEFBB4A6376389；update数=2720。

## 预算、时间表、验证与失败证据
### budget.json
```json
{
  "decided_at": 1791640338.9738142,
  "decision": {
    "estimated_evaluation_seconds": 52683.15531320358,
    "estimated_train_seconds": 28101.530239105225,
    "safety_factor": 1.25,
    "scope": "FIXED_COMPLETE_EXPERIMENT_WITH_WINDOW_FEASIBILITY_GATE",
    "target_samples": 524288
  },
  "pilot_summary_sha256": "2BCFDAB47EF256CBC9608B1F7F8136D74130B1D14FEE2AB2E8DE6B4FD323700A",
  "protocol": "stage_f31_role_only_parent_anchor_v1",
  "status": "PASS"
}
```
### windows\0001\phase_schedule.json
```json
{
  "evaluation_dispatch_stop_at": 1791764100.0,
  "evaluation_finish_at": 1791765000.0,
  "g5_reserve_seconds": 9000.0,
  "independent_audit_finish_at": 1791777600.0,
  "manifest_hash": "EB4F12DF9E2490A3A691D5F7405DD46BB84F006410A34AABA1D71D5EBDDD52F0",
  "mechanism_statistics_reserve_seconds": 1800.0,
  "statistics_finish_at": 1791775800.0,
  "validation_finish_at": 1791774000.0,
  "validation_g1_sha256": "9FBB0217FD9C67B2721CAF96122E9AC8DA786EB4EA54A7C90051E4D8ED876A48",
  "window_hash": "D467DC73D2AFE5732F4ADBBA2612C0B5CEB898016BDB327FF2103504152411E0",
  "window_id": "0001"
}
```
### windows\0001\training_schedule.json
```json
{
  "budget_hash": "8BE5AFF16B54F9A2952A51D398FCC7ADE4F89855D8BDCB4DE88EC0403AD89320",
  "decided_at": 1791640341.4853637,
  "fits": true,
  "training_dispatch_stop_at": 1791698246.0558586,
  "training_finish_at": 1791699146.0558586,
  "window_hash": "D467DC73D2AFE5732F4ADBBA2612C0B5CEB898016BDB327FF2103504152411E0"
}
```
### engineering_started.json
```json
{
  "started_at": 1791625540.0237398,
  "authorization": "user F31 implementation; stop 2026-10-12T13:00:00+08:00",
  "model": "gpt-6.1-sol",
  "reasoning_effort": "xhigh"
}
```
### development_generation_notes.json
```json
{
  "engineering_started_at": 1791625540.0237398,
  "failures": [
    "generator crossed_ci boundary detection",
    "generator historical-path identifier substitution",
    "helper Python path setup"
  ],
  "g1_attempts": 0,
  "production_updates": 0,
  "status": "PREFLIGHT_NOT_STARTED"
}
```
### development_targeted_a1_stop.json
```json
{
  "at": 1791626208.2234309,
  "created_ticks": 134360995071869876,
  "g1_attempts": 0,
  "pid": 33628,
  "production_updates": 0,
  "reason": "KNOWN_STATIC_A1_ERRORS_REQUIRE_SOURCE_REPAIR"
}
```
### windows\0001\reviewed_source_commit.json
```json
{
  "branch": "codex/stage-f31-role-only-anchor",
  "local_commit": "6c0e1d2694d272578c5709a4fec4c2b257be301e",
  "preview_local_verification_sha256": "FE972E68FD457017F9B5CAC17270340D7A5CEC933D3354EAFF9D2F015F7C0ED8",
  "reviewed_paths": [
    "scripts/stage_f31.py",
    "scripts/train_stage_f31.py",
    "scripts/evaluate_stage_f31.py",
    "tests/training/test_stage_f31_weighting.py",
    "tests/training/test_stage_f31_training.py",
    "tests/training/test_stage_f31_evaluation.py",
    "tests/training/test_stage_f31_runtime.py",
    "configs/ppo_stage_f31.json",
    "configs/stage_f31_objective.json",
    "docs/stage-f31-role-only-anchor.md",
    "prompts/77_STAGE_F31_ROLE_ONLY_ANCHOR_PROMPT.md"
  ],
  "source_identity_hash": "AFA4F40DCF2F0FA71E95AA8284715F7DF90118A738C5229BC636493784EFF8D5"
}
```
### windows\0001\remote_backup_source.json
```json
{
  "attempts": [
    {
      "ended_at": 1791636957.134733,
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\windows\\0001\\push_source_1.log",
      "log_sha256": "6C73BFF9C23E38C276DBE29FBC5050C80312D5660C470349A367690D72E7BCFA",
      "started_at": 1791636954.5594513,
      "timed_out": false
    }
  ],
  "backup_status": "SYNCED",
  "branch": "codex/stage-f31-role-only-anchor",
  "command": [
    "git",
    "-c",
    "http.version=HTTP/1.1",
    "push",
    "-u",
    "origin",
    "codex/stage-f31-role-only-anchor"
  ],
  "local_commit": "6c0e1d2694d272578c5709a4fec4c2b257be301e",
  "recorded_at": 1791636957.1709828,
  "remote_verified_commit": "6c0e1d2694d272578c5709a4fec4c2b257be301e",
  "verification_method": "ordinary successful push and matching tracking ref"
}
```
### G1
```json
{
  "attempt_id": "33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A",
  "completed_at": "2026-10-10T12:30:31.329177+00:00",
  "results": [
    {
      "attempt_id": "33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "pytest",
        "--maxfail=1",
        "-p",
        "tests.training.f25_legacy_compat",
        "-p",
        "tests.training.f27_legacy_web_compat",
        "-q",
        "--basetemp",
        "runs/f27_f31_g1_pytest_tmp",
        "-o",
        "cache_dir=runs/f31_g1_pytest_cache"
      ],
      "ended_at": 1791635392.1638975,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "pytest",
        "--maxfail=1",
        "-p",
        "tests.training.f25_legacy_compat",
        "-p",
        "tests.training.f27_legacy_web_compat",
        "-q",
        "--basetemp",
        "runs/f27_f31_g1_pytest_tmp_w0001_557bd3fbfb4d4f3bb5135daaeeccdca8",
        "-o",
        "cache_dir=runs/f31_g1_pytest_cache"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g1_00_w0001_5ed8ef8c.log",
      "log_sha256": "FC612CC82E5356D86D39634AC581971826E93B34EA0BFED11065284EA630F548",
      "output_tail": "........................................................................ [  8%]\n........................................................................ [ 17%]\n........................................................................ [ 25%]\n........................................................................ [ 34%]\n........................................................................ [ 42%]\n........................................................................ [ 51%]\n........................................................................ [ 59%]\n........................................................................ [ 68%]\n........................................................................ [ 76%]\n........................................................................ [ 85%]\n........................................................................ [ 93%]\n.......................................................                  [100%]\n847 passed in 5630.43s (1:33:50)\n",
      "seconds": 5630.658914804459,
      "started_at": 1791629761.5049837,
      "window_id": "0001"
    },
    {
      "attempt_id": "33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "ruff",
        "check",
        "src",
        "tests",
        "scripts",
        "validation"
      ],
      "ended_at": 1791635392.5001807,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "ruff",
        "check",
        "src",
        "tests",
        "scripts",
        "validation"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g1_01_w0001_775b9bdc.log",
      "log_sha256": "82B3E6A6C090A57601D22943BD23FCA9218D1031DBE5A7B754092F9A156B4F18",
      "output_tail": "All checks passed!\n",
      "seconds": 0.31009554862976074,
      "started_at": 1791635392.190086,
      "window_id": "0001"
    },
    {
      "attempt_id": "33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "ruff",
        "format",
        "--check",
        "scripts/stage_f31.py",
        "scripts/train_stage_f31.py",
        "scripts/evaluate_stage_f31.py",
        "tests/training/test_stage_f31_training.py",
        "tests/training/test_stage_f31_evaluation.py",
        "tests/training/f25_legacy_compat.py",
        "tests/training/f27_legacy_web_compat.py",
        "tests/training/test_stage_f31_weighting.py",
        "tests/training/test_stage_f31_runtime.py",
        "scripts/training_process_safety.py",
        "scripts/training_runtime_safety.py",
        "scripts/training_window_safety.py",
        "tests/training/test_training_runtime_safety.py",
        "tests/training/test_training_window_safety.py"
      ],
      "ended_at": 1791635392.8114662,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "ruff",
        "format",
        "--check",
        "scripts/stage_f31.py",
        "scripts/train_stage_f31.py",
        "scripts/evaluate_stage_f31.py",
        "tests/training/test_stage_f31_training.py",
        "tests/training/test_stage_f31_evaluation.py",
        "tests/training/f25_legacy_compat.py",
        "tests/training/f27_legacy_web_compat.py",
        "tests/training/test_stage_f31_weighting.py",
        "tests/training/test_stage_f31_runtime.py",
        "scripts/training_process_safety.py",
        "scripts/training_runtime_safety.py",
        "scripts/training_window_safety.py",
        "tests/training/test_training_runtime_safety.py",
        "tests/training/test_training_window_safety.py"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g1_02_w0001_d91655c5.log",
      "log_sha256": "2AFB1C293434BC55D84B35D54454A0BF9AA84E41CDA426817A5C6693D432E37A",
      "output_tail": "14 files already formatted\n",
      "seconds": 0.28676319122314453,
      "started_at": 1791635392.5247037,
      "window_id": "0001"
    },
    {
      "attempt_id": "33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "mypy",
        "src",
        "--cache-dir",
        "runs/f31_g1_mypy_cache"
      ],
      "ended_at": 1791635412.8038259,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "mypy",
        "src",
        "--cache-dir",
        "runs/f31_g1_mypy_cache"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g1_03_w0001_60ec6f64.log",
      "log_sha256": "EBC452C04843A6E276FCBCB457BB24C28FD326FFD6DBABB8C368B2549602046E",
      "output_tail": "Success: no issues found in 71 source files\n",
      "seconds": 19.969958305358887,
      "started_at": 1791635392.833868,
      "window_id": "0001"
    },
    {
      "attempt_id": "33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "mypy",
        "scripts/stage_f31.py",
        "scripts/train_stage_f31.py",
        "scripts/evaluate_stage_f31.py",
        "scripts/training_runtime_safety.py",
        "scripts/training_process_safety.py",
        "scripts/training_window_safety.py",
        "--follow-imports=silent",
        "--cache-dir",
        "runs/f31_g1_mypy_cache"
      ],
      "ended_at": 1791635429.1980731,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "mypy",
        "scripts/stage_f31.py",
        "scripts/train_stage_f31.py",
        "scripts/evaluate_stage_f31.py",
        "scripts/training_runtime_safety.py",
        "scripts/training_process_safety.py",
        "scripts/training_window_safety.py",
        "--follow-imports=silent",
        "--cache-dir",
        "runs/f31_g1_mypy_cache"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g1_04_w0001_85ed73e9.log",
      "log_sha256": "90377C8FD97127580C93AC5740D596C9EBC9DB94DAFA6560EE11FE16B4460C62",
      "output_tail": "Success: no issues found in 6 source files\n",
      "seconds": 16.37212324142456,
      "started_at": 1791635412.8259509,
      "window_id": "0001"
    },
    {
      "attempt_id": "33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "compileall",
        "-q",
        "src",
        "scripts",
        "tests",
        "validation"
      ],
      "ended_at": 1791635429.5176618,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "compileall",
        "-q",
        "src",
        "scripts",
        "tests",
        "validation"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g1_05_w0001_5ee4df13.log",
      "log_sha256": "E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855",
      "output_tail": "",
      "seconds": 0.2921562194824219,
      "started_at": 1791635429.2255065,
      "window_id": "0001"
    },
    {
      "attempt_id": "33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "scripts/play_random_games.py",
        "--games",
        "10",
        "--seed",
        "0"
      ],
      "ended_at": 1791635430.1206837,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "scripts/play_random_games.py",
        "--games",
        "10",
        "--seed",
        "0"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g1_06_w0001_05fc5b3f.log",
      "log_sha256": "98B289718609A1ED2619AA30F2E7A48BBEEB09469B8C163028060B9CF328A9EF",
      "output_tail": "random games=10 seed=0 decisions=2570 status=PASS\n",
      "seconds": 0.5809435844421387,
      "started_at": 1791635429.5397406,
      "window_id": "0001"
    },
    {
      "attempt_id": "33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "scripts/validate_cross_process_replay.py",
        "--games",
        "2",
        "--seed",
        "0"
      ],
      "ended_at": 1791635431.3103223,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "scripts/validate_cross_process_replay.py",
        "--games",
        "2",
        "--seed",
        "0"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g1_07_w0001_822d95da.log",
      "log_sha256": "C6237684F7B6C20F8D470A59DB72531F2977578577FFE1704959255D8EE509ED",
      "output_tail": "cross-process replay games=2 seed=0 configurations=4 (random+explicit Governor) decisions=1095 digest=sha256 status=PASS\n",
      "seconds": 1.1641883850097656,
      "started_at": 1791635430.1461346,
      "window_id": "0001"
    }
  ],
  "source": {
    "files": {
      "AGENTS.md": "7D36B4596BC3990CB5C026B4A452FDBC6CB0C056671E0E40A15A7E8BAB26973F",
      "configs/ppo_stage_c.json": "A5003F1A2C493C092EA424DFF423B423A3FCA77CB6280DEFB0391EA239984437",
      "configs/ppo_stage_f25_L.json": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
      "configs/ppo_stage_f25_R.json": "D8E4477883C4DB3C77AE5BA8246DEC5D30FCE5F8F47C4079A112BC666C896D12",
      "configs/ppo_stage_f27.json": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
      "configs/ppo_stage_f28.json": "D8DB4F06E0408A6258904F06E3F8FB1A9DFDB15F89BBC39A37BB201C9D86600E",
      "configs/ppo_stage_f30.json": "D8DB4F06E0408A6258904F06E3F8FB1A9DFDB15F89BBC39A37BB201C9D86600E",
      "configs/ppo_stage_f31.json": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
      "configs/ppo_stage_f4_targeted_mixed_table.json": "9E4C1FF1AEBA5CE5AA6144DDE1ABA7D97E042E02465158072CFE426BD703DB7D",
      "configs/stage_f28_objective.json": "32A9AA939E4A03DDD6190B4035D401F09532E06820A5F9256B22737772E7486E",
      "configs/stage_f30_objective.json": "0634ED6A9757C4EBA3CB8886DDB07613324A87DBF53B7F6777F903D4D599C2A5",
      "configs/stage_f31_objective.json": "77A403DFE402C9C1FE7B5E0DF1579C3BC570F7AF29F1BF340D655A1C5CCB8195",
      "docs/stage-f25-pool-lr-retention.md": "FCD7040B933549A8AF0A80A1DEB4C0B43E52865D960A9378FC5BEAABA1AC96FA",
      "docs/stage-f26-targeted-retention.md": "0BE56211BA3DA2016C3DF60638A6089D8A93AE3210D4A5EBF803B57145A7979F",
      "docs/stage-f27-pool-ratio-retention.md": "8AF03E318FA1A006203B5E1A22BC23D74BF5291066F3916B630B97222B26FAD9",
      "docs/stage-f28-parent-policy-anchor.md": "283CB1095D938FAB0518730E7AD9AEF3214016B05B7B73DEBCF29391B6A13A56",
      "docs/stage-f29-frozen-retention-diagnostics.md": "1498126BDA9EF17A7DE27FE70F145774B7CEF5319AF467E990D0A8CF29E5015D",
      "docs/stage-f30-role-weighted-parent-anchor.md": "C9E02BCC0A962F2401234AF64E9ED5C3EFF74BDE5F04C2A38D7B021368D53732",
      "docs/stage-f30r-runtime-safe-anchor.md": "7DF3B74AD72E16A29DFE41D377FE4A3AB7B94E1A1193908E04B0AA4778808FFE",
      "docs/stage-f31-role-only-anchor.md": "BAC6267894F8D4D0FB9F03367E14218BEB204019C64D6AFF32F50979F2B6577C",
      "docs/training-standard.md": "AA0B646D5B4B27C4FD4FA36DB5D97BFD5C966178BB3ACE33F7F086A5F8C26B25",
      "prompts/62_STAGE_F26_TARGETED_RETENTION_PROMPT.md": "5069E9C361FA5DAB0C9290869285E73E78D2B361105207ADA872F50EA5689789",
      "prompts/64_STAGE_F27_RESUMABLE_POOL_RATIO_RETENTION_PROMPT.md": "DF198AEAF31A00E7728924B48D076EFC6A23F35AA5BC68CE8B96BC552D3B09EF",
      "prompts/65_STAGE_F27_WINDOW2_OVERNIGHT_RESUME_PROMPT.md": "0ADAF069A6D1DE8A5A5DEEAF435F0382CAF60A9F914CA62DC09D5F3578F3ECA8",
      "prompts/66_STAGE_F28_PARENT_POLICY_ANCHOR_PROMPT.md": "AC4D1E56B0603EFDD25283C962B0835618E41118293C94B7764FD8FFD8853203",
      "prompts/67_STAGE_F28_WINDOW2_NOON_RESUME_PROMPT.md": "DA6307D7815E65192B13E15AF85355A897D055459E3E94B356C71A87E9C2E6CC",
      "prompts/68_STAGE_F29_FROZEN_RETENTION_DIAGNOSTICS_PROMPT.md": "5D5DDF5B104147D454663AD241C88963A02360776DD7D646CE81463AA4DEFD58",
      "prompts/69_STAGE_F30_ROLE_WEIGHTED_ANCHOR_LONG_RUN_PROMPT.md": "2353D62D3CBC232AE399984C3A168A65135CC014CEDED41CBCA7D766CD129259",
      "prompts/71_STAGE_F30R_RUNTIME_SAFE_NIGHT_RESTART_PROMPT.md": "D11901B7CC86F5D5B461F48D7295DCFB3D50E5374DFD4FA7B864D1D8BC28DFDA",
      "prompts/73_STAGE_F30R_WINDOW2_LONG_PATH_FIXED_RESUME_PROMPT.md": "30F542DC8DAB382773CEA05F701FC9C7192BAE8235A20EF761DA4D3E6E62FE54",
      "prompts/74_F30R_VALIDATION_PROCESS_SCOPE_REPAIR_PROMPT.md": "9838C1B3E5134F9886908A8AC5E59572870DC623C64081BC504F3D7E9ED7F95E",
      "prompts/75_STAGE_F30R_WINDOW3_PROCESS_SCOPE_FIXED_NIGHT_PROMPT.md": "76FC04BE7CA22167692C47F13F263CD4009AB75E2F921FA69EA31349B9D98613",
      "prompts/77_STAGE_F31_ROLE_ONLY_ANCHOR_PROMPT.md": "72F2CF240A5EA23C474E3384E1217040D4CA4012A56340DE7EC3EF2A2DA3FC41",
      "pyproject.toml": "D40BCBC0B15826AC67F295A8F01EB9569C78DCA3931D1B1DFE20443F10D0B7BB",
      "scripts/__init__.py": "DD0DC30964312E1A9C7FC324867AA31B55BE2DAB1EC6957D8CB08F518F9FE0E8",
      "scripts/analyze_stage_f3.py": "87F7F15F1B87B8A2C6B3A9CCC1A45596998F13AAA663E795EA9A78A7233A12B2",
      "scripts/benchmark_env.py": "7DF53F3335FA12BEE7F6A15F40E3B3562A143920FF81B6BF675A83F0EA7BBFA0",
      "scripts/benchmark_expert_strength_stage_f.py": "D13C73020124A1BA33201BE90D948F87812AE9D2099FBC7C0B15110F96E300A4",
      "scripts/benchmark_rl_env.py": "A2419C4E7FE3713869B67CAE3DD3036112C38DB24642C62A5A0DA31869F6FE62",
      "scripts/benchmark_stage_f7_1.py": "4E705D6CFA872A5F3B1AF7DAC97C749A50E58FE7AFC3D5F4493090898E412E66",
      "scripts/collect_stage_f3_p04_supplement.py": "4A9AC249D285E687399620A2828CB554876CA1D1AF877C0477B3C7510B4600C0",
      "scripts/complete_stage_f21_holdout.py": "27B988058065880DE5F96875D2B5CCB39980F6734D06CFD916E5EBB59E06D5AD",
      "scripts/complete_stage_f_gate.py": "28C781D86BBE68F768A631A66F6612E49EAE8EB508E93DA7AB7C5C126A79A4C0",
      "scripts/diagnose_stage_f15.py": "A5DEF192BEC12C76A4C21A491F74390F3898B264275B7E3586DEF68D48692A09",
      "scripts/diagnose_stage_f16.py": "1230C4E977A20113F4619566305B46FE843E8F894E9C8E15D4AFF2765ECD882A",
      "scripts/diagnose_stage_f17.py": "D0455F8AFFC8BD74D7DE11EF922DBCC69294540D4C9FBD72575856377E97F1A3",
      "scripts/diagnose_stage_f18.py": "00018EABC2498269C470EEB3B078AA747C56456BBA73ACF1576E5841E5D4FD79",
      "scripts/diagnose_stage_f19.py": "F08DC9CB11FE8493A43199E9B0983E5456C45F624F1F5D54ACF169D9A34761FB",
      "scripts/diagnose_stage_f29.py": "26796C3DF2CAFAB2999E313FA222AB27163332563C7AB19C4DCCAF03764BD28A",
      "scripts/diagnose_stage_f4_coverage.py": "A8F6B91A7F189D9AADC0FCDE549332471B7579876AF77E06A803C3EBAA709DDF",
      "scripts/diagnose_stage_f4_fixed_prefix.py": "C0DA5E50D153521492BC46D8A0DB27AF1E4628F78DFB78DFDE92C40C377965C3",
      "scripts/dry_run_stage_e3_protocol.py": "D1F278B0D1C6330C29DAD59727B463CEB1EA0AAE4FE40A2F7346DC2F77AB1868",
      "scripts/dry_run_stage_f1.py": "987A1C7F0A32DE43A67E452C6ACADA5D5FC7D9213508DC16A15A1F6C22AC1030",
      "scripts/evaluate_checkpoint.py": "6EFCA00D0C4ED00C3CB4D9D2400826698BEC81B91205A3D0571A2640F9D3D0BE",
      "scripts/evaluate_expert_bots.py": "B6DA746F32401DC9E87DE977D17D05A943EFBC9431D2659D4D1C0A50FE656F00",
      "scripts/evaluate_expert_bots_v2.py": "FBD427AA86121EFAEC574BBF64A940ACA3A609BD7680D526864CD321C56D20DB",
      "scripts/evaluate_expert_bots_v3.py": "AC11307A3C6CBF4CB27931BEAF15E85C0024C6963229DB9A258966F1756967D4",
      "scripts/evaluate_stage_c.py": "DBE9415D201D9EA61B624BC0808F595A1211F1BAAB654AEED0334F349D683C87",
      "scripts/evaluate_stage_c5.py": "BFAF95EFE7A5B54755568454A30FB02A70E60ED28C73E635E05A6686090FF3B6",
      "scripts/evaluate_stage_c_holdout.py": "41F8520A61E3806A3FB0E7D556A2C0FEE8FFB768CE2E8BB3DF3FF4F4B13D9022",
      "scripts/evaluate_stage_d.py": "F4269F13F1C6CC51F09A46F79073474B49521EBBAC566E09807753D27E89EC50",
      "scripts/evaluate_stage_e.py": "2FC6D8412369CBA3019FC0723E97DABC94E50CDAB62A14839D30C38B3576864C",
      "scripts/evaluate_stage_e1.py": "EE6FB77711B811CB543CAF939FA13823FAC242D2348BE50DE0CAD1135DB4264B",
      "scripts/evaluate_stage_e2.py": "20712FDED95446471CFFA7A7684418B9A1CF0A8E55F6FD88EE088A7AC4B29071",
      "scripts/evaluate_stage_e_gate.py": "1BCA90246CCDDD377EFE5FE925A8D98AE9A9A6FE9C382D3512C9E95DA38FFDCF",
      "scripts/evaluate_stage_e_tournament.py": "7BA603D8D5490BD7B3781E5C18D5D92C71811E5BF8B155AC5C45851506268721",
      "scripts/evaluate_stage_f.py": "5DD3227ACB4B00A4A6ADA12AF7CBD3498DD44131ACBDEAFA3224451AAE16412E",
      "scripts/evaluate_stage_f11.py": "F8333098FCFAED5C0A3E294C7CD01CC3B793AB0FE8C8358B7F154A7556F9FB9A",
      "scripts/evaluate_stage_f14.py": "27BBF850DC2F01D7DC2103E48AE7F607FE92A833DAB782DD8178B93BCFF97D43",
      "scripts/evaluate_stage_f2.py": "02346F9E8AF32B4ED6A2463E9B7AB77940CA13AC2AA32C6B08900D8650907E28",
      "scripts/evaluate_stage_f20.py": "2937217169F699C56DE0EFB13DBC4C566DDA8A33A227DD3FFAF0A0FC4B2C788F",
      "scripts/evaluate_stage_f21.py": "ACEC0C398551A6A94FDC9C19AB29A032FB7F985C03C9C2B2B44AA2A76FF3A69E",
      "scripts/evaluate_stage_f22.py": "7EBC25688F6E6C0AF02A05C01D1586F166D5071D11805A613F8F859DFC614C40",
      "scripts/evaluate_stage_f23.py": "4E147859F49C0E0861AE7CD4F30993B3808054180753A8A699881EB2FB5F1477",
      "scripts/evaluate_stage_f24.py": "EAAD133B0AE82076838B80E0C828970AC395454DBC1077106A4D52FDB7F82D81",
      "scripts/evaluate_stage_f25.py": "6A2E5E893F546B2C637B2DE2CC81DEE35D1E1875DA974287C47753BB8E941B14",
      "scripts/evaluate_stage_f26.py": "8B3BA3716D6E63212049A2C416CEA90F945482FB78D926B77F240A83DD698657",
      "scripts/evaluate_stage_f27.py": "607904194B3D1EC3B7B5EAF017F3CC9A4158592D6040820934E75129D018FD00",
      "scripts/evaluate_stage_f28.py": "913627F296764B04E84B7137DB472DD0BCB89B308045FB04A4EEE3F9E95613C7",
      "scripts/evaluate_stage_f30.py": "EFA53DD9E322AE592796600229A21CC161661D1A3430F807EB6FB4A8D1788523",
      "scripts/evaluate_stage_f30r.py": "DFEFA8A1B7514F39354C408370E0362F2E3AF15F3ABF00AD4FD0C3A64B50245C",
      "scripts/evaluate_stage_f31.py": "F58CBBEBAAB6AC25B2C89AA8E5B9ADC6D61B1C56C5BB590578C487D1264D2050",
      "scripts/evaluate_stage_f4.py": "6D07432E4AB4495FC781F14F8E4FED44E86EA71D62894C57EF925405754CA623",
      "scripts/export_expert_battles.py": "42CCCB18790630C8AB5746DEF5C7A3759A9FE9810D953D22572D7370650B7329",
      "scripts/export_expert_bots_v3.py": "DE6C420B1E463E64A04E4C5273736B7AF8544D822A2E025AD35D87ABF1F92982",
      "scripts/export_game_report.py": "657D1BAEFABC030F572FE0E9F3DE59801A457362966F3826A7B89E53D43FA1F9",
      "scripts/export_stage_e2_reports.py": "FC0C174ACABCD2F67B8A1D6C4E8060C1A3DD89C9886938D39B5DF12950063930",
      "scripts/finalize_stage_e2.py": "081183763DBEB50BEB22A4EF36423265AF47EB920DC5CA0528067B03FB8B1C4B",
      "scripts/generate_stage_f4_battle_reports.py": "4BF8B750287BD8F32C8B4F5F1A7F37C77444874B992FDA27648725BEF7C6B99B",
      "scripts/play_random_games.py": "CDB7B9F1EBDF25EF823E46689E0D3D05E5FF3855A5ACDADF497043B231FDF944",
      "scripts/prepare_stage_f_promotion.py": "B98478C7280375B623616703504C579EB9E63CCECFE3F4ECC02FB3AD4D70B27D",
      "scripts/promote_stage_e.py": "E53CCFE059F9ED6DB6DE87491B77AFA86FEDB4A502ACB7BDD662E4C6BCB745EE",
      "scripts/resume_stage_d.py": "EDEC62898DB75E91A9862C3811B088A1E3C611EAF87B20974B0D573659A6E596",
      "scripts/resume_stage_e.py": "666FBA5DBBFAFE6FABC5F5703C7181782956983497E50C7A4D9A2EBDF0ACE0C1",
      "scripts/resume_stage_e1.py": "B5925CA8FEBE70A9D438352A30845159A03115A559FE8E65E6027E78F44AF71C",
      "scripts/run_stage_f12_diagnostics.py": "0826444D904ACC5D3D930B6DEABFA51B6EAFC1C889AAFD83553B097A3163484E",
      "scripts/run_stage_f13_full_design.py": "BBD4109CBD7136327EF95662741D83AA62832D1F5D87ADF82302CFA41EF3A7C9",
      "scripts/run_stage_f1_track_a.py": "B51AEEBC151F0D989EDDC2954AEC4D0A68F527DC5F5BE76EB99BBBD8CDA976A3",
      "scripts/run_stage_f3_diagnostics.py": "CA20004F9149AD81E1E2B832FB20F3F68395D91328F2CC3A017E1585D770D789",
      "scripts/run_stage_f5_diagnostics.py": "5E49CC45435ADAA9AB4D73CA9F33C1BEE1692F7FF642B66ADD4D0D16FF3992C2",
      "scripts/run_stage_f6_probes.py": "E47BAFB2F7DAB9D8FBC691CB690E73CA809F88D7E0885FDF7248DE5C7BADF0AE",
      "scripts/select_stage_e1_best.py": "1A827EADB77E6367896CA3FD1B9828D7323670B2FC906C826AF2FCF54EC96D78",
      "scripts/select_stage_f2_best.py": "6512B704B1ED9550C827536735BBBC2FB4BCA3F2D159F0F7EBD1637E953E11C9",
      "scripts/stage_f20.py": "405E2346D773AEAAB2AA9486703FFBA23DEE6DFFFA40A286CA265739080C14BE",
      "scripts/stage_f21.py": "AAB51590F2F4BD561A545657FB50579FD2C04608890315EB229543A2CF47B570",
      "scripts/stage_f24.py": "57DFFD7D1F8E4AAFCD8AF6F5BE9053C2284A8ABFBEBE0EA317D319C009C0D474",
      "scripts/stage_f25.py": "D8545D08556EEB5AAC0C3011B8F71620F0307071B2D40AEDB394D1EE74C2E590",
      "scripts/stage_f26.py": "BB1BE8C2173C636586FE8B64050B9931A7A50EEA7B80485DDAA7BC81943D4D30",
      "scripts/stage_f27.py": "6FF8B7502DBA86A6A8CD621530756E3A65A8DBF36BF35D9D7EC01C26218702FB",
      "scripts/stage_f28.py": "89469A4504FCDD5F0AC174C5A940833EF157DD49CAD72B2C6D7D138A47DFFEFC",
      "scripts/stage_f29.py": "48833DF89F12712327740A9EC46E3A3453DF5574064D38AB6B6D1DD560D69AB7",
      "scripts/stage_f30.py": "E194A464F6A776990FC7F780E037E1A918614947AE82120D556C162EC6083A8A",
      "scripts/stage_f30r.py": "EC2B726BA92F581D66FA80E19FCBB8A2E27AE628065A58E9F37F225A608F235A",
      "scripts/stage_f31.py": "F68D3E3CF02E41AB668D1A66E97230E1729A7379ACA08F3CE40C04CFD4E1230F",
      "scripts/summarize_stage_f18_evidence.py": "07BFBD47A0FCF75FF1487384ACF67F6962DE214B3119F096E154E0ACB7E00EF6",
      "scripts/train_ppo.py": "FC947EB75F8595C5BD6D416B623B83D56C9021218C43F355962893A665CF8DD8",
      "scripts/train_stage_d.py": "0764047F6068943F2CCE98E2EFEC63C918328554DB13BCFB2C3C20BD81878B18",
      "scripts/train_stage_e.py": "8F510AF860DD8F49F7CB9CEE57DBE3F16F79284375C3071A408AFCECAB4A38D5",
      "scripts/train_stage_e1.py": "EAB5F6B3C56AEC51D8F3B026EC53322D7D05589760CF52AB8950470D787D70CB",
      "scripts/train_stage_f.py": "6D9F98B3173FF731B6DBFD7A9CC6FD9F5199511882150391DFC18FC96ACA83BC",
      "scripts/train_stage_f11.py": "C78FA49FCD13D4642C893BA9DB0C68069C644B369201D90E1ACF34B10A72B8E2",
      "scripts/train_stage_f14.py": "5B8DF0EA4E04914E81DCC8B172211A45B84D626AD0A31E7D7036F7A2062D3953",
      "scripts/train_stage_f2.py": "E40ADD6BCAFCAAA7270D0B6A7DA665F70DE34C4E99534A458018E765BC247900",
      "scripts/train_stage_f20.py": "B68CFEC2184629CA78DCA4B5792E2E961B1C511BF1429AFB278DC709A23DD6E8",
      "scripts/train_stage_f21.py": "B7A7D768162DBA0DA0D61B78CD5B2F145214C113BF9BCA6647F1E1B99E057FE7",
      "scripts/train_stage_f24.py": "ABF9B7800639D0795CBC358A496F76DC08D92277A4CD50DE0765AB3CFC8BDAC7",
      "scripts/train_stage_f25.py": "F39C38B611E72196EDA4169DDE6C996088BCEC5EAF60680526B6E3DF2416B9DB",
      "scripts/train_stage_f27.py": "66ADB57C749F0F2EFD69B844842C884BF0A48B8C184017171C9994163931C789",
      "scripts/train_stage_f28.py": "2AF66758E36D715A6ED00AEEF013A5522E27C5B873125118D3C901A6B2383B55",
      "scripts/train_stage_f30.py": "551238D559924649CFFFC4C836F265151A265D0A4D81749046CAC2E04686F592",
      "scripts/train_stage_f30r.py": "FCA5E39766B8BD4864C63534E165864F71024696E83C76C463A9D44F56E64AF8",
      "scripts/train_stage_f31.py": "B8056ACCA25A9F02EEBA8B0ECDE4762617B47EAA489989F6286D1D743D198A07",
      "scripts/train_stage_f4.py": "D084199E27BE9544ECDAD9D88C369A4282B6FD4F01060B9A0A8C148EBC388287",
      "scripts/train_stage_f7.py": "BC227CA5805A48A2CEE2C10D8344069FAA9A42553A9C46FB457C47A4C3B83500",
      "scripts/training_process_safety.py": "1043E11260D1804168FB7D86AD042CEE8C038BC17462457CCF96DCAB47CDA49C",
      "scripts/training_runtime_safety.py": "AE33998E607CEB4EEF382740CA0626184221C8E024743A5A9DF2D43ADDED323D",
      "scripts/training_window_safety.py": "5FFB557BA56E4436E106341257207840B535D7DE20656490F74302E1EE61D69F",
      "scripts/validate_cross_process_replay.py": "7B5324381F438919BBCEC2B41DB97C924E0CFA93794505A1AAAB8BC2EB16236C",
      "scripts/validate_expert_bots.py": "E7DFCB7254545600F6E056061E9B2D39AC8C3A85E7500A4EC91802CEF6E50B41",
      "scripts/validate_expert_bots_v3.py": "06B20B281E4FB3EB32C7C88B7090B528179D13BBA2F7DAF664B5F278E7E87CFE",
      "scripts/validate_replays.py": "85383801022902F9E1076BA0C23CF019FF1E21AFB40D01DE75F5064A6884E21F",
      "scripts/validate_stage_d_recovery.py": "3923338444FFE73BC837AACFACE17DF542097EDB4F764FB2567FE72740DAB7D4",
      "scripts/validate_stage_e1_determinism.py": "84F0BD14FB2D2B8F51DFA2D172EB8188248F04E509DB6CF4C7765CB1D86EB640",
      "scripts/validate_stage_e1_recovery.py": "6A188CB9007C5B67315AEA76827E0C1601937095B0E226FBF379244C49FD6FEE",
      "scripts/validate_stage_e2.py": "D1288AA1BA84B968B5BF511835EBBF35E218066F6653928059DF7293C6EF9611",
      "scripts/validate_stage_e_recovery.py": "4AAD691ACE6AC472975130515754656E734A06E6DA14E33D2374247405A555A4",
      "scripts/validate_stage_f2_recovery.py": "989807BFC2AE6EB3DF7C9008A51A66DA632C1C29B4EB1008A3B6F9C8F4E5DEBA",
      "scripts/validate_stage_f4_recovery.py": "CAA7C758F67008BDFEF8BBB01F400E3788B5D99B7724E3ABEED1DBB0CC33DAD9",
      "scripts/validate_stage_f5.py": "4621913EB59259A32AAE80B8BD0D07C33EF1A1B22B6B1048BE3B328043F67CE8",
      "scripts/validate_stage_f6.py": "27730ED6DD2A094609B6A1AB81D88DB784196FE99CF1852E66AF2C4CC1270D15",
      "scripts/validate_stage_f7_preflight.py": "47B0F755E0DE5F66244577D70301C6B5E4786BF5A9859ED31A9BD1F30ABE03BE",
      "scripts/validate_stage_f_recovery.py": "2CE4F95E5E906E6C6E97A2E628A93A05AF392460883CEFDBC922991512AF634A",
      "src/puerto_rico/__init__.py": "B317C7640506DDA46CDA8BCB68B4435A514CAF999C8C2AF2772C4E47417CAD4B",
      "src/puerto_rico/bots/__init__.py": "F0DDC6E54829A5DC6F537E653AFEA70D2944C874F11869DC008C4AE390D8E393",
      "src/puerto_rico/bots/base.py": "A5C6A81BF17BC3AA0BBE64A245DA8AC40E954A792DFFE9FBC83972AA8E89F345",
      "src/puerto_rico/bots/cross_round_planning.py": "578761229BAF5011F03071D411D6C0236738D8A19ABC9E858D38AC4A0FECDBA1",
      "src/puerto_rico/bots/expert_bots.py": "09109E7149A0DCC9B5F561724DB3D76DF9044406A7B7E57A2FB2E4882A909AAD",
      "src/puerto_rico/bots/expert_tactics.py": "21434051985B4BDAF840C06D99128CCC88595A82F1B2854451D0DE27DFFE6C61",
      "src/puerto_rico/bots/heuristic_bot.py": "4F863D4E6937291B0187D627F2493041121FD333CDC94A1EE75612FCD3421FAC",
      "src/puerto_rico/bots/random_bot.py": "40B9D1650A786D02D4221D16BC679C45FFCE22A46664A902CDBCECB99B7927BE",
      "src/puerto_rico/bots/strategic_heuristic_bot.py": "CEE4F900FFB248E7F20EEDED36145E71E2107684D3BC567635ADEA10ACC29ACC",
      "src/puerto_rico/core/__init__.py": "235E4A81C6AE9FE328C5ECBF7EA579A648195E1BEA0359FB681EECF6683AEDAF",
      "src/puerto_rico/core/actions.py": "31BC212B9BDC65DAD09ED99CC0AA25F27504CEA521E3DF92B18D8140D1D6E90F",
      "src/puerto_rico/core/catalog.py": "E93ED690CD3A9E91EF59A057761141CB21C05E6DFEA1FC189655544369F1808A",
      "src/puerto_rico/core/decisions.py": "9D70FD244C8BEEF1C019E490BA512CB7F89782B66E132E14933FABCF8F44C3F8",
      "src/puerto_rico/core/engine.py": "6412C58A714F2A1BC481C1CE6CFC9CC5FF157A442CD339F99382859BD4E309E1",
      "src/puerto_rico/core/enums.py": "BF14A4BD1DAB26C6C49CB5E4C5F49512912CE3EE692D284B985227DFC1FB37CB",
      "src/puerto_rico/core/errors.py": "FBFC53712D71DB8B68C1C99AFCF07D204A9D0E91DC3AB4C49F46F6271118F5EB",
      "src/puerto_rico/core/events.py": "7EFBDE1FCA3914094E720578961A7F769C6868D9B0030AEBAEB1EF6FE1BEE118",
      "src/puerto_rico/core/model.py": "77D3348489F8424DAEBC0730E7EB0597C0C74543A11C793F9AE428B374EF817D",
      "src/puerto_rico/core/replay.py": "760137893EC6FA4FBC544BD77F8B34353A0BBB35CBA288DE3F245B69337730BB",
      "src/puerto_rico/core/scoring.py": "D328EA70791FAD3BFD2091BFE46A94C6FD79B614E007E0F0FD90E237C0670A59",
      "src/puerto_rico/core/visibility.py": "B1FC1CB5807C3AC6BF141F59374EF50D1A1D9E95F62655FA2C1CCD1BC92E68D0",
      "src/puerto_rico/rl/__init__.py": "3D1EDC2B7247BFDF31244D2251560A9A20728FE6EE564F30029C7DE71A5CCFAB",
      "src/puerto_rico/rl/action_codec.py": "AFDCA16D2A27582CFA0D41A242EAAEFC11A8C6588CC9D67FA6CEF51892BD0F9D",
      "src/puerto_rico/rl/battle_report.py": "7A8AA85E5E0C7EF93DF2A2A01363DE70B5F2427243C4B7D80C94050BE0BEE4EC",
      "src/puerto_rico/rl/compact_observation_contract.py": "2ADC56B7316B65AAC4267F069964B053911A18CE75AC23DE971F038EAD8964C9",
      "src/puerto_rico/rl/crossplay.py": "34E4654E5598302AFD3BFDEF2133B1A259A737483C1AE2760AEE24ADBE4AB5F3",
      "src/puerto_rico/rl/env.py": "8C6D54FB75192FA170BA2E13F7E9362669A5C226E1642BE334CACAB497B1EC00",
      "src/puerto_rico/rl/expert_strength.py": "E11751CF90D54EA758EB88E4EA2F55A68F8A5DD376DD6D6A32A8B80818B2ABAA",
      "src/puerto_rico/rl/expert_v2.py": "B7814647E209B18256751A491E7E82A8BCE7E8C8DFF662D1A82AEE1D82BC5540",
      "src/puerto_rico/rl/expert_v3.py": "F293D5BE40233DECF50AECE483F845953B9ADEC1D9CDC97EF0317E45384D6B2B",
      "src/puerto_rico/rl/expert_v4.py": "CDD1D058E917924F6B93720F0315E56A611171FD09640A0C26C55FBBE8049484",
      "src/puerto_rico/rl/observation.py": "44BF575C652E74A69FC22E0733F104E376750F184AC1FCE12F1AE0ECC3A938AA",
      "src/puerto_rico/rl/observation_v3_candidate.py": "9BF716BC50C20B6ACE9AD7ED4F57A9476A5208E534B6A4DDE4352EB01C3F35DE",
      "src/puerto_rico/rl/observation_v3_prototype.py": "9555FF0223431292E008C5024650472D02D0F1BF37F5B069D68EF518608B7D31",
      "src/puerto_rico/rl/ppo.py": "5D54EA9288E4DE0829209DB6180EC8642A1AAFF9D248EA974394C70FECC2FA02",
      "src/puerto_rico/rl/ppo_runner.py": "E7BDBCFD9FA9A6E842536E31D750F1B52B915E1605559C903F16F9D57650B9CC",
      "src/puerto_rico/rl/rewards.py": "64E11A21503C77C60CA7E5EEF99AF1A9F780012341C2C8D560CEA18024398134",
      "src/puerto_rico/rl/stage_d.py": "32F94F47ECF6B15F3419BFBA314D3EA247ED98F241BBF2EA22C5E7E42D80EC93",
      "src/puerto_rico/rl/stage_e.py": "838BAA4A336CF07B5173C3FC97651827D1AB9C6CF19C35916B21771A9E498211",
      "src/puerto_rico/rl/stage_e1.py": "1C7B8ACF80D95C05F002F0D5C277CC516A5633FA60FE1FE4D50C4AAB672BD786",
      "src/puerto_rico/rl/stage_e2.py": "542425998809A5AA35A96475BA01EFD2E2B631C60A496B1EA003841D43A7EB91",
      "src/puerto_rico/rl/stage_e3_protocol.py": "10DA3AFBB93CC40577FF8BB6CBD63D968FB095F9569F8262F2C11469C0B25BB5",
      "src/puerto_rico/rl/stage_f.py": "C70CC3F53E71173004E4BB5066EDC87D625485E250A44A55A9334AD8B3C027D8",
      "src/puerto_rico/rl/stage_f1.py": "D9F91FBFEAFF64DEF4790FD3F24B11016CE9B1B29FED70101D71B2A405F04B9E",
      "src/puerto_rico/rl/stage_f10.py": "CDC6965CFA78B4BD64D8F22C5733A6400A0E12E0D62518E836A8CD08A58FA8B3",
      "src/puerto_rico/rl/stage_f11.py": "3711304C725A2B95616AF047A996982E119E45CAC44257700FAD7EAC7D4FDD78",
      "src/puerto_rico/rl/stage_f11_eval.py": "730FE6FAB82107D854310CC38F44350967BB005C8ED720AA7B1A6F22D1546F5A",
      "src/puerto_rico/rl/stage_f12.py": "FDF63C29A236ED347A8CE4FE63F66A44281A08C549ADB500607C6F5C72E060BC",
      "src/puerto_rico/rl/stage_f13.py": "CDEEFD96E3AF29520BD607D3A7C3B94124BA6F78770CFC218F3946971E2703B0",
      "src/puerto_rico/rl/stage_f14.py": "EE374CB6A9261A642E4F91367E2EF3375C5A610C0BE5C8111810EA1D024BF21D",
      "src/puerto_rico/rl/stage_f1_benchmark.py": "BF1711CE7A017844EE0C3CF74023A87753E4F4CD8655B1D2079B1AB2ED1CCD63",
      "src/puerto_rico/rl/stage_f1_scenarios.py": "D5F54874482DB2F4460EBF81DB6E12F45E2529DAA983AF1BCE483AF05C28A251",
      "src/puerto_rico/rl/stage_f2.py": "470B9C7A0E063C324E38E5612F7320438373CA69214D6D7A27913584AC87C0EE",
      "src/puerto_rico/rl/stage_f2_eval.py": "1173BB7ED8A57EB8E1EC0DE114C212AFA157215DB56648C5AC17C678E50A8941",
      "src/puerto_rico/rl/stage_f3.py": "08489B64FBCBAEBC166FED41BFD113E3CE9F7295EBDEA736A7CE8A260A84A3BC",
      "src/puerto_rico/rl/stage_f4.py": "6278C72D3E46372CBE65F67E0E292C38F736149DF41F5B3D1CE6DAA63415AE11",
      "src/puerto_rico/rl/stage_f4_eval.py": "58DCA1BC2B4E88AAE2CB82874887E5FD6A79E7028DA7A1DBB306BEECE678492F",
      "src/puerto_rico/rl/stage_f5.py": "102E0A3B45235C9D5EFF2B0D7AB0826AE4309165AD07444B73BD4DB184187957",
      "src/puerto_rico/rl/stage_f6.py": "899CBAD961E99EF01E6C2DF09FDCDA63C1B7C9B423A81BE3F751B22DC4B22F15",
      "src/puerto_rico/rl/stage_f7.py": "A8C09FC0CC9E7323BFFAD3245963B1AC049712614FA5894768D8614D9D9E5B59",
      "src/puerto_rico/rl/stage_f7_eval.py": "0DF046A4D9A00DC11AE5EAEC7237B4F7582B8A78EDA287D2A05D4E83556D4BC0",
      "src/puerto_rico/rl/stage_f_eval.py": "E405F77D234836AA4C1E4B2BA998879AB2A994319777DF367DA2C658AE5E21F5",
      "src/puerto_rico/rl/vector_env.py": "9ED6853BEFBE608B6B7F8982E02F62FC63866BFEBC4E2E51E243B65440DEEB66",
      "src/puerto_rico/server/__init__.py": "50336E6BEA8C4F321746E47992C91F12636A934C9D0195966ED2E0069FFA1F26",
      "src/puerto_rico/server/api.py": "15B368B4175D2331243C71A806FB75E7F32B3F76CB29A7EA7B4CF14B0D54C124",
      "src/puerto_rico/server/app.py": "B226A118AB1F2085EBF651EB7E44B6C8C698CCFBE095E3D735FE3E62A0968187",
      "src/puerto_rico/server/frozen_policy.py": "65E2B93A5871660BDD4DFB1153FA84F1F0395C31CD4C0CF51A880F9B05568DD9",
      "src/puerto_rico/server/human_api.py": "A64FCAD6CCFFDD4D7341E63DEEBD0B0DCE7B4D13ABCD9BFA32210F2FA7377ACF",
      "src/puerto_rico/server/human_session.py": "2C77153468C639AB7EF29710C9DFFE0EE41A85D3F23B1CF8731663AE399FA253",
      "src/puerto_rico/server/schemas.py": "D87B5FC874970AF300946541E1F2E6EECCED63B58A3D8052662583DA2F851AC2",
      "src/puerto_rico/server/session_journal.py": "3850BE20BF49319ED14CA4C99F465E81EC90E058FE089E0FD46FB7BEADB4FCB6",
      "tests/training/f25_legacy_compat.py": "6B46307A12A9B0E7E3D16003404520B2C65728D87921A1B7BD2626BE93CF447D",
      "tests/training/f27_legacy_web_compat.py": "A005040C56F5FD6B8F40F7884A3E69B8B0FDFAC7C98A6454F9EBF85D5E5A3894",
      "tests/training/test_stage_f25_evaluation.py": "316A9E20AED616726DFAEFEDFDD12C6F06B49F86A25AF4670551E628DC9B67DE",
      "tests/training/test_stage_f25_training.py": "76590597CC0DF0B855F1F4473655B00E821D4F3639B08103F6E3C681F100AD77",
      "tests/training/test_stage_f26_evaluation.py": "B8ADD4D24C647D3BAE15D69D45BC3D7D6A92ADBB5D77451B5C71CAA3B024EF06",
      "tests/training/test_stage_f27_evaluation.py": "59420B0FCAA698533D5E9329C7CC0E0D2CBA3073D2D43214F5ACB136F9C44628",
      "tests/training/test_stage_f27_training.py": "2BAC912B7F6925C32EDF932E846648FF43420F45E841C22C3EB2E52AB96D9EC7",
      "tests/training/test_stage_f28_evaluation.py": "DCE4ECBF099B49F9FE62218ADD55CE6471CC3BBC4D1C60B89CC3E6210D5C4636",
      "tests/training/test_stage_f28_training.py": "2822B523045673D0EE176DB9C435D997E0793BDDE1E6D37A41F3A25199455DF9",
      "tests/training/test_stage_f29.py": "AE73CA91E62207013B33D471873C879C86332EF627A495BB311672506D8DB788",
      "tests/training/test_stage_f30_evaluation.py": "0455D301C254DBA800EE32CA5DEE0F7991ECB98F1662D766AE49A31AF0FC1D92",
      "tests/training/test_stage_f30_training.py": "8592946E51D6CE558E290DC5BFD78EBAC0291C115DC18321C1B71B86AF26E7DF",
      "tests/training/test_stage_f30_weighting.py": "BA5261DCBBC12C273512075B1F2F8F8BB44A32B5B8B4BD9BBD3BBE8D2AE56ACB",
      "tests/training/test_stage_f30r_evaluation.py": "DBFE48DDDBDB45B0D7FE8B3A7ABCE7424F73528D9A9FE6306F269AB545B1A855",
      "tests/training/test_stage_f30r_runtime.py": "7417E895F3DE5384F58184863C5D54112E29846F7034F9ECE29D005FFEDD4F2E",
      "tests/training/test_stage_f30r_training.py": "A7E513C4D47496126E2CBE597C4C6CADC526A746845C3A038DC81B59C02BE616",
      "tests/training/test_stage_f30r_weighting.py": "30143C2C17551225F54464E1D46B022EAF68D26E40F2A52A58A8B3A9064DD0F6",
      "tests/training/test_stage_f31_evaluation.py": "68F3F6DA344DB88B2BBCE50E3FF76615DDE37430C453C145CAC822CA2B6CF422",
      "tests/training/test_stage_f31_runtime.py": "03028425CB2605C38F74E0E4C7DB4EE907BDE36EEE9485F3DFF1FCE4ED007A76",
      "tests/training/test_stage_f31_training.py": "284202F1956DD32A1E35B3F01D66330A17B53631AFC12856AA0A7D283D1904A1",
      "tests/training/test_stage_f31_weighting.py": "A161005942110D449940791E8D926436C044C734C07F11BC1875D18D03701D97",
      "tests/training/test_training_runtime_safety.py": "97801FFEB59B2592F50327B60F2874A1A8ACF42B96E1102EBA64D61BEF1B420C",
      "tests/training/test_training_window_safety.py": "40F337632B0FBF815CCF8787878AA86C231283EF95DB70D8DDE555C355DAF0CD"
    },
    "origin_source_sha256": "DCF2933BE9FEA018D64CC8473213EB76D0BD6AB21E9E23E140CC011C558BD4D2",
    "protocol": "stage_f31_role_only_parent_anchor_v1",
    "runtime": {
      "numpy": "2.4.1",
      "python": "3.14.2 (tags/v3.14.2:df79316, Dec  5 2025, 17:18:21) [MSC v.1944 64 bit (AMD64)]",
      "torch": "2.9.1+cpu"
    }
  },
  "stage": "G1",
  "status": "PASS"
}
```
### G5
```json
{
  "attempt_id": "77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB",
  "completed_at": "2026-10-11T08:37:09.952275+00:00",
  "results": [
    {
      "attempt_id": "77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "pytest",
        "--maxfail=1",
        "-p",
        "tests.training.f25_legacy_compat",
        "-p",
        "tests.training.f27_legacy_web_compat",
        "-q",
        "--basetemp",
        "runs/f27_f31_g5_pytest_tmp",
        "-o",
        "cache_dir=runs/f31_g5_pytest_cache"
      ],
      "ended_at": 1791707768.1044292,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "pytest",
        "--maxfail=1",
        "-p",
        "tests.training.f25_legacy_compat",
        "-p",
        "tests.training.f27_legacy_web_compat",
        "-q",
        "--basetemp",
        "runs/f27_f31_g5_pytest_tmp_w0001_e66463e7b8fd43edae75cdd7d3aad905",
        "-o",
        "cache_dir=runs/f31_g5_pytest_cache"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g5_00_w0001_140747cd.log",
      "log_sha256": "DF37746A13F454A23DA1D5796D20C52E1178E23409811E66920A8371EC83614F",
      "output_tail": "........................................................................ [  8%]\n........................................................................ [ 17%]\n........................................................................ [ 25%]\n........................................................................ [ 34%]\n........................................................................ [ 42%]\n........................................................................ [ 51%]\n........................................................................ [ 59%]\n........................................................................ [ 68%]\n........................................................................ [ 76%]\n........................................................................ [ 85%]\n........................................................................ [ 93%]\n.......................................................                  [100%]\n847 passed in 6481.84s (1:48:01)\n",
      "seconds": 6484.245888948441,
      "started_at": 1791701283.8585408,
      "window_id": "0001"
    },
    {
      "attempt_id": "77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "ruff",
        "check",
        "src",
        "tests",
        "scripts",
        "validation"
      ],
      "ended_at": 1791707768.9452946,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "ruff",
        "check",
        "src",
        "tests",
        "scripts",
        "validation"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g5_01_w0001_b05e1a4a.log",
      "log_sha256": "82B3E6A6C090A57601D22943BD23FCA9218D1031DBE5A7B754092F9A156B4F18",
      "output_tail": "All checks passed!\n",
      "seconds": 0.707766056060791,
      "started_at": 1791707768.237529,
      "window_id": "0001"
    },
    {
      "attempt_id": "77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "ruff",
        "format",
        "--check",
        "scripts/stage_f31.py",
        "scripts/train_stage_f31.py",
        "scripts/evaluate_stage_f31.py",
        "tests/training/test_stage_f31_training.py",
        "tests/training/test_stage_f31_evaluation.py",
        "tests/training/f25_legacy_compat.py",
        "tests/training/f27_legacy_web_compat.py",
        "tests/training/test_stage_f31_weighting.py",
        "tests/training/test_stage_f31_runtime.py",
        "scripts/training_process_safety.py",
        "scripts/training_runtime_safety.py",
        "scripts/training_window_safety.py",
        "tests/training/test_training_runtime_safety.py",
        "tests/training/test_training_window_safety.py"
      ],
      "ended_at": 1791707769.433298,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "ruff",
        "format",
        "--check",
        "scripts/stage_f31.py",
        "scripts/train_stage_f31.py",
        "scripts/evaluate_stage_f31.py",
        "tests/training/test_stage_f31_training.py",
        "tests/training/test_stage_f31_evaluation.py",
        "tests/training/f25_legacy_compat.py",
        "tests/training/f27_legacy_web_compat.py",
        "tests/training/test_stage_f31_weighting.py",
        "tests/training/test_stage_f31_runtime.py",
        "scripts/training_process_safety.py",
        "scripts/training_runtime_safety.py",
        "scripts/training_window_safety.py",
        "tests/training/test_training_runtime_safety.py",
        "tests/training/test_training_window_safety.py"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g5_02_w0001_9ab2afd9.log",
      "log_sha256": "2AFB1C293434BC55D84B35D54454A0BF9AA84E41CDA426817A5C6693D432E37A",
      "output_tail": "14 files already formatted\n",
      "seconds": 0.3635678291320801,
      "started_at": 1791707769.0697308,
      "window_id": "0001"
    },
    {
      "attempt_id": "77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "mypy",
        "src",
        "--cache-dir",
        "runs/f31_g5_mypy_cache"
      ],
      "ended_at": 1791707807.959563,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "mypy",
        "src",
        "--cache-dir",
        "runs/f31_g5_mypy_cache"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g5_03_w0001_675d5c8b.log",
      "log_sha256": "EBC452C04843A6E276FCBCB457BB24C28FD326FFD6DBABB8C368B2549602046E",
      "output_tail": "Success: no issues found in 71 source files\n",
      "seconds": 38.3972384929657,
      "started_at": 1791707769.562325,
      "window_id": "0001"
    },
    {
      "attempt_id": "77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "mypy",
        "scripts/stage_f31.py",
        "scripts/train_stage_f31.py",
        "scripts/evaluate_stage_f31.py",
        "scripts/training_runtime_safety.py",
        "scripts/training_process_safety.py",
        "scripts/training_window_safety.py",
        "--follow-imports=silent",
        "--cache-dir",
        "runs/f31_g5_mypy_cache"
      ],
      "ended_at": 1791707827.4215674,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "mypy",
        "scripts/stage_f31.py",
        "scripts/train_stage_f31.py",
        "scripts/evaluate_stage_f31.py",
        "scripts/training_runtime_safety.py",
        "scripts/training_process_safety.py",
        "scripts/training_window_safety.py",
        "--follow-imports=silent",
        "--cache-dir",
        "runs/f31_g5_mypy_cache"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g5_04_w0001_51fecb9a.log",
      "log_sha256": "90377C8FD97127580C93AC5740D596C9EBC9DB94DAFA6560EE11FE16B4460C62",
      "output_tail": "Success: no issues found in 6 source files\n",
      "seconds": 19.332910299301147,
      "started_at": 1791707808.0886579,
      "window_id": "0001"
    },
    {
      "attempt_id": "77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "compileall",
        "-q",
        "src",
        "scripts",
        "tests",
        "validation"
      ],
      "ended_at": 1791707827.9148228,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "-m",
        "compileall",
        "-q",
        "src",
        "scripts",
        "tests",
        "validation"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g5_05_w0001_d3c3e101.log",
      "log_sha256": "E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855",
      "output_tail": "",
      "seconds": 0.3653442859649658,
      "started_at": 1791707827.5494795,
      "window_id": "0001"
    },
    {
      "attempt_id": "77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "scripts/play_random_games.py",
        "--games",
        "10",
        "--seed",
        "0"
      ],
      "ended_at": 1791707828.4164162,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "scripts/play_random_games.py",
        "--games",
        "10",
        "--seed",
        "0"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g5_06_w0001_e2075e3a.log",
      "log_sha256": "98B289718609A1ED2619AA30F2E7A48BBEEB09469B8C163028060B9CF328A9EF",
      "output_tail": "random games=10 seed=0 decisions=2570 status=PASS\n",
      "seconds": 0.3814692497253418,
      "started_at": 1791707828.0349476,
      "window_id": "0001"
    },
    {
      "attempt_id": "77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB",
      "command": [
        "C:\\Python\\Python314\\python.exe",
        "scripts/validate_cross_process_replay.py",
        "--games",
        "2",
        "--seed",
        "0"
      ],
      "ended_at": 1791707829.9289026,
      "execution_command": [
        "C:\\Python\\Python314\\python.exe",
        "scripts/validate_cross_process_replay.py",
        "--games",
        "2",
        "--seed",
        "0"
      ],
      "exit_code": 0,
      "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\logs\\g5_07_w0001_c4ae0584.log",
      "log_sha256": "C6237684F7B6C20F8D470A59DB72531F2977578577FFE1704959255D8EE509ED",
      "output_tail": "cross-process replay games=2 seed=0 configurations=4 (random+explicit Governor) decisions=1095 digest=sha256 status=PASS\n",
      "seconds": 1.3777594566345215,
      "started_at": 1791707828.551144,
      "window_id": "0001"
    }
  ],
  "source": {
    "files": {
      "AGENTS.md": "7D36B4596BC3990CB5C026B4A452FDBC6CB0C056671E0E40A15A7E8BAB26973F",
      "configs/ppo_stage_c.json": "A5003F1A2C493C092EA424DFF423B423A3FCA77CB6280DEFB0391EA239984437",
      "configs/ppo_stage_f25_L.json": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
      "configs/ppo_stage_f25_R.json": "D8E4477883C4DB3C77AE5BA8246DEC5D30FCE5F8F47C4079A112BC666C896D12",
      "configs/ppo_stage_f27.json": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
      "configs/ppo_stage_f28.json": "D8DB4F06E0408A6258904F06E3F8FB1A9DFDB15F89BBC39A37BB201C9D86600E",
      "configs/ppo_stage_f30.json": "D8DB4F06E0408A6258904F06E3F8FB1A9DFDB15F89BBC39A37BB201C9D86600E",
      "configs/ppo_stage_f31.json": "05EC7AB3BFC6D5360AF54C7357824EE0CA1F9486E385C3FABED23FD4CBA17130",
      "configs/ppo_stage_f4_targeted_mixed_table.json": "9E4C1FF1AEBA5CE5AA6144DDE1ABA7D97E042E02465158072CFE426BD703DB7D",
      "configs/stage_f28_objective.json": "32A9AA939E4A03DDD6190B4035D401F09532E06820A5F9256B22737772E7486E",
      "configs/stage_f30_objective.json": "0634ED6A9757C4EBA3CB8886DDB07613324A87DBF53B7F6777F903D4D599C2A5",
      "configs/stage_f31_objective.json": "77A403DFE402C9C1FE7B5E0DF1579C3BC570F7AF29F1BF340D655A1C5CCB8195",
      "docs/stage-f25-pool-lr-retention.md": "FCD7040B933549A8AF0A80A1DEB4C0B43E52865D960A9378FC5BEAABA1AC96FA",
      "docs/stage-f26-targeted-retention.md": "0BE56211BA3DA2016C3DF60638A6089D8A93AE3210D4A5EBF803B57145A7979F",
      "docs/stage-f27-pool-ratio-retention.md": "8AF03E318FA1A006203B5E1A22BC23D74BF5291066F3916B630B97222B26FAD9",
      "docs/stage-f28-parent-policy-anchor.md": "283CB1095D938FAB0518730E7AD9AEF3214016B05B7B73DEBCF29391B6A13A56",
      "docs/stage-f29-frozen-retention-diagnostics.md": "1498126BDA9EF17A7DE27FE70F145774B7CEF5319AF467E990D0A8CF29E5015D",
      "docs/stage-f30-role-weighted-parent-anchor.md": "C9E02BCC0A962F2401234AF64E9ED5C3EFF74BDE5F04C2A38D7B021368D53732",
      "docs/stage-f30r-runtime-safe-anchor.md": "7DF3B74AD72E16A29DFE41D377FE4A3AB7B94E1A1193908E04B0AA4778808FFE",
      "docs/stage-f31-role-only-anchor.md": "BAC6267894F8D4D0FB9F03367E14218BEB204019C64D6AFF32F50979F2B6577C",
      "docs/training-standard.md": "AA0B646D5B4B27C4FD4FA36DB5D97BFD5C966178BB3ACE33F7F086A5F8C26B25",
      "prompts/62_STAGE_F26_TARGETED_RETENTION_PROMPT.md": "5069E9C361FA5DAB0C9290869285E73E78D2B361105207ADA872F50EA5689789",
      "prompts/64_STAGE_F27_RESUMABLE_POOL_RATIO_RETENTION_PROMPT.md": "DF198AEAF31A00E7728924B48D076EFC6A23F35AA5BC68CE8B96BC552D3B09EF",
      "prompts/65_STAGE_F27_WINDOW2_OVERNIGHT_RESUME_PROMPT.md": "0ADAF069A6D1DE8A5A5DEEAF435F0382CAF60A9F914CA62DC09D5F3578F3ECA8",
      "prompts/66_STAGE_F28_PARENT_POLICY_ANCHOR_PROMPT.md": "AC4D1E56B0603EFDD25283C962B0835618E41118293C94B7764FD8FFD8853203",
      "prompts/67_STAGE_F28_WINDOW2_NOON_RESUME_PROMPT.md": "DA6307D7815E65192B13E15AF85355A897D055459E3E94B356C71A87E9C2E6CC",
      "prompts/68_STAGE_F29_FROZEN_RETENTION_DIAGNOSTICS_PROMPT.md": "5D5DDF5B104147D454663AD241C88963A02360776DD7D646CE81463AA4DEFD58",
      "prompts/69_STAGE_F30_ROLE_WEIGHTED_ANCHOR_LONG_RUN_PROMPT.md": "2353D62D3CBC232AE399984C3A168A65135CC014CEDED41CBCA7D766CD129259",
      "prompts/71_STAGE_F30R_RUNTIME_SAFE_NIGHT_RESTART_PROMPT.md": "D11901B7CC86F5D5B461F48D7295DCFB3D50E5374DFD4FA7B864D1D8BC28DFDA",
      "prompts/73_STAGE_F30R_WINDOW2_LONG_PATH_FIXED_RESUME_PROMPT.md": "30F542DC8DAB382773CEA05F701FC9C7192BAE8235A20EF761DA4D3E6E62FE54",
      "prompts/74_F30R_VALIDATION_PROCESS_SCOPE_REPAIR_PROMPT.md": "9838C1B3E5134F9886908A8AC5E59572870DC623C64081BC504F3D7E9ED7F95E",
      "prompts/75_STAGE_F30R_WINDOW3_PROCESS_SCOPE_FIXED_NIGHT_PROMPT.md": "76FC04BE7CA22167692C47F13F263CD4009AB75E2F921FA69EA31349B9D98613",
      "prompts/77_STAGE_F31_ROLE_ONLY_ANCHOR_PROMPT.md": "72F2CF240A5EA23C474E3384E1217040D4CA4012A56340DE7EC3EF2A2DA3FC41",
      "pyproject.toml": "D40BCBC0B15826AC67F295A8F01EB9569C78DCA3931D1B1DFE20443F10D0B7BB",
      "scripts/__init__.py": "DD0DC30964312E1A9C7FC324867AA31B55BE2DAB1EC6957D8CB08F518F9FE0E8",
      "scripts/analyze_stage_f3.py": "87F7F15F1B87B8A2C6B3A9CCC1A45596998F13AAA663E795EA9A78A7233A12B2",
      "scripts/benchmark_env.py": "7DF53F3335FA12BEE7F6A15F40E3B3562A143920FF81B6BF675A83F0EA7BBFA0",
      "scripts/benchmark_expert_strength_stage_f.py": "D13C73020124A1BA33201BE90D948F87812AE9D2099FBC7C0B15110F96E300A4",
      "scripts/benchmark_rl_env.py": "A2419C4E7FE3713869B67CAE3DD3036112C38DB24642C62A5A0DA31869F6FE62",
      "scripts/benchmark_stage_f7_1.py": "4E705D6CFA872A5F3B1AF7DAC97C749A50E58FE7AFC3D5F4493090898E412E66",
      "scripts/collect_stage_f3_p04_supplement.py": "4A9AC249D285E687399620A2828CB554876CA1D1AF877C0477B3C7510B4600C0",
      "scripts/complete_stage_f21_holdout.py": "27B988058065880DE5F96875D2B5CCB39980F6734D06CFD916E5EBB59E06D5AD",
      "scripts/complete_stage_f_gate.py": "28C781D86BBE68F768A631A66F6612E49EAE8EB508E93DA7AB7C5C126A79A4C0",
      "scripts/diagnose_stage_f15.py": "A5DEF192BEC12C76A4C21A491F74390F3898B264275B7E3586DEF68D48692A09",
      "scripts/diagnose_stage_f16.py": "1230C4E977A20113F4619566305B46FE843E8F894E9C8E15D4AFF2765ECD882A",
      "scripts/diagnose_stage_f17.py": "D0455F8AFFC8BD74D7DE11EF922DBCC69294540D4C9FBD72575856377E97F1A3",
      "scripts/diagnose_stage_f18.py": "00018EABC2498269C470EEB3B078AA747C56456BBA73ACF1576E5841E5D4FD79",
      "scripts/diagnose_stage_f19.py": "F08DC9CB11FE8493A43199E9B0983E5456C45F624F1F5D54ACF169D9A34761FB",
      "scripts/diagnose_stage_f29.py": "26796C3DF2CAFAB2999E313FA222AB27163332563C7AB19C4DCCAF03764BD28A",
      "scripts/diagnose_stage_f4_coverage.py": "A8F6B91A7F189D9AADC0FCDE549332471B7579876AF77E06A803C3EBAA709DDF",
      "scripts/diagnose_stage_f4_fixed_prefix.py": "C0DA5E50D153521492BC46D8A0DB27AF1E4628F78DFB78DFDE92C40C377965C3",
      "scripts/dry_run_stage_e3_protocol.py": "D1F278B0D1C6330C29DAD59727B463CEB1EA0AAE4FE40A2F7346DC2F77AB1868",
      "scripts/dry_run_stage_f1.py": "987A1C7F0A32DE43A67E452C6ACADA5D5FC7D9213508DC16A15A1F6C22AC1030",
      "scripts/evaluate_checkpoint.py": "6EFCA00D0C4ED00C3CB4D9D2400826698BEC81B91205A3D0571A2640F9D3D0BE",
      "scripts/evaluate_expert_bots.py": "B6DA746F32401DC9E87DE977D17D05A943EFBC9431D2659D4D1C0A50FE656F00",
      "scripts/evaluate_expert_bots_v2.py": "FBD427AA86121EFAEC574BBF64A940ACA3A609BD7680D526864CD321C56D20DB",
      "scripts/evaluate_expert_bots_v3.py": "AC11307A3C6CBF4CB27931BEAF15E85C0024C6963229DB9A258966F1756967D4",
      "scripts/evaluate_stage_c.py": "DBE9415D201D9EA61B624BC0808F595A1211F1BAAB654AEED0334F349D683C87",
      "scripts/evaluate_stage_c5.py": "BFAF95EFE7A5B54755568454A30FB02A70E60ED28C73E635E05A6686090FF3B6",
      "scripts/evaluate_stage_c_holdout.py": "41F8520A61E3806A3FB0E7D556A2C0FEE8FFB768CE2E8BB3DF3FF4F4B13D9022",
      "scripts/evaluate_stage_d.py": "F4269F13F1C6CC51F09A46F79073474B49521EBBAC566E09807753D27E89EC50",
      "scripts/evaluate_stage_e.py": "2FC6D8412369CBA3019FC0723E97DABC94E50CDAB62A14839D30C38B3576864C",
      "scripts/evaluate_stage_e1.py": "EE6FB77711B811CB543CAF939FA13823FAC242D2348BE50DE0CAD1135DB4264B",
      "scripts/evaluate_stage_e2.py": "20712FDED95446471CFFA7A7684418B9A1CF0A8E55F6FD88EE088A7AC4B29071",
      "scripts/evaluate_stage_e_gate.py": "1BCA90246CCDDD377EFE5FE925A8D98AE9A9A6FE9C382D3512C9E95DA38FFDCF",
      "scripts/evaluate_stage_e_tournament.py": "7BA603D8D5490BD7B3781E5C18D5D92C71811E5BF8B155AC5C45851506268721",
      "scripts/evaluate_stage_f.py": "5DD3227ACB4B00A4A6ADA12AF7CBD3498DD44131ACBDEAFA3224451AAE16412E",
      "scripts/evaluate_stage_f11.py": "F8333098FCFAED5C0A3E294C7CD01CC3B793AB0FE8C8358B7F154A7556F9FB9A",
      "scripts/evaluate_stage_f14.py": "27BBF850DC2F01D7DC2103E48AE7F607FE92A833DAB782DD8178B93BCFF97D43",
      "scripts/evaluate_stage_f2.py": "02346F9E8AF32B4ED6A2463E9B7AB77940CA13AC2AA32C6B08900D8650907E28",
      "scripts/evaluate_stage_f20.py": "2937217169F699C56DE0EFB13DBC4C566DDA8A33A227DD3FFAF0A0FC4B2C788F",
      "scripts/evaluate_stage_f21.py": "ACEC0C398551A6A94FDC9C19AB29A032FB7F985C03C9C2B2B44AA2A76FF3A69E",
      "scripts/evaluate_stage_f22.py": "7EBC25688F6E6C0AF02A05C01D1586F166D5071D11805A613F8F859DFC614C40",
      "scripts/evaluate_stage_f23.py": "4E147859F49C0E0861AE7CD4F30993B3808054180753A8A699881EB2FB5F1477",
      "scripts/evaluate_stage_f24.py": "EAAD133B0AE82076838B80E0C828970AC395454DBC1077106A4D52FDB7F82D81",
      "scripts/evaluate_stage_f25.py": "6A2E5E893F546B2C637B2DE2CC81DEE35D1E1875DA974287C47753BB8E941B14",
      "scripts/evaluate_stage_f26.py": "8B3BA3716D6E63212049A2C416CEA90F945482FB78D926B77F240A83DD698657",
      "scripts/evaluate_stage_f27.py": "607904194B3D1EC3B7B5EAF017F3CC9A4158592D6040820934E75129D018FD00",
      "scripts/evaluate_stage_f28.py": "913627F296764B04E84B7137DB472DD0BCB89B308045FB04A4EEE3F9E95613C7",
      "scripts/evaluate_stage_f30.py": "EFA53DD9E322AE592796600229A21CC161661D1A3430F807EB6FB4A8D1788523",
      "scripts/evaluate_stage_f30r.py": "DFEFA8A1B7514F39354C408370E0362F2E3AF15F3ABF00AD4FD0C3A64B50245C",
      "scripts/evaluate_stage_f31.py": "F58CBBEBAAB6AC25B2C89AA8E5B9ADC6D61B1C56C5BB590578C487D1264D2050",
      "scripts/evaluate_stage_f4.py": "6D07432E4AB4495FC781F14F8E4FED44E86EA71D62894C57EF925405754CA623",
      "scripts/export_expert_battles.py": "42CCCB18790630C8AB5746DEF5C7A3759A9FE9810D953D22572D7370650B7329",
      "scripts/export_expert_bots_v3.py": "DE6C420B1E463E64A04E4C5273736B7AF8544D822A2E025AD35D87ABF1F92982",
      "scripts/export_game_report.py": "657D1BAEFABC030F572FE0E9F3DE59801A457362966F3826A7B89E53D43FA1F9",
      "scripts/export_stage_e2_reports.py": "FC0C174ACABCD2F67B8A1D6C4E8060C1A3DD89C9886938D39B5DF12950063930",
      "scripts/finalize_stage_e2.py": "081183763DBEB50BEB22A4EF36423265AF47EB920DC5CA0528067B03FB8B1C4B",
      "scripts/generate_stage_f4_battle_reports.py": "4BF8B750287BD8F32C8B4F5F1A7F37C77444874B992FDA27648725BEF7C6B99B",
      "scripts/play_random_games.py": "CDB7B9F1EBDF25EF823E46689E0D3D05E5FF3855A5ACDADF497043B231FDF944",
      "scripts/prepare_stage_f_promotion.py": "B98478C7280375B623616703504C579EB9E63CCECFE3F4ECC02FB3AD4D70B27D",
      "scripts/promote_stage_e.py": "E53CCFE059F9ED6DB6DE87491B77AFA86FEDB4A502ACB7BDD662E4C6BCB745EE",
      "scripts/resume_stage_d.py": "EDEC62898DB75E91A9862C3811B088A1E3C611EAF87B20974B0D573659A6E596",
      "scripts/resume_stage_e.py": "666FBA5DBBFAFE6FABC5F5703C7181782956983497E50C7A4D9A2EBDF0ACE0C1",
      "scripts/resume_stage_e1.py": "B5925CA8FEBE70A9D438352A30845159A03115A559FE8E65E6027E78F44AF71C",
      "scripts/run_stage_f12_diagnostics.py": "0826444D904ACC5D3D930B6DEABFA51B6EAFC1C889AAFD83553B097A3163484E",
      "scripts/run_stage_f13_full_design.py": "BBD4109CBD7136327EF95662741D83AA62832D1F5D87ADF82302CFA41EF3A7C9",
      "scripts/run_stage_f1_track_a.py": "B51AEEBC151F0D989EDDC2954AEC4D0A68F527DC5F5BE76EB99BBBD8CDA976A3",
      "scripts/run_stage_f3_diagnostics.py": "CA20004F9149AD81E1E2B832FB20F3F68395D91328F2CC3A017E1585D770D789",
      "scripts/run_stage_f5_diagnostics.py": "5E49CC45435ADAA9AB4D73CA9F33C1BEE1692F7FF642B66ADD4D0D16FF3992C2",
      "scripts/run_stage_f6_probes.py": "E47BAFB2F7DAB9D8FBC691CB690E73CA809F88D7E0885FDF7248DE5C7BADF0AE",
      "scripts/select_stage_e1_best.py": "1A827EADB77E6367896CA3FD1B9828D7323670B2FC906C826AF2FCF54EC96D78",
      "scripts/select_stage_f2_best.py": "6512B704B1ED9550C827536735BBBC2FB4BCA3F2D159F0F7EBD1637E953E11C9",
      "scripts/stage_f20.py": "405E2346D773AEAAB2AA9486703FFBA23DEE6DFFFA40A286CA265739080C14BE",
      "scripts/stage_f21.py": "AAB51590F2F4BD561A545657FB50579FD2C04608890315EB229543A2CF47B570",
      "scripts/stage_f24.py": "57DFFD7D1F8E4AAFCD8AF6F5BE9053C2284A8ABFBEBE0EA317D319C009C0D474",
      "scripts/stage_f25.py": "D8545D08556EEB5AAC0C3011B8F71620F0307071B2D40AEDB394D1EE74C2E590",
      "scripts/stage_f26.py": "BB1BE8C2173C636586FE8B64050B9931A7A50EEA7B80485DDAA7BC81943D4D30",
      "scripts/stage_f27.py": "6FF8B7502DBA86A6A8CD621530756E3A65A8DBF36BF35D9D7EC01C26218702FB",
      "scripts/stage_f28.py": "89469A4504FCDD5F0AC174C5A940833EF157DD49CAD72B2C6D7D138A47DFFEFC",
      "scripts/stage_f29.py": "48833DF89F12712327740A9EC46E3A3453DF5574064D38AB6B6D1DD560D69AB7",
      "scripts/stage_f30.py": "E194A464F6A776990FC7F780E037E1A918614947AE82120D556C162EC6083A8A",
      "scripts/stage_f30r.py": "EC2B726BA92F581D66FA80E19FCBB8A2E27AE628065A58E9F37F225A608F235A",
      "scripts/stage_f31.py": "F68D3E3CF02E41AB668D1A66E97230E1729A7379ACA08F3CE40C04CFD4E1230F",
      "scripts/summarize_stage_f18_evidence.py": "07BFBD47A0FCF75FF1487384ACF67F6962DE214B3119F096E154E0ACB7E00EF6",
      "scripts/train_ppo.py": "FC947EB75F8595C5BD6D416B623B83D56C9021218C43F355962893A665CF8DD8",
      "scripts/train_stage_d.py": "0764047F6068943F2CCE98E2EFEC63C918328554DB13BCFB2C3C20BD81878B18",
      "scripts/train_stage_e.py": "8F510AF860DD8F49F7CB9CEE57DBE3F16F79284375C3071A408AFCECAB4A38D5",
      "scripts/train_stage_e1.py": "EAB5F6B3C56AEC51D8F3B026EC53322D7D05589760CF52AB8950470D787D70CB",
      "scripts/train_stage_f.py": "6D9F98B3173FF731B6DBFD7A9CC6FD9F5199511882150391DFC18FC96ACA83BC",
      "scripts/train_stage_f11.py": "C78FA49FCD13D4642C893BA9DB0C68069C644B369201D90E1ACF34B10A72B8E2",
      "scripts/train_stage_f14.py": "5B8DF0EA4E04914E81DCC8B172211A45B84D626AD0A31E7D7036F7A2062D3953",
      "scripts/train_stage_f2.py": "E40ADD6BCAFCAAA7270D0B6A7DA665F70DE34C4E99534A458018E765BC247900",
      "scripts/train_stage_f20.py": "B68CFEC2184629CA78DCA4B5792E2E961B1C511BF1429AFB278DC709A23DD6E8",
      "scripts/train_stage_f21.py": "B7A7D768162DBA0DA0D61B78CD5B2F145214C113BF9BCA6647F1E1B99E057FE7",
      "scripts/train_stage_f24.py": "ABF9B7800639D0795CBC358A496F76DC08D92277A4CD50DE0765AB3CFC8BDAC7",
      "scripts/train_stage_f25.py": "F39C38B611E72196EDA4169DDE6C996088BCEC5EAF60680526B6E3DF2416B9DB",
      "scripts/train_stage_f27.py": "66ADB57C749F0F2EFD69B844842C884BF0A48B8C184017171C9994163931C789",
      "scripts/train_stage_f28.py": "2AF66758E36D715A6ED00AEEF013A5522E27C5B873125118D3C901A6B2383B55",
      "scripts/train_stage_f30.py": "551238D559924649CFFFC4C836F265151A265D0A4D81749046CAC2E04686F592",
      "scripts/train_stage_f30r.py": "FCA5E39766B8BD4864C63534E165864F71024696E83C76C463A9D44F56E64AF8",
      "scripts/train_stage_f31.py": "B8056ACCA25A9F02EEBA8B0ECDE4762617B47EAA489989F6286D1D743D198A07",
      "scripts/train_stage_f4.py": "D084199E27BE9544ECDAD9D88C369A4282B6FD4F01060B9A0A8C148EBC388287",
      "scripts/train_stage_f7.py": "BC227CA5805A48A2CEE2C10D8344069FAA9A42553A9C46FB457C47A4C3B83500",
      "scripts/training_process_safety.py": "1043E11260D1804168FB7D86AD042CEE8C038BC17462457CCF96DCAB47CDA49C",
      "scripts/training_runtime_safety.py": "AE33998E607CEB4EEF382740CA0626184221C8E024743A5A9DF2D43ADDED323D",
      "scripts/training_window_safety.py": "5FFB557BA56E4436E106341257207840B535D7DE20656490F74302E1EE61D69F",
      "scripts/validate_cross_process_replay.py": "7B5324381F438919BBCEC2B41DB97C924E0CFA93794505A1AAAB8BC2EB16236C",
      "scripts/validate_expert_bots.py": "E7DFCB7254545600F6E056061E9B2D39AC8C3A85E7500A4EC91802CEF6E50B41",
      "scripts/validate_expert_bots_v3.py": "06B20B281E4FB3EB32C7C88B7090B528179D13BBA2F7DAF664B5F278E7E87CFE",
      "scripts/validate_replays.py": "85383801022902F9E1076BA0C23CF019FF1E21AFB40D01DE75F5064A6884E21F",
      "scripts/validate_stage_d_recovery.py": "3923338444FFE73BC837AACFACE17DF542097EDB4F764FB2567FE72740DAB7D4",
      "scripts/validate_stage_e1_determinism.py": "84F0BD14FB2D2B8F51DFA2D172EB8188248F04E509DB6CF4C7765CB1D86EB640",
      "scripts/validate_stage_e1_recovery.py": "6A188CB9007C5B67315AEA76827E0C1601937095B0E226FBF379244C49FD6FEE",
      "scripts/validate_stage_e2.py": "D1288AA1BA84B968B5BF511835EBBF35E218066F6653928059DF7293C6EF9611",
      "scripts/validate_stage_e_recovery.py": "4AAD691ACE6AC472975130515754656E734A06E6DA14E33D2374247405A555A4",
      "scripts/validate_stage_f2_recovery.py": "989807BFC2AE6EB3DF7C9008A51A66DA632C1C29B4EB1008A3B6F9C8F4E5DEBA",
      "scripts/validate_stage_f4_recovery.py": "CAA7C758F67008BDFEF8BBB01F400E3788B5D99B7724E3ABEED1DBB0CC33DAD9",
      "scripts/validate_stage_f5.py": "4621913EB59259A32AAE80B8BD0D07C33EF1A1B22B6B1048BE3B328043F67CE8",
      "scripts/validate_stage_f6.py": "27730ED6DD2A094609B6A1AB81D88DB784196FE99CF1852E66AF2C4CC1270D15",
      "scripts/validate_stage_f7_preflight.py": "47B0F755E0DE5F66244577D70301C6B5E4786BF5A9859ED31A9BD1F30ABE03BE",
      "scripts/validate_stage_f_recovery.py": "2CE4F95E5E906E6C6E97A2E628A93A05AF392460883CEFDBC922991512AF634A",
      "src/puerto_rico/__init__.py": "B317C7640506DDA46CDA8BCB68B4435A514CAF999C8C2AF2772C4E47417CAD4B",
      "src/puerto_rico/bots/__init__.py": "F0DDC6E54829A5DC6F537E653AFEA70D2944C874F11869DC008C4AE390D8E393",
      "src/puerto_rico/bots/base.py": "A5C6A81BF17BC3AA0BBE64A245DA8AC40E954A792DFFE9FBC83972AA8E89F345",
      "src/puerto_rico/bots/cross_round_planning.py": "578761229BAF5011F03071D411D6C0236738D8A19ABC9E858D38AC4A0FECDBA1",
      "src/puerto_rico/bots/expert_bots.py": "09109E7149A0DCC9B5F561724DB3D76DF9044406A7B7E57A2FB2E4882A909AAD",
      "src/puerto_rico/bots/expert_tactics.py": "21434051985B4BDAF840C06D99128CCC88595A82F1B2854451D0DE27DFFE6C61",
      "src/puerto_rico/bots/heuristic_bot.py": "4F863D4E6937291B0187D627F2493041121FD333CDC94A1EE75612FCD3421FAC",
      "src/puerto_rico/bots/random_bot.py": "40B9D1650A786D02D4221D16BC679C45FFCE22A46664A902CDBCECB99B7927BE",
      "src/puerto_rico/bots/strategic_heuristic_bot.py": "CEE4F900FFB248E7F20EEDED36145E71E2107684D3BC567635ADEA10ACC29ACC",
      "src/puerto_rico/core/__init__.py": "235E4A81C6AE9FE328C5ECBF7EA579A648195E1BEA0359FB681EECF6683AEDAF",
      "src/puerto_rico/core/actions.py": "31BC212B9BDC65DAD09ED99CC0AA25F27504CEA521E3DF92B18D8140D1D6E90F",
      "src/puerto_rico/core/catalog.py": "E93ED690CD3A9E91EF59A057761141CB21C05E6DFEA1FC189655544369F1808A",
      "src/puerto_rico/core/decisions.py": "9D70FD244C8BEEF1C019E490BA512CB7F89782B66E132E14933FABCF8F44C3F8",
      "src/puerto_rico/core/engine.py": "6412C58A714F2A1BC481C1CE6CFC9CC5FF157A442CD339F99382859BD4E309E1",
      "src/puerto_rico/core/enums.py": "BF14A4BD1DAB26C6C49CB5E4C5F49512912CE3EE692D284B985227DFC1FB37CB",
      "src/puerto_rico/core/errors.py": "FBFC53712D71DB8B68C1C99AFCF07D204A9D0E91DC3AB4C49F46F6271118F5EB",
      "src/puerto_rico/core/events.py": "7EFBDE1FCA3914094E720578961A7F769C6868D9B0030AEBAEB1EF6FE1BEE118",
      "src/puerto_rico/core/model.py": "77D3348489F8424DAEBC0730E7EB0597C0C74543A11C793F9AE428B374EF817D",
      "src/puerto_rico/core/replay.py": "760137893EC6FA4FBC544BD77F8B34353A0BBB35CBA288DE3F245B69337730BB",
      "src/puerto_rico/core/scoring.py": "D328EA70791FAD3BFD2091BFE46A94C6FD79B614E007E0F0FD90E237C0670A59",
      "src/puerto_rico/core/visibility.py": "B1FC1CB5807C3AC6BF141F59374EF50D1A1D9E95F62655FA2C1CCD1BC92E68D0",
      "src/puerto_rico/rl/__init__.py": "3D1EDC2B7247BFDF31244D2251560A9A20728FE6EE564F30029C7DE71A5CCFAB",
      "src/puerto_rico/rl/action_codec.py": "AFDCA16D2A27582CFA0D41A242EAAEFC11A8C6588CC9D67FA6CEF51892BD0F9D",
      "src/puerto_rico/rl/battle_report.py": "7A8AA85E5E0C7EF93DF2A2A01363DE70B5F2427243C4B7D80C94050BE0BEE4EC",
      "src/puerto_rico/rl/compact_observation_contract.py": "2ADC56B7316B65AAC4267F069964B053911A18CE75AC23DE971F038EAD8964C9",
      "src/puerto_rico/rl/crossplay.py": "34E4654E5598302AFD3BFDEF2133B1A259A737483C1AE2760AEE24ADBE4AB5F3",
      "src/puerto_rico/rl/env.py": "8C6D54FB75192FA170BA2E13F7E9362669A5C226E1642BE334CACAB497B1EC00",
      "src/puerto_rico/rl/expert_strength.py": "E11751CF90D54EA758EB88E4EA2F55A68F8A5DD376DD6D6A32A8B80818B2ABAA",
      "src/puerto_rico/rl/expert_v2.py": "B7814647E209B18256751A491E7E82A8BCE7E8C8DFF662D1A82AEE1D82BC5540",
      "src/puerto_rico/rl/expert_v3.py": "F293D5BE40233DECF50AECE483F845953B9ADEC1D9CDC97EF0317E45384D6B2B",
      "src/puerto_rico/rl/expert_v4.py": "CDD1D058E917924F6B93720F0315E56A611171FD09640A0C26C55FBBE8049484",
      "src/puerto_rico/rl/observation.py": "44BF575C652E74A69FC22E0733F104E376750F184AC1FCE12F1AE0ECC3A938AA",
      "src/puerto_rico/rl/observation_v3_candidate.py": "9BF716BC50C20B6ACE9AD7ED4F57A9476A5208E534B6A4DDE4352EB01C3F35DE",
      "src/puerto_rico/rl/observation_v3_prototype.py": "9555FF0223431292E008C5024650472D02D0F1BF37F5B069D68EF518608B7D31",
      "src/puerto_rico/rl/ppo.py": "5D54EA9288E4DE0829209DB6180EC8642A1AAFF9D248EA974394C70FECC2FA02",
      "src/puerto_rico/rl/ppo_runner.py": "E7BDBCFD9FA9A6E842536E31D750F1B52B915E1605559C903F16F9D57650B9CC",
      "src/puerto_rico/rl/rewards.py": "64E11A21503C77C60CA7E5EEF99AF1A9F780012341C2C8D560CEA18024398134",
      "src/puerto_rico/rl/stage_d.py": "32F94F47ECF6B15F3419BFBA314D3EA247ED98F241BBF2EA22C5E7E42D80EC93",
      "src/puerto_rico/rl/stage_e.py": "838BAA4A336CF07B5173C3FC97651827D1AB9C6CF19C35916B21771A9E498211",
      "src/puerto_rico/rl/stage_e1.py": "1C7B8ACF80D95C05F002F0D5C277CC516A5633FA60FE1FE4D50C4AAB672BD786",
      "src/puerto_rico/rl/stage_e2.py": "542425998809A5AA35A96475BA01EFD2E2B631C60A496B1EA003841D43A7EB91",
      "src/puerto_rico/rl/stage_e3_protocol.py": "10DA3AFBB93CC40577FF8BB6CBD63D968FB095F9569F8262F2C11469C0B25BB5",
      "src/puerto_rico/rl/stage_f.py": "C70CC3F53E71173004E4BB5066EDC87D625485E250A44A55A9334AD8B3C027D8",
      "src/puerto_rico/rl/stage_f1.py": "D9F91FBFEAFF64DEF4790FD3F24B11016CE9B1B29FED70101D71B2A405F04B9E",
      "src/puerto_rico/rl/stage_f10.py": "CDC6965CFA78B4BD64D8F22C5733A6400A0E12E0D62518E836A8CD08A58FA8B3",
      "src/puerto_rico/rl/stage_f11.py": "3711304C725A2B95616AF047A996982E119E45CAC44257700FAD7EAC7D4FDD78",
      "src/puerto_rico/rl/stage_f11_eval.py": "730FE6FAB82107D854310CC38F44350967BB005C8ED720AA7B1A6F22D1546F5A",
      "src/puerto_rico/rl/stage_f12.py": "FDF63C29A236ED347A8CE4FE63F66A44281A08C549ADB500607C6F5C72E060BC",
      "src/puerto_rico/rl/stage_f13.py": "CDEEFD96E3AF29520BD607D3A7C3B94124BA6F78770CFC218F3946971E2703B0",
      "src/puerto_rico/rl/stage_f14.py": "EE374CB6A9261A642E4F91367E2EF3375C5A610C0BE5C8111810EA1D024BF21D",
      "src/puerto_rico/rl/stage_f1_benchmark.py": "BF1711CE7A017844EE0C3CF74023A87753E4F4CD8655B1D2079B1AB2ED1CCD63",
      "src/puerto_rico/rl/stage_f1_scenarios.py": "D5F54874482DB2F4460EBF81DB6E12F45E2529DAA983AF1BCE483AF05C28A251",
      "src/puerto_rico/rl/stage_f2.py": "470B9C7A0E063C324E38E5612F7320438373CA69214D6D7A27913584AC87C0EE",
      "src/puerto_rico/rl/stage_f2_eval.py": "1173BB7ED8A57EB8E1EC0DE114C212AFA157215DB56648C5AC17C678E50A8941",
      "src/puerto_rico/rl/stage_f3.py": "08489B64FBCBAEBC166FED41BFD113E3CE9F7295EBDEA736A7CE8A260A84A3BC",
      "src/puerto_rico/rl/stage_f4.py": "6278C72D3E46372CBE65F67E0E292C38F736149DF41F5B3D1CE6DAA63415AE11",
      "src/puerto_rico/rl/stage_f4_eval.py": "58DCA1BC2B4E88AAE2CB82874887E5FD6A79E7028DA7A1DBB306BEECE678492F",
      "src/puerto_rico/rl/stage_f5.py": "102E0A3B45235C9D5EFF2B0D7AB0826AE4309165AD07444B73BD4DB184187957",
      "src/puerto_rico/rl/stage_f6.py": "899CBAD961E99EF01E6C2DF09FDCDA63C1B7C9B423A81BE3F751B22DC4B22F15",
      "src/puerto_rico/rl/stage_f7.py": "A8C09FC0CC9E7323BFFAD3245963B1AC049712614FA5894768D8614D9D9E5B59",
      "src/puerto_rico/rl/stage_f7_eval.py": "0DF046A4D9A00DC11AE5EAEC7237B4F7582B8A78EDA287D2A05D4E83556D4BC0",
      "src/puerto_rico/rl/stage_f_eval.py": "E405F77D234836AA4C1E4B2BA998879AB2A994319777DF367DA2C658AE5E21F5",
      "src/puerto_rico/rl/vector_env.py": "9ED6853BEFBE608B6B7F8982E02F62FC63866BFEBC4E2E51E243B65440DEEB66",
      "src/puerto_rico/server/__init__.py": "50336E6BEA8C4F321746E47992C91F12636A934C9D0195966ED2E0069FFA1F26",
      "src/puerto_rico/server/api.py": "15B368B4175D2331243C71A806FB75E7F32B3F76CB29A7EA7B4CF14B0D54C124",
      "src/puerto_rico/server/app.py": "B226A118AB1F2085EBF651EB7E44B6C8C698CCFBE095E3D735FE3E62A0968187",
      "src/puerto_rico/server/frozen_policy.py": "65E2B93A5871660BDD4DFB1153FA84F1F0395C31CD4C0CF51A880F9B05568DD9",
      "src/puerto_rico/server/human_api.py": "A64FCAD6CCFFDD4D7341E63DEEBD0B0DCE7B4D13ABCD9BFA32210F2FA7377ACF",
      "src/puerto_rico/server/human_session.py": "2C77153468C639AB7EF29710C9DFFE0EE41A85D3F23B1CF8731663AE399FA253",
      "src/puerto_rico/server/schemas.py": "D87B5FC874970AF300946541E1F2E6EECCED63B58A3D8052662583DA2F851AC2",
      "src/puerto_rico/server/session_journal.py": "3850BE20BF49319ED14CA4C99F465E81EC90E058FE089E0FD46FB7BEADB4FCB6",
      "tests/training/f25_legacy_compat.py": "6B46307A12A9B0E7E3D16003404520B2C65728D87921A1B7BD2626BE93CF447D",
      "tests/training/f27_legacy_web_compat.py": "A005040C56F5FD6B8F40F7884A3E69B8B0FDFAC7C98A6454F9EBF85D5E5A3894",
      "tests/training/test_stage_f25_evaluation.py": "316A9E20AED616726DFAEFEDFDD12C6F06B49F86A25AF4670551E628DC9B67DE",
      "tests/training/test_stage_f25_training.py": "76590597CC0DF0B855F1F4473655B00E821D4F3639B08103F6E3C681F100AD77",
      "tests/training/test_stage_f26_evaluation.py": "B8ADD4D24C647D3BAE15D69D45BC3D7D6A92ADBB5D77451B5C71CAA3B024EF06",
      "tests/training/test_stage_f27_evaluation.py": "59420B0FCAA698533D5E9329C7CC0E0D2CBA3073D2D43214F5ACB136F9C44628",
      "tests/training/test_stage_f27_training.py": "2BAC912B7F6925C32EDF932E846648FF43420F45E841C22C3EB2E52AB96D9EC7",
      "tests/training/test_stage_f28_evaluation.py": "DCE4ECBF099B49F9FE62218ADD55CE6471CC3BBC4D1C60B89CC3E6210D5C4636",
      "tests/training/test_stage_f28_training.py": "2822B523045673D0EE176DB9C435D997E0793BDDE1E6D37A41F3A25199455DF9",
      "tests/training/test_stage_f29.py": "AE73CA91E62207013B33D471873C879C86332EF627A495BB311672506D8DB788",
      "tests/training/test_stage_f30_evaluation.py": "0455D301C254DBA800EE32CA5DEE0F7991ECB98F1662D766AE49A31AF0FC1D92",
      "tests/training/test_stage_f30_training.py": "8592946E51D6CE558E290DC5BFD78EBAC0291C115DC18321C1B71B86AF26E7DF",
      "tests/training/test_stage_f30_weighting.py": "BA5261DCBBC12C273512075B1F2F8F8BB44A32B5B8B4BD9BBD3BBE8D2AE56ACB",
      "tests/training/test_stage_f30r_evaluation.py": "DBFE48DDDBDB45B0D7FE8B3A7ABCE7424F73528D9A9FE6306F269AB545B1A855",
      "tests/training/test_stage_f30r_runtime.py": "7417E895F3DE5384F58184863C5D54112E29846F7034F9ECE29D005FFEDD4F2E",
      "tests/training/test_stage_f30r_training.py": "A7E513C4D47496126E2CBE597C4C6CADC526A746845C3A038DC81B59C02BE616",
      "tests/training/test_stage_f30r_weighting.py": "30143C2C17551225F54464E1D46B022EAF68D26E40F2A52A58A8B3A9064DD0F6",
      "tests/training/test_stage_f31_evaluation.py": "68F3F6DA344DB88B2BBCE50E3FF76615DDE37430C453C145CAC822CA2B6CF422",
      "tests/training/test_stage_f31_runtime.py": "03028425CB2605C38F74E0E4C7DB4EE907BDE36EEE9485F3DFF1FCE4ED007A76",
      "tests/training/test_stage_f31_training.py": "284202F1956DD32A1E35B3F01D66330A17B53631AFC12856AA0A7D283D1904A1",
      "tests/training/test_stage_f31_weighting.py": "A161005942110D449940791E8D926436C044C734C07F11BC1875D18D03701D97",
      "tests/training/test_training_runtime_safety.py": "97801FFEB59B2592F50327B60F2874A1A8ACF42B96E1102EBA64D61BEF1B420C",
      "tests/training/test_training_window_safety.py": "40F337632B0FBF815CCF8787878AA86C231283EF95DB70D8DDE555C355DAF0CD"
    },
    "origin_source_sha256": "DCF2933BE9FEA018D64CC8473213EB76D0BD6AB21E9E23E140CC011C558BD4D2",
    "protocol": "stage_f31_role_only_parent_anchor_v1",
    "runtime": {
      "numpy": "2.4.1",
      "python": "3.14.2 (tags/v3.14.2:df79316, Dec  5 2025, 17:18:21) [MSC v.1944 64 bit (AMD64)]",
      "torch": "2.9.1+cpu"
    }
  },
  "stage": "G5",
  "status": "PASS"
}
```
维护检查：f31_phase_boundary_35c29496.json；SHA256=34C9258B25EC48A354589010D23C3057712B6BCE17730260113F2380FC33FA96
```json
{"command": ["python", "-m", "pytest", "tests/training/test_stage_f31_training.py", "-k", "phase_lease or ten_run_barriers or local_blob_gate", "-q", "--maxfail=1", "--basetemp", "runs/f31_phase_boundary_tmp", "-o", "cache_dir=runs/f31_targeted_cache"], "ended_at": 1791629096.576378, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_phase_boundary_35c29496.log", "log_sha256": "069F3ED52A8A25C6A048F809AF6A365E8D242E06C1B56404A9A1AEEDE676FB5E", "owner_created_ticks": 134361026907806351, "owner_pid": 68840, "started_at": 1791629091.923229, "survivors": [], "timed_out": false}
```
维护检查：f31_source_gate_2cd4794c.json；SHA256=DBEC0B8F3E190239BDC8F52A80E4795BEB2E2665A0517F58C67F11583DDB7261
```json
{"command": ["python", "runs/engineering_validation/stage_f31/f31_source_gate.py"], "ended_at": 1791636958.0713713, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_source_gate_2cd4794c.log", "log_sha256": "14ED9442A5CBF453FCEC1286A14C0C128FDC142A00E2172E8F74B6B04FEF1165", "owner_created_ticks": 134361105498194098, "owner_pid": 21512, "started_at": 1791636950.982688, "survivors": [], "timed_out": false}
```
维护检查：f31_static_a1_2f2590b1.json；SHA256=0835F529AD22CEF6478A603CEC921264A70E7408940F103EBC6BA01EB68C34C9
```json
{"command": ["python", "-m", "mypy", "scripts/stage_f31.py", "scripts/train_stage_f31.py", "scripts/evaluate_stage_f31.py", "scripts/training_runtime_safety.py", "scripts/training_process_safety.py", "scripts/training_window_safety.py", "--follow-imports=silent", "--cache-dir", "runs/engineering_validation/stage_f31/mypy_cache"], "ended_at": 1791625935.2234159, "exit_code": 1, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_static_a1_2f2590b1.log", "log_sha256": "179D51C44DDB5ED9BC2D2B92081D7E92B739667303B9BAB0AA2C0991E7169563", "owner_created_ticks": 134360995328815615, "owner_pid": 70672, "started_at": 1791625934.0274508, "survivors": [], "timed_out": false}
```
维护检查：f31_static_a2_500f409b.json；SHA256=E77742616015F670D3AEE5731A79DE3FA5BD803CCF61764F59EF1BCC3CA9747B
```json
{"command": ["python", "-m", "mypy", "scripts/stage_f31.py", "scripts/train_stage_f31.py", "scripts/evaluate_stage_f31.py", "scripts/training_runtime_safety.py", "scripts/training_process_safety.py", "scripts/training_window_safety.py", "--follow-imports=silent", "--cache-dir", "runs/engineering_validation/stage_f31/mypy_cache"], "ended_at": 1791626294.7135768, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_static_a2_500f409b.log", "log_sha256": "90377C8FD97127580C93AC5740D596C9EBC9DB94DAFA6560EE11FE16B4460C62", "owner_created_ticks": 134360998924001019, "owner_pid": 22980, "started_at": 1791626293.5243495, "survivors": [], "timed_out": false}
```
维护检查：f31_static_a3_1a7d0b52.json；SHA256=19DEA749C3A00809C08753602E2AE6DDC483AD0B0CB9D65245EABD1593D40723
```json
{"command": ["python", "-m", "mypy", "scripts/stage_f31.py", "scripts/train_stage_f31.py", "scripts/evaluate_stage_f31.py", "scripts/training_runtime_safety.py", "scripts/training_process_safety.py", "scripts/training_window_safety.py", "--follow-imports=silent", "--cache-dir", "runs/engineering_validation/stage_f31/mypy_cache"], "ended_at": 1791626929.854235, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_static_a3_1a7d0b52.log", "log_sha256": "90377C8FD97127580C93AC5740D596C9EBC9DB94DAFA6560EE11FE16B4460C62", "owner_created_ticks": 134361005276969257, "owner_pid": 52428, "started_at": 1791626928.8820088, "survivors": [], "timed_out": false}
```
维护检查：f31_static_a4_04e9f294.json；SHA256=D94DA075C14D5C1526956F66058464D56AB98F16BDE3FE468692EF067688DC9F
```json
{"command": ["python", "-m", "mypy", "scripts/stage_f31.py", "scripts/train_stage_f31.py", "scripts/evaluate_stage_f31.py", "scripts/training_runtime_safety.py", "scripts/training_process_safety.py", "scripts/training_window_safety.py", "--follow-imports=silent", "--cache-dir", "runs/engineering_validation/stage_f31/mypy_cache"], "ended_at": 1791628120.1733263, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_static_a4_04e9f294.log", "log_sha256": "90377C8FD97127580C93AC5740D596C9EBC9DB94DAFA6560EE11FE16B4460C62", "owner_created_ticks": 134361017180402172, "owner_pid": 61908, "started_at": 1791628119.1970875, "survivors": [], "timed_out": false}
```
维护检查：f31_static_final_503de28f.json；SHA256=0CC9D56A02946E983A496F9ACEB708B6A0F29C2B597D12B05148647AED5F865D
```json
{"command": ["python", "-m", "mypy", "scripts/stage_f31.py", "scripts/train_stage_f31.py", "scripts/evaluate_stage_f31.py", "scripts/training_runtime_safety.py", "scripts/training_process_safety.py", "scripts/training_window_safety.py", "--follow-imports=silent", "--cache-dir", "runs/engineering_validation/stage_f31/mypy_cache"], "ended_at": 1791629133.6566057, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_static_final_503de28f.log", "log_sha256": "90377C8FD97127580C93AC5740D596C9EBC9DB94DAFA6560EE11FE16B4460C62", "owner_created_ticks": 134361027315383273, "owner_pid": 61376, "started_at": 1791629132.6484535, "survivors": [], "timed_out": false}
```
维护检查：f31_targeted_a1_ebebf6b2.json；SHA256=6A7F09698C00C65B1241F5EB632C879E88948348C0A2A91556776166893C633C
```json
{"command": ["python", "-m", "pytest", "tests/training/test_stage_f31_weighting.py", "tests/training/test_stage_f31_training.py", "tests/training/test_stage_f31_evaluation.py", "tests/training/test_stage_f31_runtime.py", "-q", "--maxfail=1", "--basetemp", "runs/f31_targeted_a1_tmp", "-o", "cache_dir=runs/f31_targeted_cache"], "ended_at": 1791626208.5126817, "exit_code": 1, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_targeted_a1_ebebf6b2.log", "log_sha256": "03A77FC8FE616A35134E8C35E252AACE6BEA37480F6891A20D745ACE74E35464", "owner_created_ticks": 134360995060629614, "owner_pid": 60600, "started_at": 1791625907.1604464, "survivors": [], "timed_out": false}
```
维护检查：f31_targeted_a2_7978927b.json；SHA256=FFDF32814BB4EFD51CD0302B0AD2A165B18A1CAC12C040F2C0CDA4744006A592
```json
{"command": ["python", "-m", "pytest", "tests/training/test_stage_f31_weighting.py", "tests/training/test_stage_f31_training.py", "tests/training/test_stage_f31_evaluation.py", "tests/training/test_stage_f31_runtime.py", "-q", "--maxfail=1", "--basetemp", "runs/f31_targeted_a2_tmp", "-o", "cache_dir=runs/f31_targeted_cache"], "ended_at": 1791626729.2167437, "exit_code": 1, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_targeted_a2_7978927b.log", "log_sha256": "94E2B1524EE6C2F9E133336EF67FDBDB51A3D3FAEDD9115A38EF4FC233600E3A", "owner_created_ticks": 134360999366812356, "owner_pid": 38588, "started_at": 1791626337.8418622, "survivors": [], "timed_out": false}
```
维护检查：f31_targeted_a3_0f0a4868.json；SHA256=D1271788F6470B4C95AB2F703CCA95DF69D8497EAC40E4879077CD9003E4E7CF
```json
{"command": ["python", "-m", "pytest", "tests/training/test_stage_f31_weighting.py", "tests/training/test_stage_f31_training.py", "tests/training/test_stage_f31_evaluation.py", "tests/training/test_stage_f31_runtime.py", "-q", "--maxfail=1", "--basetemp", "runs/f31_targeted_a3_tmp", "-o", "cache_dir=runs/f31_targeted_cache"], "ended_at": 1791627429.506344, "exit_code": 1, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_targeted_a3_0f0a4868.log", "log_sha256": "F7EBC95312D5CD7B766A19A7FDE57D6BADFD7DFBB027E2738ABE4C0BF19B7367", "owner_created_ticks": 134361005605454675, "owner_pid": 62744, "started_at": 1791626961.6414723, "survivors": [], "timed_out": false}
```
维护检查：f31_targeted_a4_f7da01a0.json；SHA256=725F04F62C22FB3B2FD072B89EF12F496941E8F73600381E533D06344DBB4544
```json
{"command": ["python", "-m", "pytest", "tests/training/test_stage_f31_weighting.py", "tests/training/test_stage_f31_training.py", "tests/training/test_stage_f31_evaluation.py", "tests/training/test_stage_f31_runtime.py", "-q", "--maxfail=1", "--basetemp", "runs/f31_targeted_a4_tmp", "-o", "cache_dir=runs/f31_targeted_cache"], "ended_at": 1791628731.3596032, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_targeted_a4_f7da01a0.log", "log_sha256": "53BC7A76B55D0910130DBD61A18EBA8F1FBAD667F6EC901332F3FE80742467B4", "owner_created_ticks": 134361017914336562, "owner_pid": 40716, "started_at": 1791628192.520772, "survivors": [], "timed_out": false}
```
维护检查：f31_terminal_verify_2afbe7f6.json；SHA256=F713E055E8C7890D11E6BD18A75A1E1603EDFA0632BCE020B52674CDF56FEBD8
```json
{"command": ["C:\\Python\\Python314\\python.exe", "runs/engineering_validation/stage_f31/f31_terminal.py", "verify"], "ended_at": 1791711459.2856326, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_terminal_verify_2afbe7f6.log", "log_sha256": "90F847E2F307EDFB995B4C98C6AE2D07182536A045782259E7F50CE244C10671", "owner_created_ticks": 134361845461303645, "owner_pid": 59316, "started_at": 1791710947.5140626, "survivors": [], "timed_out": false}
```
G1/G5尝试证据：D:\spark\编程练习\波多黎各\runs\ppo_baseline\stage_f31_role_only_parent_anchor\validation_attempts\g1\33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A\identity.json；SHA256=C35DBA0ABADA8D1FA6F9457E95A1422FDDCE2EF3BECB6408C15BA09C111101B9
G1/G5尝试证据：D:\spark\编程练习\波多黎各\runs\ppo_baseline\stage_f31_role_only_parent_anchor\validation_attempts\g1\33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A\progress.json；SHA256=211E659904DEAFE9032E117D9C06168B39FD1CD49B4BCC7CCEBB6CB2BCFFFD55
G1/G5尝试证据：D:\spark\编程练习\波多黎各\runs\ppo_baseline\stage_f31_role_only_parent_anchor\validation_attempts\g1\33FE7F9F5CE45B3CFDFBC129958A9CDC6E94897829F92909926D0333C2E24E2A\result.json；SHA256=9FBB0217FD9C67B2721CAF96122E9AC8DA786EB4EA54A7C90051E4D8ED876A48
G1/G5尝试证据：D:\spark\编程练习\波多黎各\runs\ppo_baseline\stage_f31_role_only_parent_anchor\validation_attempts\g5\77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB\identity.json；SHA256=AC4924A876B49975141BE0FA7E804384151BF2E97328190BBAEE00DA92964D6A
G1/G5尝试证据：D:\spark\编程练习\波多黎各\runs\ppo_baseline\stage_f31_role_only_parent_anchor\validation_attempts\g5\77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB\progress.json；SHA256=57D43C098B8BDFDBB9BBC062223EDB1702C6DD441467AA09F9653C12AB25EAF6
G1/G5尝试证据：D:\spark\编程练习\波多黎各\runs\ppo_baseline\stage_f31_role_only_parent_anchor\validation_attempts\g5\77E9D19DFEB274B4375931EC32704046B62CCF95864DB07342790BD6337A58DB\result.json；SHA256=5086F7A0ACFEEEC259D940C9D218105A3B09A77657280105376DF5A2A00C8767
接续/关闭/维护证据：windows\0001\continuation_01_result.json；SHA256=3926E85557BB7F02A77A62D6966F461EB21D2BE943DBE9D731A5ED2A556A9A04
```json
{
  "at": 1791635808.4888422,
  "attempt": 1,
  "error": "[Errno 2] No such file or directory: 'D:\\\\spark\\\\编程练习\\\\波多黎各\\\\runs\\\\ppo_baseline\\\\stage_f31_role_only_parent_anchor\\\\windows\\\\0001\\\\preflight_attempts\\\\01\\\\result.json'",
  "error_type": "FileNotFoundError",
  "status": "CONTINUATION_NEEDS_AUDIT",
  "traceback": "Traceback (most recent call last):\n  File \"D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f31\\f31_continue.py\", line 28, in <module>\n    assert r.read_json(target/'result.json')['status']=='PASS'\n           ~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^\n  File \"D:\\spark\\编程练习\\波多黎各\\scripts\\stage_f21.py\", line 53, in read_json\n    value = json.loads(path.read_text(encoding=\"utf-8\"))\n                       ~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^\n  File \"C:\\Python\\Python314\\Lib\\pathlib\\__init__.py\", line 787, in read_text\n    with self.open(mode='r', encoding=encoding, errors=errors, newline=newline) as f:\n         ~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\n  File \"C:\\Python\\Python314\\Lib\\pathlib\\__init__.py\", line 771, in open\n    return io.open(self, mode, buffering, encoding, errors, newline)\n           ~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\nFileNotFoundError: [Errno 2] No such file or directory: 'D:\\\\spark\\\\编程练习\\\\波多黎各\\\\runs\\\\ppo_baseline\\\\stage_f31_role_only_parent_anchor\\\\windows\\\\0001\\\\preflight_attempts\\\\01\\\\result.json'\n"
}
```
接续/关闭/维护证据：windows\0001\maintenance_continuation_handoff.json；SHA256=96F0B5C92917B9E72386DE377F523F33A811AF126D006850B477F037A05D057E
```json
{
  "at": 1791636929.69774,
  "g1_complete": true,
  "g1_failed": false,
  "lock_released": true,
  "next_action": "bounded_source_gate_then_standalone_single_all_launch",
  "previous_observer_and_continuation_exited": true,
  "production_updates": 0,
  "registered_survivors": [],
  "repair_opportunity_used": false,
  "root_cause": "orchestrator_result published before final attempt result; continuation read before last atomic publication",
  "source_hash": "C4A4BDD2E4852172AA40FA9B9C81DF15722E7445663FE2124440383F78767DA1",
  "watchdog_survivors": []
}
```
接续/关闭/维护证据：windows\0001\maintenance_continuation_handoff_result.json；SHA256=DFEB5BA08C6D28A9F9D2A20195CBD769CA1B832916CB810634BA7B3E80FECD43
```json
{
  "all_controller": {
    "command": [
      "C:\\Python\\Python314\\python.exe",
      "-u",
      "scripts/train_stage_f31.py",
      "--mode",
      "all",
      "--workers",
      "4"
    ],
    "created_at": 1791637003.5681858,
    "created_ticks": 134361106035681861,
    "direct_spawn_owner_pid": 23780,
    "launched_at": 1791637003.5797203,
    "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f31_role_only_parent_anchor\\windows\\0001\\all_controller.log",
    "pid": 69216,
    "window_id": "0001",
    "window_sha256": "D467DC73D2AFE5732F4ADBBA2612C0B5CEB898016BDB327FF2103504152411E0"
  },
  "at": 1791637050.530129,
  "g1_reexecuted": false,
  "maintenance_only": true,
  "source_commit": "6c0e1d2694d272578c5709a4fec4c2b257be301e",
  "source_unchanged": true,
  "status": "ALL_LAUNCHED"
}
```
接续/关闭/维护证据：windows\0001\exits\69216_1791637003568185.json；SHA256=90E5D549855F09DAEA805845E0DEC10F4D8A82C0C4D2B43B284C03AD6ABF29BF
```json
{
  "artifacts": {
    "failures/fb0e694c518943208d9e2ff717d28f55.json": "6CC353B0DE41587FE3EB60C45727152328A49A9A88CEB41DED997738A5517544"
  },
  "created_at": 1791637003.5681858,
  "mode": "all",
  "outcome": "ERROR",
  "pid": 69216,
  "recorded_at": 1791709170.3773353,
  "result": {
    "at": 1791709170.3557146,
    "error": "'NoneType' object has no attribute 'load_state_dict'",
    "error_type": "AttributeError",
    "learning_evidence_status": "NOT_ASSESSED",
    "status": "NEEDS_HANDOFF",
    "traceback": "Traceback (most recent call last):\n  File \"D:\\spark\\编程练习\\波多黎各\\scripts\\train_stage_f31.py\", line 3009, in main\n    result = run_all(root, args.workers)\n  File \"D:\\spark\\编程练习\\波多黎各\\scripts\\train_stage_f31.py\", line 2846, in run_all\n    summary = evaluation.summarize_complete(root)\n  File \"D:\\spark\\编程练习\\波多黎各\\scripts\\evaluate_stage_f31.py\", line 973, in summarize_complete\n    mechanism = same_state_mechanism(root)\n  File \"D:\\spark\\编程练习\\波多黎各\\scripts\\evaluate_stage_f31.py\", line 1052, in same_state_mechanism\n    load_checkpoint(path, model, None, config)\n    ~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^^^^^^^^^^\n  File \"D:\\spark\\编程练习\\波多黎各\\src\\puerto_rico\\rl\\ppo.py\", line 460, in load_checkpoint\n    optimizer.load_state_dict(payload[\"optimizer_state\"])\n    ^^^^^^^^^^^^^^^^^^^^^^^^^\nAttributeError: 'NoneType' object has no attribute 'load_state_dict'\n",
    "window_id": "0001"
  },
  "window_hash": "D467DC73D2AFE5732F4ADBBA2612C0B5CEB898016BDB327FF2103504152411E0",
  "window_id": "0001"
}
```
接续/关闭/维护证据：windows\0001\engineering_watchdog_exit.json；SHA256=6F1621C1A3A7E5EA014B86E286B91574BA13EADA24E19733DC5BD14475201329
```json
{
  "created_ticks": 134360995050884592,
  "ended_at": 1791710780.3696709,
  "error": null,
  "pid": 53280,
  "survivors": [],
  "window_id": "0001",
  "window_sha256": "D467DC73D2AFE5732F4ADBBA2612C0B5CEB898016BDB327FF2103504152411E0"
}
```
接续/关闭/维护证据：windows\0001\terminal_maintenance_change_before.json；SHA256=98F32671B0A60A2BD082633AFB6E2CC5117A553277C220524487AC3CFFB97459
```json
{
  "recorded_at": 1791710817.7919428,
  "reason": "Review terminal helper for truthful NEEDS_HANDOFF delivery; no execution-source change, no controller restart or scientific recalculation",
  "original_helper_path": "runs\\engineering_validation\\stage_f31\\f31_terminal.py",
  "preserved_original": "runs\\engineering_validation\\stage_f31\\terminal_before_handoff_delivery.py",
  "original_sha256": "1CC16F8144F91790D56EDA8FB76CECE5F5C9ECB5905880BE4FACBCC08093C480",
  "execution_status_sha256": "3B47445ED4800BB28FB37B25A00460105C014B9D0B8EC2C047DC817A62F8F733",
  "science_source_sha256": "C4A4BDD2E4852172AA40FA9B9C81DF15722E7445663FE2124440383F78767DA1"
}
```

## Git与安全
分支codex/stage-f31-role-only-anchor；源码与报告分别提交；33历史未跟踪保留，main/Tag/H1/冠军未修改。
模型和运行产物本地保存，不因Git提交获得远程备份。报告commit、远程状态和最终退出复核见delivery_receipt/postcheck。
```json
{
  "READY_FOR_FORMAL.json": "1900B4DFF125372E06E8BCD5FF2059F7CA829E8C528489ED5E35BE2542427831",
  "budget.json": "8BE5AFF16B54F9A2952A51D398FCC7ADE4F89855D8BDCB4DE88EC0403AD89320",
  "endpoint_models.json": "06A3E623C19DF6E200F25E483CC626260EB7F7DFFD48658450A88F808425695A",
  "execution_status.json": "3B47445ED4800BB28FB37B25A00460105C014B9D0B8EC2C047DC817A62F8F733",
  "frozen_plan.json": "2C1238CFF6ACD50C999A1980B49C9A40DF7A3A376A697B65FDB02DD9AE2BF52C",
  "input_manifest.json": "F30BCD787AD68734F800FAFE0680B74878FB0F242C1CB91FD7DC15AD1072F995",
  "local_backup.json": "FE972E68FD457017F9B5CAC17270340D7A5CEC933D3354EAFF9D2F015F7C0ED8",
  "manifest.json": "EB4F12DF9E2490A3A691D5F7405DD46BB84F006410A34AABA1D71D5EBDDD52F0",
  "pilot_summary.json": "2BCFDAB47EF256CBC9608B1F7F8136D74130B1D14FEE2AB2E8DE6B4FD323700A",
  "seed_manifest.json": "9F810D5EC750BB3F570ABF107E4128A2EEB67B6009A749291C81E87024D9FB0D",
  "source_manifest.json": "C4A4BDD2E4852172AA40FA9B9C81DF15722E7445663FE2124440383F78767DA1",
  "training_summary.json": "559B14B673906A617812647EF56163FCF9ED57E472D8333D9A321B50E75F85A8",
  "validation_g1.json": "9FBB0217FD9C67B2721CAF96122E9AC8DA786EB4EA54A7C90051E4D8ED876A48",
  "validation_g5.json": "5086F7A0ACFEEEC259D940C9D218105A3B09A77657280105376DF5A2A00C8767"
}
```
关闭凭证：
```json
{
  "ended_at": 1791709172.3101337,
  "execution_status_hash": "3B47445ED4800BB28FB37B25A00460105C014B9D0B8EC2C047DC817A62F8F733",
  "lock_released": true,
  "registered_processes": 1240,
  "safe_to_sleep": true,
  "status": "NEEDS_HANDOFF",
  "survivors": [],
  "window_hash": "D467DC73D2AFE5732F4ADBBA2612C0B5CEB898016BDB327FF2103504152411E0",
  "window_id": "0001",
  "window_result_sha256": null
}
```
全部固定任务完成后没有下一实验；未完成时缺口由上述计数确定，恢复需要新的明确执行授权。
