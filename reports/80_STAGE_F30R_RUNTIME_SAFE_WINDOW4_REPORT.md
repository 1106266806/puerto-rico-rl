# F30R：角色加权父策略约束长程对照——第四执行窗口报告

执行状态 **COMPLETE**；证据标签 **NO_SUPPORTED_ROLE_WEIGHTED_ANCHOR_REPAIR**；promotion_status=NOT_AUTHORIZED。
U为全决策等权0.10父策略KL，W角色选择原始权重4、其他1，完整rollout均值归一化1。
两臂20%冻结池、lr0.000075，各从原F21 r0A及完整Adam初始化，正式524288样本。
平均权重相同不保证实际KL损失/梯度相同；W减弱其他决策相对约束，父模型不是正确答案。

## 结论与解释

本轮未建立角色加权约束改善保留的证据：W-U的22桌主指标为-0.003157 [-0.036932,+0.029198]，未达到预设0.10且区间下界大于0的门槛。
三个重复的保留改善为[-0.00615530303030303, 0.019412878787878788, -0.022727272727272728]，仅一个为正，未通过至少两个为正的一致性门槛。
模型池六桌W-U为-0.157986 [-0.218171,-0.093750]，区间整体为负，并未通过下界至少-0.10的非劣门槛。
U、W均在模型池桌上优于原父模型；这份收益与角色加权相对等权的收益是不同比较。
最终标签NO_SUPPORTED_ROLE_WEIGHTED_ANCHOR_REPAIR。结论范围限定于本轮beta0.10、角色原始权重4、完整rollout均值1及524288样本方案。

|比较|22非POOL排名改善及95%区间|六POOL排名改善及95%区间|28桌宏平均及95%区间|
|---|---|---|---|
|W_minus_U|-0.003157 [-0.036932,+0.029198]|-0.157986 [-0.218171,-0.093750]|-0.036334 [-0.067711,-0.005208]|
|W_minus_PARENT|+0.016098 [-0.024621,+0.056818]|+0.850116 [+0.728573,+0.965871]|+0.194816 [+0.154886,+0.233389]|
|U_minus_PARENT|+0.019255 [-0.008527,+0.046086]|+1.008102 [+0.878472,+1.120949]|+0.231151 [+0.193948,+0.262897]|

排名改善=基线排名-候选排名，正值代表更好；单位为排名位置，不能解释成胜率百分点。
所有方法比较先配对四座位，再同时重采样三个训练重复和24个seed，桌型等权，10000次抽样共用seed30030。单个固定终点绝对区间仅重采样seed。

### M2与X01
M2的W-U为-0.093750 [-0.302083,+0.156250]；W-PARENT为+0.020833 [-0.204948,+0.284722]。
X01的W-U为+0.072917 [-0.083333,+0.218750]；W-PARENT为-0.034722 [-0.197917,+0.142361]。
这两个保护桌的W-PARENT区间仍不足以通过预设非劣门槛，不宣称原保留缺口已经修复。

### 同局面机制检查
|父轨迹桌|角色KL U均值|角色KL W均值|其他决策KL U均值|其他决策KL W均值|角色动作改变率U|角色动作改变率W|
|---|---:|---:|---:|---:|---:|---:|
|M2_SSS|0.039656|0.033190|0.006169|0.011382|8.89%|9.52%|
|X01|0.069286|0.040045|0.003699|0.006583|14.57%|10.86%|
|M1_RRR|0.057987|0.048567|0.011469|0.019065|15.96%|13.62%|
|D03|0.123877|0.088130|0.007468|0.015111|31.80%|26.54%|

上表对三个训练重复等权取均值，来自固定四桌、两个既有seed的8个父来源四座位分片，复用32局共同比较状态；没有生成新游戏。
M2角色KL在两个重复下降、一个上升；X01也为两个下降、一个上升。两桌其他决策KL在三个重复均上升。角色KL变小不能直接推出确定性角色选择分歧更少或获胜能力保留。
这与权重归一化后降低其他决策相对约束的设计相容，但不足以证明这种变化造成了池桌损失。本轮没有测量训练梯度冲突或完整历史访问分布。
24seed方法比较仍为探索性证据，机制仅两个复用seed；不据此晋级、替换H1或自动训练下一方案。

### 独立核验
先重跑正式统计并与summary逐字节一致，再从4704原始分片独立构建(7,28,24,4)数组，以bootstrap重复次数权重进行另一种计算。
575个区间和784个绝对点估计均在1e-12容差内一致，无新增游戏或训练。
独立证据：D:\spark\编程练习\波多黎各\runs\ppo_baseline\stage_f30r_role_weighted_parent_anchor\windows\0004\independent_statistics_audit.json，SHA256=FB9A1681CCF003D02D96534128316208DAF0BFBE476D64B3A0DCA97240186AAB
独立辅助脚本首轮误引用rank_ci字段，失败日志保留；改为实际mean_rank_ci后完整重验通过。这是维护检查问题，生产G1/G5和结果没有改动。
工程完整性与科学收益分别评判：本次实验COMPLETE，收益标签为未支持修复。

## 时间、安全与数量

- 首次实施UTC / 北京时间：2026-10-08T17:09:57.661+00:00 / 2026-10-09T01:09:57.661+08:00
- 窗口开始：2026-10-10T02:41:54.567+00:00 / 2026-10-10T10:41:54.567+08:00；内部安全监督边界（非用户交付截止）：2026-10-11T02:41:54.427+00:00 / 2026-10-11T10:41:54.427+08:00
- 计算关闭：2026-10-10T06:01:50.440+00:00 / 2026-10-10T14:01:50.440+08:00；报告生成：2026-10-10T06:24:06.747+00:00 / 2026-10-10T14:24:06.747+08:00
- 总墙钟：132712.779082秒；四窗口合计（含暂停）实际时间。
- 本窗口墙钟11995.872782秒；暂停间隔69805.396646秒；四窗口排除暂停墙钟62907.382436秒。
- worker完整累计活动秒数未独立量测，null；可计量rollout/PPO/checkpoint秒数分别列出。
- 正式控制器、worker、验证进程及watchdog已核验退出，锁已释放；交付维护进程最后另行复核。

|集合|样本|update|分片|局数|
|---|---:|---:|---:|---:|
|PILOT|196608|96|—|1223训练对局|
|FORMAL|3145728|1536|—|19665训练对局|
|calibration|—|—|504/504|2016|
|evaluation|—|—|4704/4704|18816|

## 六运行、课程与完整update曲线

|运行|样本|update|角色样本|池比例|rollout秒|PPO及诊断秒|保存秒|
|---|---:|---:|---:|---:|---:|---:|---:|
|s0U|524288|256|52834|0.19875144958496094|7953.968658600934|1085.8317671001423|64.54832459939644|
|s0W|524288|256|53173|0.1987762451171875|7882.168888301123|1077.1110984013649|65.33105830010027|
|s1U|524288|256|52740|0.20183753967285156|7908.805907100439|1080.2647794004297|64.78310649853665|
|s1W|524288|256|53271|0.1985912322998047|7924.823816800024|1075.7387857992435|64.12038939958438|
|s2U|524288|256|52755|0.1987762451171875|7628.83658840158|1042.5465461002896|63.74053589964751|
|s2W|524288|256|53008|0.20176315307617188|7643.034262699075|1037.3751912993612|63.833086100174114|

[
  {
    "kind": "PILOT",
    "run": "s0U",
    "samples": 32768,
    "updates": 16,
    "role_samples": 3399,
    "buckets": {
      "ANCHOR_HISTORICAL": 6163,
      "STRATEGIC_DUAL": 5802,
      "MIXED_STRATEGIC_EXPERT": 8414,
      "EXPERT_CONTROL": 4067,
      "CONVERSION_CHALLENGE": 2203,
      "FROZEN_POOL": 6119
    },
    "worker_active_seconds": null,
    "rollout_seconds": 511.1423709001392,
    "ppo_seconds": 66.14445939997677,
    "checkpoint_seconds": 1.9900086000561714,
    "checkpoint_sha256": "841E67925820DA732B7D89CAEDD5679436D2876E61BB2C253E9F993C06E9323E",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 1.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 2.158822800265625,
    "completed_games": 205,
    "full_curriculum_distribution": {
      "total_samples": 32768,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 53,
          "sample_count": 6163,
          "percentage_training": 0.188079833984375,
          "learner_seats": {
            "0": 13,
            "1": 14,
            "2": 13,
            "3": 13
          },
          "composition_counts": {
            "D0+A+B": 8,
            "D0+A+C": 8,
            "D0+B+C": 8,
            "A+B+C": 8,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 7
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 35,
          "sample_count": 5802,
          "percentage_training": 0.17706298828125,
          "learner_seats": {
            "0": 8,
            "1": 8,
            "2": 9,
            "3": 10
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 6,
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 5
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 47,
          "sample_count": 8414,
          "percentage_training": 0.25677490234375,
          "learner_seats": {
            "0": 13,
            "1": 12,
            "2": 11,
            "3": 11
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 11,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 5,
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 23,
          "sample_count": 4067,
          "percentage_training": 0.124114990234375,
          "learner_seats": {
            "0": 5,
            "1": 6,
            "2": 6,
            "3": 6
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 6,
            "SLD_v3+QB_v3+D0": 6,
            "SLD_v3+HHE_v3+D0": 6,
            "QB_v3+HHE_v3+D0": 5
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 13,
          "sample_count": 2203,
          "percentage_training": 0.067230224609375,
          "learner_seats": {
            "0": 4,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "S_NEW+D0+A": 5,
            "S_OLD+D0+B": 4,
            "S_NEW+D0+C": 4
          }
        },
        "FROZEN_POOL": {
          "episode_count": 38,
          "sample_count": 6119,
          "percentage_training": 0.186737060546875,
          "learner_seats": {
            "0": 10,
            "1": 9,
            "2": 10,
            "3": 9
          },
          "composition_counts": {
            "P0+P0+P0": 10,
            "P1+P1+P1": 10,
            "P2+P2+P2": 9,
            "P0+P1+P2": 9
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 579.2768389001722
  },
  {
    "kind": "PILOT",
    "run": "s0W",
    "samples": 32768,
    "updates": 16,
    "role_samples": 3423,
    "buckets": {
      "ANCHOR_HISTORICAL": 6236,
      "STRATEGIC_DUAL": 5990,
      "MIXED_STRATEGIC_EXPERT": 8538,
      "EXPERT_CONTROL": 3623,
      "CONVERSION_CHALLENGE": 2180,
      "FROZEN_POOL": 6201
    },
    "worker_active_seconds": null,
    "rollout_seconds": 514.0127524001291,
    "ppo_seconds": 68.90594080009032,
    "checkpoint_seconds": 2.0780479999957606,
    "checkpoint_sha256": "EA40E24D947126C10598646E66E63A4CB630D83BF8C896442700804A3DCBD551",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 4.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 2.3967092998791486,
    "completed_games": 202,
    "full_curriculum_distribution": {
      "total_samples": 32768,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 53,
          "sample_count": 6236,
          "percentage_training": 0.1903076171875,
          "learner_seats": {
            "0": 13,
            "1": 14,
            "2": 13,
            "3": 13
          },
          "composition_counts": {
            "D0+A+B": 8,
            "D0+A+C": 8,
            "D0+B+C": 8,
            "A+B+C": 8,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 7
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 35,
          "sample_count": 5990,
          "percentage_training": 0.18280029296875,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 8,
            "3": 9
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 6,
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 5
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 46,
          "sample_count": 8538,
          "percentage_training": 0.26055908203125,
          "learner_seats": {
            "0": 12,
            "1": 11,
            "2": 11,
            "3": 12
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 11,
            "S_NEW+SLD_v3+QB_v3": 5,
            "S_OLD+QB_v3+HHE_v3": 5,
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 22,
          "sample_count": 3623,
          "percentage_training": 0.110565185546875,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 5,
            "3": 5
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 6,
            "SLD_v3+QB_v3+D0": 6,
            "SLD_v3+HHE_v3+D0": 5,
            "QB_v3+HHE_v3+D0": 5
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 12,
          "sample_count": 2180,
          "percentage_training": 0.0665283203125,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "S_NEW+D0+A": 4,
            "S_OLD+D0+B": 4,
            "S_NEW+D0+C": 4
          }
        },
        "FROZEN_POOL": {
          "episode_count": 38,
          "sample_count": 6201,
          "percentage_training": 0.189239501953125,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 11,
            "3": 9
          },
          "composition_counts": {
            "P0+P0+P0": 10,
            "P1+P1+P1": 10,
            "P2+P2+P2": 9,
            "P0+P1+P2": 9
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 584.9967412002152
  },
  {
    "kind": "PILOT",
    "run": "s1U",
    "samples": 32768,
    "updates": 16,
    "role_samples": 3360,
    "buckets": {
      "ANCHOR_HISTORICAL": 5951,
      "STRATEGIC_DUAL": 5999,
      "MIXED_STRATEGIC_EXPERT": 8654,
      "EXPERT_CONTROL": 4109,
      "CONVERSION_CHALLENGE": 2055,
      "FROZEN_POOL": 6000
    },
    "worker_active_seconds": null,
    "rollout_seconds": 518.9301579998573,
    "ppo_seconds": 65.82731729978696,
    "checkpoint_seconds": 1.9851746001513675,
    "checkpoint_sha256": "C42469650B0F03FB70298F987243181BAB1D0DC23BF77276F391CAE3D9E76B92",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 1.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 2.3698754000943154,
    "completed_games": 205,
    "full_curriculum_distribution": {
      "total_samples": 32768,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 50,
          "sample_count": 5951,
          "percentage_training": 0.181610107421875,
          "learner_seats": {
            "0": 11,
            "1": 14,
            "2": 13,
            "3": 12
          },
          "composition_counts": {
            "D0+A+B": 8,
            "D0+A+C": 7,
            "D0+B+C": 7,
            "A+B+C": 7,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 7
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 38,
          "sample_count": 5999,
          "percentage_training": 0.183074951171875,
          "learner_seats": {
            "0": 11,
            "1": 9,
            "2": 9,
            "3": 9
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 7,
            "S_NEW+S_NEW+S_NEW": 7,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 49,
          "sample_count": 8654,
          "percentage_training": 0.26409912109375,
          "learner_seats": {
            "0": 13,
            "1": 11,
            "2": 12,
            "3": 13
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 11,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 6,
            "S_NEW+QB_v3+HHE_v3": 11,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 23,
          "sample_count": 4109,
          "percentage_training": 0.125396728515625,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 5,
            "3": 6
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 6,
            "SLD_v3+QB_v3+D0": 6,
            "SLD_v3+HHE_v3+D0": 6,
            "QB_v3+HHE_v3+D0": 5
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 12,
          "sample_count": 2055,
          "percentage_training": 0.062713623046875,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "S_NEW+D0+A": 4,
            "S_OLD+D0+B": 4,
            "S_NEW+D0+C": 4
          }
        },
        "FROZEN_POOL": {
          "episode_count": 37,
          "sample_count": 6000,
          "percentage_training": 0.18310546875,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 10,
            "3": 9
          },
          "composition_counts": {
            "P0+P0+P0": 10,
            "P1+P1+P1": 9,
            "P2+P2+P2": 9,
            "P0+P1+P2": 9
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 586.7426498997957
  },
  {
    "kind": "PILOT",
    "run": "s1W",
    "samples": 32768,
    "updates": 16,
    "role_samples": 3366,
    "buckets": {
      "ANCHOR_HISTORICAL": 6126,
      "STRATEGIC_DUAL": 6096,
      "MIXED_STRATEGIC_EXPERT": 8648,
      "EXPERT_CONTROL": 2138,
      "CONVERSION_CHALLENGE": 3682,
      "FROZEN_POOL": 6078
    },
    "worker_active_seconds": null,
    "rollout_seconds": 501.26054880023,
    "ppo_seconds": 67.88544830004685,
    "checkpoint_seconds": 2.111481600208208,
    "checkpoint_sha256": "D06E7A52C73BEF632F94741056A26646AF773D863BE08896649628CEE2FEBEF7",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 4.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 2.2636895996984094,
    "completed_games": 201,
    "full_curriculum_distribution": {
      "total_samples": 32768,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 49,
          "sample_count": 6126,
          "percentage_training": 0.18695068359375,
          "learner_seats": {
            "0": 12,
            "1": 13,
            "2": 12,
            "3": 12
          },
          "composition_counts": {
            "D0+A+B": 7,
            "D0+A+C": 7,
            "D0+B+C": 7,
            "A+B+C": 7,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 7
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 37,
          "sample_count": 6096,
          "percentage_training": 0.18603515625,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 9,
            "3": 10
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 7,
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 47,
          "sample_count": 8648,
          "percentage_training": 0.263916015625,
          "learner_seats": {
            "0": 13,
            "1": 11,
            "2": 11,
            "3": 12
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 11,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 5,
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 12,
          "sample_count": 2138,
          "percentage_training": 0.06524658203125,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 3,
            "QB_v3+HHE_v3+D0": 3
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 23,
          "sample_count": 3682,
          "percentage_training": 0.11236572265625,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 6,
            "3": 5
          },
          "composition_counts": {
            "S_NEW+D0+A": 8,
            "S_OLD+D0+B": 8,
            "S_NEW+D0+C": 7
          }
        },
        "FROZEN_POOL": {
          "episode_count": 37,
          "sample_count": 6078,
          "percentage_training": 0.18548583984375,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 10,
            "3": 9
          },
          "composition_counts": {
            "P0+P0+P0": 10,
            "P1+P1+P1": 9,
            "P2+P2+P2": 9,
            "P0+P1+P2": 9
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 571.2574787004851
  },
  {
    "kind": "PILOT",
    "run": "s2U",
    "samples": 32768,
    "updates": 16,
    "role_samples": 3432,
    "buckets": {
      "ANCHOR_HISTORICAL": 7295,
      "STRATEGIC_DUAL": 6173,
      "MIXED_STRATEGIC_EXPERT": 8862,
      "EXPERT_CONTROL": 2174,
      "CONVERSION_CHALLENGE": 2035,
      "FROZEN_POOL": 6229
    },
    "worker_active_seconds": null,
    "rollout_seconds": 474.94303889991716,
    "ppo_seconds": 67.80493859993294,
    "checkpoint_seconds": 1.8967892000218853,
    "checkpoint_sha256": "E7173BCEB2A2437E9F19C31BE0222639727A7633692504AEA9D890C27412862A",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 1.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 2.160159600083716,
    "completed_games": 207,
    "full_curriculum_distribution": {
      "total_samples": 32768,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 65,
          "sample_count": 7295,
          "percentage_training": 0.222625732421875,
          "learner_seats": {
            "0": 16,
            "1": 16,
            "2": 17,
            "3": 16
          },
          "composition_counts": {
            "D0+A+B": 10,
            "D0+A+C": 10,
            "D0+B+C": 9,
            "A+B+C": 9,
            "D0+D0+A": 9,
            "D0+D0+B": 9,
            "D0+D0+C": 9
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 37,
          "sample_count": 6173,
          "percentage_training": 0.188385009765625,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 10,
            "3": 9
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 7,
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 49,
          "sample_count": 8862,
          "percentage_training": 0.27044677734375,
          "learner_seats": {
            "0": 13,
            "1": 12,
            "2": 12,
            "3": 12
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 11,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 6,
            "S_NEW+QB_v3+HHE_v3": 11,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 12,
          "sample_count": 2174,
          "percentage_training": 0.06634521484375,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 3,
            "QB_v3+HHE_v3+D0": 3
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 11,
          "sample_count": 2035,
          "percentage_training": 0.062103271484375,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 2,
            "3": 3
          },
          "composition_counts": {
            "S_NEW+D0+A": 4,
            "S_OLD+D0+B": 4,
            "S_NEW+D0+C": 3
          }
        },
        "FROZEN_POOL": {
          "episode_count": 37,
          "sample_count": 6229,
          "percentage_training": 0.190093994140625,
          "learner_seats": {
            "0": 9,
            "1": 10,
            "2": 9,
            "3": 9
          },
          "composition_counts": {
            "P0+P0+P0": 10,
            "P1+P1+P1": 9,
            "P2+P2+P2": 9,
            "P0+P1+P2": 9
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 544.644766699872
  },
  {
    "kind": "PILOT",
    "run": "s2W",
    "samples": 32768,
    "updates": 16,
    "role_samples": 3382,
    "buckets": {
      "ANCHOR_HISTORICAL": 5912,
      "STRATEGIC_DUAL": 5967,
      "MIXED_STRATEGIC_EXPERT": 8871,
      "EXPERT_CONTROL": 2074,
      "CONVERSION_CHALLENGE": 3657,
      "FROZEN_POOL": 6287
    },
    "worker_active_seconds": null,
    "rollout_seconds": 478.87777939997613,
    "ppo_seconds": 66.44718630006537,
    "checkpoint_seconds": 1.857509600231424,
    "checkpoint_sha256": "2B0FABB0490E14B3862F98B9AE4E3998274D321C2C7AA76175EEFA753E471CAD",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 4.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 2.198098300024867,
    "completed_games": 203,
    "full_curriculum_distribution": {
      "total_samples": 32768,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 50,
          "sample_count": 5912,
          "percentage_training": 0.180419921875,
          "learner_seats": {
            "0": 12,
            "1": 13,
            "2": 12,
            "3": 13
          },
          "composition_counts": {
            "D0+A+B": 8,
            "D0+A+C": 7,
            "D0+B+C": 7,
            "A+B+C": 7,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 7
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 36,
          "sample_count": 5967,
          "percentage_training": 0.182098388671875,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 10,
            "3": 8
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 6,
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 6,
            "S_OLD+S_NEW+C": 6
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 50,
          "sample_count": 8871,
          "percentage_training": 0.270721435546875,
          "learner_seats": {
            "0": 13,
            "1": 12,
            "2": 13,
            "3": 12
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 11,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 6,
            "S_NEW+QB_v3+HHE_v3": 11,
            "S_OLD+SLD_v3+HHE_v3": 11,
            "S_NEW+SLD_v3+HHE_v3": 5
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 12,
          "sample_count": 2074,
          "percentage_training": 0.06329345703125,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 3,
            "QB_v3+HHE_v3+D0": 3
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 22,
          "sample_count": 3657,
          "percentage_training": 0.111602783203125,
          "learner_seats": {
            "0": 6,
            "1": 5,
            "2": 5,
            "3": 6
          },
          "composition_counts": {
            "S_NEW+D0+A": 8,
            "S_OLD+D0+B": 7,
            "S_NEW+D0+C": 7
          }
        },
        "FROZEN_POOL": {
          "episode_count": 37,
          "sample_count": 6287,
          "percentage_training": 0.191864013671875,
          "learner_seats": {
            "0": 9,
            "1": 10,
            "2": 9,
            "3": 9
          },
          "composition_counts": {
            "P0+P0+P0": 10,
            "P1+P1+P1": 9,
            "P2+P2+P2": 9,
            "P0+P1+P2": 9
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 547.1824753002729
  },
  {
    "kind": "FORMAL",
    "run": "s0U",
    "samples": 524288,
    "updates": 256,
    "role_samples": 52834,
    "buckets": {
      "ANCHOR_HISTORICAL": 105037,
      "STRATEGIC_DUAL": 83695,
      "MIXED_STRATEGIC_EXPERT": 146039,
      "EXPERT_CONTROL": 42837,
      "CONVERSION_CHALLENGE": 42477,
      "FROZEN_POOL": 104203
    },
    "worker_active_seconds": null,
    "rollout_seconds": 7953.968658600934,
    "ppo_seconds": 1085.8317671001423,
    "checkpoint_seconds": 64.54832459939644,
    "checkpoint_sha256": "592258C9DEDC2461AF9B2A81278AE74CBDB4090EB0C48D9B95D197EBF4804180",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 1.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 36.625738699687645,
    "completed_games": 3268,
    "full_curriculum_distribution": {
      "total_samples": 524288,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 872,
          "sample_count": 105037,
          "percentage_training": 0.20034217834472656,
          "learner_seats": {
            "0": 222,
            "1": 220,
            "2": 213,
            "3": 217
          },
          "composition_counts": {
            "D0+A+B": 125,
            "D0+A+C": 125,
            "D0+B+C": 125,
            "A+B+C": 125,
            "D0+D0+A": 124,
            "D0+D0+B": 124,
            "D0+D0+C": 124
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 494,
          "sample_count": 83695,
          "percentage_training": 0.1596355438232422,
          "learner_seats": {
            "0": 121,
            "1": 126,
            "2": 126,
            "3": 121
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 83,
            "S_NEW+S_NEW+S_NEW": 83,
            "S_OLD+S_NEW+D0": 82,
            "S_OLD+S_NEW+A": 82,
            "S_OLD+S_NEW+B": 82,
            "S_OLD+S_NEW+C": 82
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 796,
          "sample_count": 146039,
          "percentage_training": 0.2785472869873047,
          "learner_seats": {
            "0": 203,
            "1": 199,
            "2": 196,
            "3": 198
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 177,
            "S_NEW+SLD_v3+QB_v3": 89,
            "S_OLD+QB_v3+HHE_v3": 89,
            "S_NEW+QB_v3+HHE_v3": 177,
            "S_OLD+SLD_v3+HHE_v3": 176,
            "S_NEW+SLD_v3+HHE_v3": 88
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 246,
          "sample_count": 42837,
          "percentage_training": 0.08170509338378906,
          "learner_seats": {
            "0": 61,
            "1": 61,
            "2": 62,
            "3": 62
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 62,
            "SLD_v3+QB_v3+D0": 62,
            "SLD_v3+HHE_v3+D0": 61,
            "QB_v3+HHE_v3+D0": 61
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 233,
          "sample_count": 42477,
          "percentage_training": 0.08101844787597656,
          "learner_seats": {
            "0": 55,
            "1": 57,
            "2": 60,
            "3": 61
          },
          "composition_counts": {
            "S_NEW+D0+A": 78,
            "S_OLD+D0+B": 78,
            "S_NEW+D0+C": 77
          }
        },
        "FROZEN_POOL": {
          "episode_count": 631,
          "sample_count": 104203,
          "percentage_training": 0.19875144958496094,
          "learner_seats": {
            "0": 156,
            "1": 155,
            "2": 161,
            "3": 159
          },
          "composition_counts": {
            "P0+P0+P0": 158,
            "P1+P1+P1": 158,
            "P2+P2+P2": 158,
            "P0+P1+P2": 157
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 9104.348750300473
  },
  {
    "kind": "FORMAL",
    "run": "s0W",
    "samples": 524288,
    "updates": 256,
    "role_samples": 53173,
    "buckets": {
      "ANCHOR_HISTORICAL": 104918,
      "STRATEGIC_DUAL": 84763,
      "MIXED_STRATEGIC_EXPERT": 146176,
      "EXPERT_CONTROL": 41317,
      "CONVERSION_CHALLENGE": 42898,
      "FROZEN_POOL": 104216
    },
    "worker_active_seconds": null,
    "rollout_seconds": 7882.168888301123,
    "ppo_seconds": 1077.1110984013649,
    "checkpoint_seconds": 65.33105830010027,
    "checkpoint_sha256": "80035C45A26F6CC7A1AB0819144A7DF2C980EA84D225576251DB197B2C12B8B9",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 4.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 36.34275169833563,
    "completed_games": 3262,
    "full_curriculum_distribution": {
      "total_samples": 524288,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 878,
          "sample_count": 104918,
          "percentage_training": 0.20011520385742188,
          "learner_seats": {
            "0": 225,
            "1": 223,
            "2": 217,
            "3": 213
          },
          "composition_counts": {
            "D0+A+B": 126,
            "D0+A+C": 126,
            "D0+B+C": 126,
            "A+B+C": 125,
            "D0+D0+A": 125,
            "D0+D0+B": 125,
            "D0+D0+C": 125
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 493,
          "sample_count": 84763,
          "percentage_training": 0.16167259216308594,
          "learner_seats": {
            "0": 124,
            "1": 119,
            "2": 124,
            "3": 126
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 83,
            "S_NEW+S_NEW+S_NEW": 82,
            "S_OLD+S_NEW+D0": 82,
            "S_OLD+S_NEW+A": 82,
            "S_OLD+S_NEW+B": 82,
            "S_OLD+S_NEW+C": 82
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 790,
          "sample_count": 146176,
          "percentage_training": 0.27880859375,
          "learner_seats": {
            "0": 196,
            "1": 197,
            "2": 198,
            "3": 199
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 175,
            "S_NEW+SLD_v3+QB_v3": 88,
            "S_OLD+QB_v3+HHE_v3": 88,
            "S_NEW+QB_v3+HHE_v3": 176,
            "S_OLD+SLD_v3+HHE_v3": 175,
            "S_NEW+SLD_v3+HHE_v3": 88
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 235,
          "sample_count": 41317,
          "percentage_training": 0.07880592346191406,
          "learner_seats": {
            "0": 58,
            "1": 58,
            "2": 60,
            "3": 59
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 59,
            "SLD_v3+QB_v3+D0": 59,
            "SLD_v3+HHE_v3+D0": 59,
            "QB_v3+HHE_v3+D0": 58
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 235,
          "sample_count": 42898,
          "percentage_training": 0.08182144165039062,
          "learner_seats": {
            "0": 60,
            "1": 57,
            "2": 59,
            "3": 59
          },
          "composition_counts": {
            "S_NEW+D0+A": 79,
            "S_OLD+D0+B": 78,
            "S_NEW+D0+C": 78
          }
        },
        "FROZEN_POOL": {
          "episode_count": 635,
          "sample_count": 104216,
          "percentage_training": 0.1987762451171875,
          "learner_seats": {
            "0": 154,
            "1": 163,
            "2": 158,
            "3": 160
          },
          "composition_counts": {
            "P0+P0+P0": 159,
            "P1+P1+P1": 159,
            "P2+P2+P2": 159,
            "P0+P1+P2": 158
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 9024.611045002588
  },
  {
    "kind": "FORMAL",
    "run": "s1U",
    "samples": 524288,
    "updates": 256,
    "role_samples": 52740,
    "buckets": {
      "ANCHOR_HISTORICAL": 104834,
      "STRATEGIC_DUAL": 84157,
      "MIXED_STRATEGIC_EXPERT": 145893,
      "EXPERT_CONTROL": 41598,
      "CONVERSION_CHALLENGE": 41985,
      "FROZEN_POOL": 105821
    },
    "worker_active_seconds": null,
    "rollout_seconds": 7908.805907100439,
    "ppo_seconds": 1080.2647794004297,
    "checkpoint_seconds": 64.78310649853665,
    "checkpoint_sha256": "9C7E67A670514B125DD32B49125303F6A1C7033D9D5DDE56DB1028FE0F66AF22",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 1.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 36.115843299543485,
    "completed_games": 3283,
    "full_curriculum_distribution": {
      "total_samples": 524288,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 883,
          "sample_count": 104834,
          "percentage_training": 0.19995498657226562,
          "learner_seats": {
            "0": 220,
            "1": 223,
            "2": 218,
            "3": 222
          },
          "composition_counts": {
            "D0+A+B": 127,
            "D0+A+C": 126,
            "D0+B+C": 126,
            "A+B+C": 126,
            "D0+D0+A": 126,
            "D0+D0+B": 126,
            "D0+D0+C": 126
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 496,
          "sample_count": 84157,
          "percentage_training": 0.16051673889160156,
          "learner_seats": {
            "0": 122,
            "1": 125,
            "2": 125,
            "3": 124
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 83,
            "S_NEW+S_NEW+S_NEW": 83,
            "S_OLD+S_NEW+D0": 83,
            "S_OLD+S_NEW+A": 83,
            "S_OLD+S_NEW+B": 82,
            "S_OLD+S_NEW+C": 82
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 795,
          "sample_count": 145893,
          "percentage_training": 0.27826881408691406,
          "learner_seats": {
            "0": 200,
            "1": 196,
            "2": 201,
            "3": 198
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 177,
            "S_NEW+SLD_v3+QB_v3": 89,
            "S_OLD+QB_v3+HHE_v3": 89,
            "S_NEW+QB_v3+HHE_v3": 176,
            "S_OLD+SLD_v3+HHE_v3": 176,
            "S_NEW+SLD_v3+HHE_v3": 88
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 239,
          "sample_count": 41598,
          "percentage_training": 0.07934188842773438,
          "learner_seats": {
            "0": 59,
            "1": 60,
            "2": 60,
            "3": 60
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 60,
            "SLD_v3+QB_v3+D0": 60,
            "SLD_v3+HHE_v3+D0": 60,
            "QB_v3+HHE_v3+D0": 59
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 231,
          "sample_count": 41985,
          "percentage_training": 0.08008003234863281,
          "learner_seats": {
            "0": 59,
            "1": 56,
            "2": 58,
            "3": 58
          },
          "composition_counts": {
            "S_NEW+D0+A": 77,
            "S_OLD+D0+B": 77,
            "S_NEW+D0+C": 77
          }
        },
        "FROZEN_POOL": {
          "episode_count": 643,
          "sample_count": 105821,
          "percentage_training": 0.20183753967285156,
          "learner_seats": {
            "0": 162,
            "1": 162,
            "2": 160,
            "3": 159
          },
          "composition_counts": {
            "P0+P0+P0": 161,
            "P1+P1+P1": 161,
            "P2+P2+P2": 161,
            "P0+P1+P2": 160
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 9053.853792999405
  },
  {
    "kind": "FORMAL",
    "run": "s1W",
    "samples": 524288,
    "updates": 256,
    "role_samples": 53271,
    "buckets": {
      "ANCHOR_HISTORICAL": 103935,
      "STRATEGIC_DUAL": 84445,
      "MIXED_STRATEGIC_EXPERT": 146369,
      "EXPERT_CONTROL": 42426,
      "CONVERSION_CHALLENGE": 42994,
      "FROZEN_POOL": 104119
    },
    "worker_active_seconds": null,
    "rollout_seconds": 7924.823816800024,
    "ppo_seconds": 1075.7387857992435,
    "checkpoint_seconds": 64.12038939958438,
    "checkpoint_sha256": "77D1BB3945C4A6334D547684FFC5156767BA21B6EFAF32731E590238B5DFA4D8",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 4.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 35.95954510057345,
    "completed_games": 3290,
    "full_curriculum_distribution": {
      "total_samples": 524288,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 877,
          "sample_count": 103935,
          "percentage_training": 0.1982402801513672,
          "learner_seats": {
            "0": 216,
            "1": 218,
            "2": 223,
            "3": 220
          },
          "composition_counts": {
            "D0+A+B": 126,
            "D0+A+C": 126,
            "D0+B+C": 125,
            "A+B+C": 125,
            "D0+D0+A": 125,
            "D0+D0+B": 125,
            "D0+D0+C": 125
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 505,
          "sample_count": 84445,
          "percentage_training": 0.16106605529785156,
          "learner_seats": {
            "0": 129,
            "1": 125,
            "2": 121,
            "3": 130
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 85,
            "S_NEW+S_NEW+S_NEW": 84,
            "S_OLD+S_NEW+D0": 84,
            "S_OLD+S_NEW+A": 84,
            "S_OLD+S_NEW+B": 84,
            "S_OLD+S_NEW+C": 84
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 800,
          "sample_count": 146369,
          "percentage_training": 0.2791767120361328,
          "learner_seats": {
            "0": 200,
            "1": 202,
            "2": 201,
            "3": 197
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 177,
            "S_NEW+SLD_v3+QB_v3": 89,
            "S_OLD+QB_v3+HHE_v3": 89,
            "S_NEW+QB_v3+HHE_v3": 178,
            "S_OLD+SLD_v3+HHE_v3": 178,
            "S_NEW+SLD_v3+HHE_v3": 89
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 242,
          "sample_count": 42426,
          "percentage_training": 0.08092117309570312,
          "learner_seats": {
            "0": 63,
            "1": 60,
            "2": 59,
            "3": 60
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 61,
            "SLD_v3+QB_v3+D0": 61,
            "SLD_v3+HHE_v3+D0": 60,
            "QB_v3+HHE_v3+D0": 60
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 237,
          "sample_count": 42994,
          "percentage_training": 0.08200454711914062,
          "learner_seats": {
            "0": 59,
            "1": 60,
            "2": 58,
            "3": 60
          },
          "composition_counts": {
            "S_NEW+D0+A": 79,
            "S_OLD+D0+B": 79,
            "S_NEW+D0+C": 79
          }
        },
        "FROZEN_POOL": {
          "episode_count": 633,
          "sample_count": 104119,
          "percentage_training": 0.1985912322998047,
          "learner_seats": {
            "0": 157,
            "1": 159,
            "2": 161,
            "3": 156
          },
          "composition_counts": {
            "P0+P0+P0": 159,
            "P1+P1+P1": 158,
            "P2+P2+P2": 158,
            "P0+P1+P2": 158
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 9064.682991998852
  },
  {
    "kind": "FORMAL",
    "run": "s2U",
    "samples": 524288,
    "updates": 256,
    "role_samples": 52755,
    "buckets": {
      "ANCHOR_HISTORICAL": 104956,
      "STRATEGIC_DUAL": 83367,
      "MIXED_STRATEGIC_EXPERT": 145997,
      "EXPERT_CONTROL": 43223,
      "CONVERSION_CHALLENGE": 42529,
      "FROZEN_POOL": 104216
    },
    "worker_active_seconds": null,
    "rollout_seconds": 7628.83658840158,
    "ppo_seconds": 1042.5465461002896,
    "checkpoint_seconds": 63.74053589964751,
    "checkpoint_sha256": "48CCDB5E0D663225C8BF69FCF99E76BB8E6F52174B7D83EC00D0B08C69A2E636",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 1.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 34.91923780052457,
    "completed_games": 3297,
    "full_curriculum_distribution": {
      "total_samples": 524288,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 892,
          "sample_count": 104956,
          "percentage_training": 0.20018768310546875,
          "learner_seats": {
            "0": 226,
            "1": 224,
            "2": 225,
            "3": 217
          },
          "composition_counts": {
            "D0+A+B": 128,
            "D0+A+C": 128,
            "D0+B+C": 128,
            "A+B+C": 127,
            "D0+D0+A": 127,
            "D0+D0+B": 127,
            "D0+D0+C": 127
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 491,
          "sample_count": 83367,
          "percentage_training": 0.1590099334716797,
          "learner_seats": {
            "0": 121,
            "1": 122,
            "2": 122,
            "3": 126
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 82,
            "S_NEW+S_NEW+S_NEW": 82,
            "S_OLD+S_NEW+D0": 82,
            "S_OLD+S_NEW+A": 82,
            "S_OLD+S_NEW+B": 82,
            "S_OLD+S_NEW+C": 81
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 799,
          "sample_count": 145997,
          "percentage_training": 0.27846717834472656,
          "learner_seats": {
            "0": 199,
            "1": 197,
            "2": 198,
            "3": 205
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 177,
            "S_NEW+SLD_v3+QB_v3": 89,
            "S_OLD+QB_v3+HHE_v3": 89,
            "S_NEW+QB_v3+HHE_v3": 178,
            "S_OLD+SLD_v3+HHE_v3": 177,
            "S_NEW+SLD_v3+HHE_v3": 89
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 253,
          "sample_count": 43223,
          "percentage_training": 0.08244132995605469,
          "learner_seats": {
            "0": 64,
            "1": 63,
            "2": 63,
            "3": 63
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 64,
            "SLD_v3+QB_v3+D0": 63,
            "SLD_v3+HHE_v3+D0": 63,
            "QB_v3+HHE_v3+D0": 63
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 237,
          "sample_count": 42529,
          "percentage_training": 0.08111763000488281,
          "learner_seats": {
            "0": 58,
            "1": 62,
            "2": 60,
            "3": 57
          },
          "composition_counts": {
            "S_NEW+D0+A": 79,
            "S_OLD+D0+B": 79,
            "S_NEW+D0+C": 79
          }
        },
        "FROZEN_POOL": {
          "episode_count": 629,
          "sample_count": 104216,
          "percentage_training": 0.1987762451171875,
          "learner_seats": {
            "0": 158,
            "1": 157,
            "2": 157,
            "3": 157
          },
          "composition_counts": {
            "P0+P0+P0": 158,
            "P1+P1+P1": 157,
            "P2+P2+P2": 157,
            "P0+P1+P2": 157
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 8735.123670401517
  },
  {
    "kind": "FORMAL",
    "run": "s2W",
    "samples": 524288,
    "updates": 256,
    "role_samples": 53008,
    "buckets": {
      "ANCHOR_HISTORICAL": 104574,
      "STRATEGIC_DUAL": 83145,
      "MIXED_STRATEGIC_EXPERT": 147338,
      "EXPERT_CONTROL": 41719,
      "CONVERSION_CHALLENGE": 41730,
      "FROZEN_POOL": 105782
    },
    "worker_active_seconds": null,
    "rollout_seconds": 7643.034262699075,
    "ppo_seconds": 1037.3751912993612,
    "checkpoint_seconds": 63.833086100174114,
    "checkpoint_sha256": "D90F9482BAA690D433839805CBBD32C2B803777396DE8CF657BD533A254E5B96",
    "objective": {
      "anchor_beta": 0.1,
      "anchor_direction": "PARENT_TO_LEARNER",
      "anchor_temperature": 1.0,
      "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
      "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
      "reference_config": "configs/ppo_stage_c.json",
      "role_weight": 4.0,
      "other_weight": 1.0,
      "normalization": "FULL_ROLLOUT_MEAN_ONE",
      "role_definition": "CHOOSE_ROLE_ONLY"
    },
    "reference_forward_seconds": 34.99579579907004,
    "completed_games": 3265,
    "full_curriculum_distribution": {
      "total_samples": 524288,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 866,
          "sample_count": 104574,
          "percentage_training": 0.19945907592773438,
          "learner_seats": {
            "0": 217,
            "1": 219,
            "2": 218,
            "3": 212
          },
          "composition_counts": {
            "D0+A+B": 124,
            "D0+A+C": 124,
            "D0+B+C": 124,
            "A+B+C": 124,
            "D0+D0+A": 124,
            "D0+D0+B": 123,
            "D0+D0+C": 123
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 479,
          "sample_count": 83145,
          "percentage_training": 0.1585865020751953,
          "learner_seats": {
            "0": 123,
            "1": 120,
            "2": 118,
            "3": 118
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 80,
            "S_NEW+S_NEW+S_NEW": 80,
            "S_OLD+S_NEW+D0": 80,
            "S_OLD+S_NEW+A": 80,
            "S_OLD+S_NEW+B": 80,
            "S_OLD+S_NEW+C": 79
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 805,
          "sample_count": 147338,
          "percentage_training": 0.2810249328613281,
          "learner_seats": {
            "0": 197,
            "1": 205,
            "2": 199,
            "3": 204
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 179,
            "S_NEW+SLD_v3+QB_v3": 90,
            "S_OLD+QB_v3+HHE_v3": 90,
            "S_NEW+QB_v3+HHE_v3": 179,
            "S_OLD+SLD_v3+HHE_v3": 178,
            "S_NEW+SLD_v3+HHE_v3": 89
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 240,
          "sample_count": 41719,
          "percentage_training": 0.07957267761230469,
          "learner_seats": {
            "0": 60,
            "1": 59,
            "2": 60,
            "3": 61
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 60,
            "SLD_v3+QB_v3+D0": 60,
            "SLD_v3+HHE_v3+D0": 60,
            "QB_v3+HHE_v3+D0": 60
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 230,
          "sample_count": 41730,
          "percentage_training": 0.07959365844726562,
          "learner_seats": {
            "0": 59,
            "1": 57,
            "2": 57,
            "3": 57
          },
          "composition_counts": {
            "S_NEW+D0+A": 77,
            "S_OLD+D0+B": 77,
            "S_NEW+D0+C": 76
          }
        },
        "FROZEN_POOL": {
          "episode_count": 649,
          "sample_count": 105782,
          "percentage_training": 0.20176315307617188,
          "learner_seats": {
            "0": 162,
            "1": 157,
            "2": 165,
            "3": 165
          },
          "composition_counts": {
            "P0+P0+P0": 163,
            "P1+P1+P1": 162,
            "P2+P2+P2": 162,
            "P0+P1+P2": 162
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 8744.24254009861
  }
]

完整逐update遥测保存在本地忽略目录：D:\spark\编程练习\波多黎各\runs\ppo_baseline\stage_f30r_role_weighted_parent_anchor\windows\0004\update_curves.json
遥测SHA256：D2E356C0565AA462AB548DA67DA2E3ED61D27520DBE4677A9E2F55876504379A
遥测update总数：1632

## 工程验收与保留的尝试

### G1：PASS
- C:\Python\Python314\python.exe -m pytest --maxfail=1 -p tests.training.f25_legacy_compat -p tests.training.f27_legacy_web_compat -q --basetemp runs/f27_f30r_g1_pytest_tmp -o cache_dir=runs/f30r_g1_pytest_cache：exit=0，5930.008827s，log SHA=9B1E75C52E0E7E200D2DEBBAF44D056DBA23C251D355B59BBF163C9A6F637965
  实际pytest汇总：['809 passed in 5928.46s (1:38:48)']
- C:\Python\Python314\python.exe -m ruff check src tests scripts validation：exit=0，0.611331s，log SHA=82B3E6A6C090A57601D22943BD23FCA9218D1031DBE5A7B754092F9A156B4F18
- C:\Python\Python314\python.exe -m ruff format --check scripts/stage_f30r.py scripts/train_stage_f30r.py scripts/evaluate_stage_f30r.py tests/training/test_stage_f30r_training.py tests/training/test_stage_f30r_evaluation.py tests/training/f25_legacy_compat.py tests/training/f27_legacy_web_compat.py tests/training/test_stage_f30r_weighting.py tests/training/test_stage_f30r_runtime.py scripts/training_process_safety.py scripts/training_runtime_safety.py scripts/training_window_safety.py tests/training/test_training_runtime_safety.py tests/training/test_training_window_safety.py：exit=0，0.301666s，log SHA=2AFB1C293434BC55D84B35D54454A0BF9AA84E41CDA426817A5C6693D432E37A
- C:\Python\Python314\python.exe -m mypy src --cache-dir runs/f30r_g1_mypy_cache：exit=0，19.765041s，log SHA=EBC452C04843A6E276FCBCB457BB24C28FD326FFD6DBABB8C368B2549602046E
- C:\Python\Python314\python.exe -m mypy scripts/stage_f30r.py scripts/train_stage_f30r.py scripts/evaluate_stage_f30r.py scripts/training_runtime_safety.py scripts/training_process_safety.py scripts/training_window_safety.py --follow-imports=silent --cache-dir runs/f30r_g1_mypy_cache：exit=0，16.633930s，log SHA=90377C8FD97127580C93AC5740D596C9EBC9DB94DAFA6560EE11FE16B4460C62
- C:\Python\Python314\python.exe -m compileall -q src scripts tests validation：exit=0，0.312405s，log SHA=E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855
- C:\Python\Python314\python.exe scripts/play_random_games.py --games 10 --seed 0：exit=0，0.516685s，log SHA=98B289718609A1ED2619AA30F2E7A48BBEEB09469B8C163028060B9CF328A9EF
- C:\Python\Python314\python.exe scripts/validate_cross_process_replay.py --games 2 --seed 0：exit=0，0.970208s，log SHA=C6237684F7B6C20F8D470A59DB72531F2977578577FFE1704959255D8EE509ED
### G5：PASS
- C:\Python\Python314\python.exe -m pytest --maxfail=1 -p tests.training.f25_legacy_compat -p tests.training.f27_legacy_web_compat -q --basetemp runs/f27_f30r_g5_pytest_tmp -o cache_dir=runs/f30r_g5_pytest_cache：exit=0，4359.240767s，log SHA=306369A7795BF72388BFA60AFB0BAA9DAFAE4C71255249CD20D96833F028DEBF
  实际pytest汇总：['809 passed in 4357.52s (1:12:37)']
- C:\Python\Python314\python.exe -m ruff check src tests scripts validation：exit=0，0.554322s，log SHA=82B3E6A6C090A57601D22943BD23FCA9218D1031DBE5A7B754092F9A156B4F18
- C:\Python\Python314\python.exe -m ruff format --check scripts/stage_f30r.py scripts/train_stage_f30r.py scripts/evaluate_stage_f30r.py tests/training/test_stage_f30r_training.py tests/training/test_stage_f30r_evaluation.py tests/training/f25_legacy_compat.py tests/training/f27_legacy_web_compat.py tests/training/test_stage_f30r_weighting.py tests/training/test_stage_f30r_runtime.py scripts/training_process_safety.py scripts/training_runtime_safety.py scripts/training_window_safety.py tests/training/test_training_runtime_safety.py tests/training/test_training_window_safety.py：exit=0，0.289296s，log SHA=2AFB1C293434BC55D84B35D54454A0BF9AA84E41CDA426817A5C6693D432E37A
- C:\Python\Python314\python.exe -m mypy src --cache-dir runs/f30r_g5_mypy_cache：exit=0，27.654944s，log SHA=EBC452C04843A6E276FCBCB457BB24C28FD326FFD6DBABB8C368B2549602046E
- C:\Python\Python314\python.exe -m mypy scripts/stage_f30r.py scripts/train_stage_f30r.py scripts/evaluate_stage_f30r.py scripts/training_runtime_safety.py scripts/training_process_safety.py scripts/training_window_safety.py --follow-imports=silent --cache-dir runs/f30r_g5_mypy_cache：exit=0，14.218009s，log SHA=90377C8FD97127580C93AC5740D596C9EBC9DB94DAFA6560EE11FE16B4460C62
- C:\Python\Python314\python.exe -m compileall -q src scripts tests validation：exit=0，0.290927s，log SHA=E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855
- C:\Python\Python314\python.exe scripts/play_random_games.py --games 10 --seed 0：exit=0，0.552557s，log SHA=98B289718609A1ED2619AA30F2E7A48BBEEB09469B8C163028060B9CF328A9EF
- C:\Python\Python314\python.exe scripts/validate_cross_process_replay.py --games 2 --seed 0：exit=0，1.264617s，log SHA=C6237684F7B6C20F8D470A59DB72531F2977578577FFE1704959255D8EE509ED

生产数量不含独立仪器训练和重放；全量套件也包含历史实验仪器回归。
64局仪器及真实两update恢复包含在工程套件中，以完整命令实际结果为准，生产量单列。
早期Ruff导入/长行、mypy本轮类型问题及所有失败/未完成尝试完整保留，未记生产update。

### 开发命令凭证
{"command": ["python", "-m", "pytest", "tests/training/test_training_window_safety.py", "tests/training/test_training_runtime_safety.py", "tests/training/test_stage_f30r_runtime.py", "-k", "not new_and_frozen and not runtime_update", "-q", "--basetemp", "runs/f30r_w3_boundary_a1", "-o", "cache_dir=runs/f30r_w3_boundary_cache"], "ended_at": 1791567035.910176, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_boundary_1c55ac00.log", "log_sha256": "29CA8B7387629B6635A662AF91EC5A1C937B93DD83925275DF2D959C1B7CBCE0", "owner_created_ticks": 134360405965785685, "owner_pid": 65608, "started_at": 1791566998.0106773, "survivors": [], "timed_out": false}
{"command": ["python", "-m", "pytest", "tests/training/test_training_window_safety.py", "tests/training/test_training_runtime_safety.py", "tests/training/test_stage_f30r_runtime.py", "-k", "not new_and_frozen and not runtime_update", "-q", "--basetemp", "runs/f30r_w3_boundary_a2", "-o", "cache_dir=runs/f30r_w3_boundary_cache"], "ended_at": 1791567117.7503638, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_boundary_a2_63605825.log", "log_sha256": "4C4FA321ED6A3BA81569417381E3093D5E961D47CB90A059153E4E7CB9535DC6", "owner_created_ticks": 134360406789575965, "owner_pid": 5276, "started_at": 1791567080.4334655, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window3_guardian_probe.py"], "ended_at": 1791567027.9119067, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_guardian_probe_534f472f.log", "log_sha256": "1D27F05D8161B3D20F1BFEC6AE33F1801F8327485070B3D91A72C777825D072F", "owner_created_ticks": 134360406197195915, "owner_pid": 69320, "started_at": 1791567021.3428528, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window3_backup.py", "report"], "ended_at": 1791599953.366998, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_report_backup_82f74887.log", "log_sha256": "0AB6DDB3F90FF49A1D42D635DCD88ADFBD6B26F7761AC582DE69244191BED22D", "owner_created_ticks": 134360735476851773, "owner_pid": 56928, "started_at": 1791599948.945332, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\window3_source_gate.py"], "ended_at": 1791574240.577789, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_source_gate_84be55ab.log", "log_sha256": "4199B1F7B66389256ABB25E7607DA66508B463E85EFFE51FD560F9013F75DC9B", "owner_created_ticks": 134360478334884783, "owner_pid": 50900, "started_at": 1791574234.6828697, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window3_static.py"], "ended_at": 1791567250.4092565, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_static_262b81d2.log", "log_sha256": "DE0B746D8AFE0B5203BDB264AB2A359B2558E87126BA3B3371756DF5C17EDCE4", "owner_created_ticks": 134360408479084762, "owner_pid": 66040, "started_at": 1791567249.3213952, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window3_terminal.py", "report"], "ended_at": 1791599802.4543145, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_terminal_report_616f3a29.log", "log_sha256": "E8D5557566EF730AB0F145F01BAFECA51B38D20E5400C3D3614C729B2EF2AFF7", "owner_created_ticks": 134360733961453461, "owner_pid": 16920, "started_at": 1791599797.3184228, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window3_terminal.py", "verify"], "ended_at": 1791599748.284714, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_terminal_verify_849e3bed.log", "log_sha256": "1979D2908AB9C7BE898BA3E9BEFC009D5EE2493691AA56FAAAA03A9315ED38EF", "owner_created_ticks": 134360733416381433, "owner_pid": 9368, "started_at": 1791599742.845389, "survivors": [], "timed_out": false}

### 保留的完整G1失败与本窗口尝试
{
  "attempt_id": "DB9451E9C87135145FE972DDD98DE508A6EB325E3504E5D6EE80B62ED21355AC",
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
    "runs/f27_f30r_g1_pytest_tmp",
    "-o",
    "cache_dir=runs/f30r_g1_pytest_cache"
  ],
  "ended_at": 1791562711.0398896,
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
    "runs/f27_f30r_g1_pytest_tmp_w0002_8c5eb5f099654af1ace1ff8c9e4f4253",
    "-o",
    "cache_dir=runs/f30r_g1_pytest_cache"
  ],
  "exit_code": 1,
  "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f30r_role_weighted_parent_anchor\\logs\\g1_00_w0002_d6895f33.log",
  "log_sha256": "01C5551C2B80A7BAAD6601943A93678E2A2A62DCE8A1B5A4B90C3D139D795A59",
  "output_tail": "th, monkeypatch: pytest.MonkeyPatch\n    ) -> None:\n        root = instrument_root(tmp_path / \"g5_pause\")\n        commands = [\n            [\n                sys.executable,\n                \"-c\",\n                \"from pathlib import Path; import sys; \"\n                \"from scripts import train_stage_f30r as r; r.request_pause(Path(sys.argv[1]))\",\n                str(root),\n            ],\n            [sys.executable, \"-c\", \"print('second complete command')\"],\n        ]\n        monkeypatch.setattr(runner, \"validation_commands\", lambda _stage: commands)\n        with pytest.raises(runner.WindowPause):\n            runner.run_validation(root, \"G5\")\n        assert not (root / \"validation_g5.json\").exists()\n        progress = runner.read_json(root / \"validation_g5_progress.json\")\n        log = Path(progress[\"results\"][0][\"log_path\"])\n        before = log.stat().st_mtime_ns\n        close_window(root)\n>       runner.ensure_window(root, time.time() + 3600, True)\n\ntests\\training\\test_stage_f30r_training.py:775: \n_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _\n\nroot = WindowsPath('D:/spark/编程练习/波多黎各/runs/f27_f30r_g1_pytest_tmp_w0002_8c5eb5f099654af1ace1ff8c9e4f4253/test_g5_pause_at_command_bound3/g5_pause')\nstop_at = 1791566309.0662336, resume = True\n\n    def ensure_window(root: Path, stop_at: float | None, resume: bool) -> None:\n        if not (root / \"manifest.json\").exists():\n            write_once(root / \"manifest.json\", {**experiment_spec(), \"started_at\": time.time()})\n        validate_manifest(root)\n        paths = sorted((root / \"windows\").glob(\"*/window.json\"))\n        if not paths:\n            stop = FIRST_STOP_AT if stop_at is None else stop_at\n            if stop != FIRST_STOP_AT or resume:\n                raise ProtocolViolation(\"first window must match authorized 2026-10-09 13:00 stop\")\n            write_once(\n                root / \"windows/0001/window.json\",\n                {\n                    **execution_window(time.time(), stop),\n                    \"window_id\": \"0001\",\n                    \"manifest_hash\": file_sha256(root / \"manifest.json\"),\n                    \"previous_closure_sha256\": None,\n                    \"authorization\": \"user F30 implementation: 2026-10-09 13:00 Asia/Shanghai\",\n                },\n            )\n            paths = [root / \"windows/0001/window.json\"]\n        latest = read_json(paths[-1])\n        closed = paths[-1].parent / \"closure.json\"\n        state_path = root / \"execution_status.json\"\n        state = read_json(state_path) if state_path.exists() else {}\n        if state.get(\"status\") in {\"INVALID\", \"NEEDS_HANDOFF\", \"INCOMPLETE\", \"BUDGET_INSUFFICIENT\"}:\n            raise NeedsHandoff(\"terminal or unknown interruption cannot resume\")\n        if closed.exists():\n            if (\n                not resume\n                or stop_at is None\n                or state.get(\"status\") not in {\"PAUSED\", \"ENGINEERING_CHECKPOINT\"}\n            ):\n                raise NeedsHandoff(\"closed window needs explicit resume and new stop time\")\n            receipt = read_json(closed)\n            if (\n                not receipt.get(\"safe_to_sleep\")\n                or receipt.get(\"survivors\")\n                or (root / \"controller.lock\").exists()\n            ):\n                raise NeedsHandoff(\"previous window was not safely closed\")\n            for entry in registered(root, latest[\"window_id\"]):\n                if process_running(entry[\"pid\"], entry[\"created_at\"]):\n>                   raise NeedsHandoff(\"previous process still alive\")\nE                   scripts.stage_f21.NeedsHandoff: previous process still alive\n\nscripts\\train_stage_f30r.py:2138: NeedsHandoff\n=========================== short test summary info ===========================\nFAILED tests/training/test_stage_f30r_training.py::test_g5_pause_at_command_boundary_reuses_verified_command_in_new_window\n!!!!!!!!!!!!!!!!!!!!!!!!!! stopping after 1 failures !!!!!!!!!!!!!!!!!!!!!!!!!!\n1 failed, 675 passed in 5845.81s (1:37:25)\n",
  "seconds": 5848.072966575623,
  "started_at": 1791556862.9669237,
  "window_id": "0002"
}
{
  "attempt_id": "D0053D7DABCA652A301CDE52823414772767165033F4DA1DA731B8C796D1C37B",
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
    "runs/f27_f30r_g1_pytest_tmp",
    "-o",
    "cache_dir=runs/f30r_g1_pytest_cache"
  ],
  "ended_at": 1791487314.936446,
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
    "runs/f27_f30r_g1_pytest_tmp_w0001_ce23b3d17f6d4ceca5d0aa0dbac39df3",
    "-o",
    "cache_dir=runs/f30r_g1_pytest_cache"
  ],
  "exit_code": 1,
  "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f30r_role_weighted_parent_anchor\\logs\\g1_00_w0001_09232e59.log",
  "log_sha256": "9F7B48D61F2FC8880EE767DA2B9D014A4394257C68EBC0C8C6914DD6145C1342",
  "output_tail": "..................................................................... [ 54%]\n........................................................................ [ 64%]\n........................................................................ [ 73%]\n........................................................................ [ 82%]\n.........................F\n================================== FAILURES ===================================\n___ test_validation_attempts_keep_failed_source_and_reexecute_full_command ____\n\ntmp_path = WindowsPath('D:/spark/编程练习/波多黎各/runs/f27_f30r_g1_pytest_tmp_w0001_ce23b3d17f6d4ceca5d0aa0dbac39df3/test_validation_attempts_keep_3')\nmonkeypatch = <_pytest.monkeypatch.MonkeyPatch object at 0x00000164373474D0>\n\n    def test_validation_attempts_keep_failed_source_and_reexecute_full_command(\n        tmp_path: Path, monkeypatch: pytest.MonkeyPatch\n    ) -> None:\n        root = instrument_root(tmp_path / \"attempts\")\n        source_file = tmp_path / \"fixture_source.txt\"\n        trace = tmp_path / \"trace.txt\"\n        allow = tmp_path / \"allow\"\n        source_file.write_text(\"old\", encoding=\"utf-8\")\n        commands = [\n            [\n                sys.executable,\n                \"-c\",\n                \"from pathlib import Path; import sys; \"\n                \"p=Path(sys.argv[1]); p.write_text((p.read_text() if p.exists() else '')+'run\\\\n')\",\n                str(trace),\n            ],\n            [\n                sys.executable,\n                \"-c\",\n                \"from pathlib import Path; import sys; \"\n                \"sys.exit(0 if Path(sys.argv[1]).exists() else 7)\",\n                str(allow),\n            ],\n        ]\n        monkeypatch.setattr(runner, \"validation_commands\", lambda _stage: commands)\n        monkeypatch.setattr(\n            runner, \"source_identity\", lambda: {\"fixture_sha\": file_sha256(source_file)}\n        )\n        with pytest.raises(ProtocolViolation, match=\"validation failed\"):\n>           runner.run_validation(root, \"G1\")\n\ntests\\training\\test_stage_f30r_training.py:692: \n_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _\nscripts\\train_stage_f30r.py:1529: in run_validation\n    write_once(\nscripts\\train_stage_f30r.py:113: in write_once\n    safety.publish_once(path, value)\nscripts\\training_runtime_safety.py:28: in publish_once\n    with temporary.open(\"xb\") as stream:\n         ^^^^^^^^^^^^^^^^^^^^\n_ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _ _\n\nself = WindowsPath('D:/spark/编程练习/波多黎各/runs/f27_f30r_g1_pytest_tmp_w0001_ce23b3d17f6d4ceca5d0aa0dbac39df3/test_validation_att.../EEBE7B596075BE61E38C9EF669A2528BAEFD9E4DEA5E1B809407ACA294BAD124/.identity.json.7344fa48b6e142e59bb168515616bc7e.tmp')\nmode = 'xb', buffering = -1, encoding = None, errors = None, newline = None\n\n    def open(self, mode='r', buffering=-1, encoding=None,\n             errors=None, newline=None):\n        \"\"\"\n        Open the file pointed to by this path and return a file object, as\n        the built-in open() function does.\n        \"\"\"\n        if \"b\" not in mode:\n            encoding = io.text_encoding(encoding)\n>       return io.open(self, mode, buffering, encoding, errors, newline)\n               ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\nE       FileNotFoundError: [Errno 2] No such file or directory: 'D:\\\\spark\\\\编程练习\\\\波多黎各\\\\runs\\\\f27_f30r_g1_pytest_tmp_w0001_ce23b3d17f6d4ceca5d0aa0dbac39df3\\\\test_validation_attempts_keep_3\\\\attempts\\\\validation_attempts\\\\g1\\\\EEBE7B596075BE61E38C9EF669A2528BAEFD9E4DEA5E1B809407ACA294BAD124\\\\.identity.json.7344fa48b6e142e59bb168515616bc7e.tmp'\n\nC:\\Python\\Python314\\Lib\\pathlib\\__init__.py:771: FileNotFoundError\n=========================== short test summary info ===========================\nFAILED tests/training/test_stage_f30r_training.py::test_validation_attempts_keep_failed_source_and_reexecute_full_command\n!!!!!!!!!!!!!!!!!!!!!!!!!! stopping after 1 failures !!!!!!!!!!!!!!!!!!!!!!!!!!\n1 failed, 673 passed in 4284.43s (1:11:24)\n",
  "seconds": 4285.991069316864,
  "started_at": 1791483028.9453773,
  "window_id": "0001"
}
第一窗口673通过1失败的长路径证据保留；Report76已记录修复和30项定向PASS。
完整G1由0003执行并在0004身份一致时复用；G5由0004完整执行，不与旧部分通过合并。

## 预算、时间表、当前屏障与缺失

{
  "decided_at": 1791576993.6490521,
  "decision": {
    "estimated_evaluation_seconds": 16762.82214511023,
    "estimated_train_seconds": 18358.534908294678,
    "safety_factor": 1.25,
    "scope": "COMPLETE_EXPERIMENT_NO_WINDOW_FEASIBILITY_GATE",
    "target_samples": 524288
  },
  "pilot_summary_sha256": "0230D111E4223CE6D1BDE3324C6BEF4D27ADA930B70E4F49032B7D10385A0D21",
  "protocol": "stage_f30r_role_weighted_parent_anchor_v1",
  "status": "PASS"
}
{
  "authorization": "explicit --resume-paused --stop-at invocation",
  "compute_finish_at": 1791685614.4271512,
  "dispatch_stop_at": 1791684714.4271512,
  "manifest_hash": "16323F4D28A132F1577995ED90210BD4C71561F1B4926A54B480025D35F020A6",
  "previous_closure_sha256": "EC407CE07697421A0C15390C842B8A7A2FD0A9E75AC36285F388F8DB8EC4E7CA",
  "started_at": 1791600114.5673554,
  "stop_at": 1791686514.4271512,
  "watchdog_reap_at": 1791686454.4271512,
  "window_id": "0004"
}
{
  "evaluation_dispatch_stop_at": 1791677253.0270345,
  "evaluation_finish_at": 1791678153.0270345,
  "g5_reserve_seconds": 7461.400116682053,
  "manifest_hash": "16323F4D28A132F1577995ED90210BD4C71561F1B4926A54B480025D35F020A6",
  "validation_finish_at": 1791685614.4271512,
  "validation_g1_sha256": "5C8C466B9A3D73CFB9592EA70E7C5133ABED0695D446C79AC2EA6AA26EF0F946",
  "window_hash": "541AB7B869F6FB51ADA17ACA40C463A48D54116ED77D8B8920792EDB4C8E1B9F",
  "window_id": "0004"
}
屏障：["segment_000065536.json", "segment_000131072.json", "segment_000196608.json", "segment_000262144.json", "segment_000327680.json", "segment_000393216.json", "segment_000458752.json", "segment_000524288.json"]
缺失：null
本任务COMPLETE，无缺失任务；后续研究需另行授权，不自动下一轮。

## 三组比较与全部门槛

### U_minus_PARENT
22非POOL排名：+0.019255 [-0.008527,+0.046086]；六POOL：+1.008102 [+0.878472,+1.120949]；宏排名：+0.231151 [+0.193948,+0.262897]
逐重复：[0.013731060606060606, 0.029356060606060608, 0.014678030303030304]
- D01：rank +0.388889 [+0.281250,+0.500000]；第一组 +0.368056 [+0.267361,+0.465278]
- D02：rank +1.031250 [+0.888889,+1.170139]；第一组 +0.642361 [+0.545139,+0.736111]
- D03：rank +1.434028 [+1.378472,+1.482639]；第一组 +0.711806 [+0.673611,+0.739583]
- H01：rank +0.336806 [+0.090278,+0.572917]；第一组 +0.135417 [-0.003472,+0.253472]
- H02：rank +1.281250 [+0.958333,+1.579948]；第一组 +0.579861 [+0.458333,+0.694444]
- H03：rank +1.576389 [+1.250000,+1.875000]；第一组 +0.600694 [+0.458247,+0.725694]
- M10_S_NEW_QB_HHE：rank +0.104167 [-0.052083,+0.270833]；第一组 +0.048611 [-0.059028,+0.159722]
- M11_S_OLD_SLD_HHE：rank -0.020833 [-0.215278,+0.170139]；第一组 +0.010417 [-0.135417,+0.163281]
- M12_S_NEW_SLD_HHE：rank +0.086806 [-0.097222,+0.263889]；第一组 +0.062500 [-0.062500,+0.187500]
- M13_EXPERT_TRIPLE：rank -0.010417 [-0.111111,+0.090278]；第一组 -0.010417 [-0.114583,+0.090278]
- M1_RRR：rank +0.000000 [+0.000000,+0.000000]；第一组 +0.000000 [+0.000000,+0.000000]
- M2_SSS：rank +0.114583 [-0.107639,+0.333333]；第一组 +0.055556 [-0.062500,+0.166667]
- M3_D0_3：rank -0.031250 [-0.125000,+0.055556]；第一组 -0.027778 [-0.114583,+0.052083]
- M4_ABC：rank +0.020833 [+0.000000,+0.062500]；第一组 +0.020833 [+0.000000,+0.062500]
- M5_S_OLD_D0_A：rank +0.069444 [-0.125000,+0.250087]；第一组 +0.024306 [-0.107639,+0.159722]
- M6_S_NEW_D0_A：rank +0.038194 [-0.111111,+0.184028]；第一组 +0.038194 [-0.083333,+0.152778]
- M7_S_OLD_SLD_QB：rank -0.041667 [-0.197917,+0.135417]；第一组 -0.006944 [-0.121528,+0.118056]
- M8_S_NEW_SLD_QB：rank -0.052083 [-0.225694,+0.145833]；第一组 -0.024306 [-0.156250,+0.114583]
- M9_S_OLD_QB_HHE：rank +0.038194 [-0.104167,+0.177083]；第一组 +0.034722 [-0.065972,+0.142361]
- X01：rank -0.107639 [-0.256944,+0.034722]；第一组 -0.069444 [-0.170139,+0.027778]
- X02：rank +0.020833 [-0.072917,+0.114583]；第一组 +0.006944 [-0.059028,+0.076389]
- X03：rank +0.135417 [-0.013889,+0.274306]；第一组 +0.086806 [-0.031250,+0.190972]
- X04：rank -0.027778 [-0.125000,+0.059028]；第一组 -0.045139 [-0.125000,+0.031250]
- X05：rank +0.013889 [-0.114583,+0.138889]；第一组 +0.010417 [-0.083333,+0.104167]
- X06：rank +0.100694 [-0.020833,+0.222222]；第一组 +0.065972 [-0.006944,+0.128472]
- X07：rank -0.024306 [-0.107639,+0.052083]；第一组 -0.024306 [-0.093750,+0.041667]
- X08：rank +0.055556 [-0.062500,+0.187500]；第一组 +0.048611 [-0.041667,+0.135417]
- X09：rank -0.059028 [-0.166667,+0.048611]；第一组 -0.052083 [-0.145833,+0.041667]
### W_minus_PARENT
22非POOL排名：+0.016098 [-0.024621,+0.056818]；六POOL：+0.850116 [+0.728573,+0.965871]；宏排名：+0.194816 [+0.154886,+0.233389]
逐重复：[0.007575757575757576, 0.04876893939393939, -0.008049242424242424]
- D01：rank +0.194444 [+0.086806,+0.298611]；第一组 +0.201389 [+0.104167,+0.298611]
- D02：rank +0.923611 [+0.788194,+1.048611]；第一组 +0.565972 [+0.458333,+0.652778]
- D03：rank +1.315972 [+1.197917,+1.416667]；第一组 +0.652778 [+0.593750,+0.708333]
- H01：rank +0.166667 [-0.045139,+0.388889]；第一组 +0.052083 [-0.045139,+0.149306]
- H02：rank +1.166667 [+0.791667,+1.510417]；第一组 +0.500000 [+0.312500,+0.656250]
- H03：rank +1.333333 [+0.996528,+1.638889]；第一组 +0.506944 [+0.371528,+0.635417]
- M10_S_NEW_QB_HHE：rank +0.052083 [-0.072917,+0.208333]；第一组 +0.031250 [-0.059028,+0.121528]
- M11_S_OLD_SLD_HHE：rank -0.045139 [-0.218750,+0.121528]；第一组 -0.017361 [-0.145833,+0.114583]
- M12_S_NEW_SLD_HHE：rank +0.006944 [-0.180556,+0.187500]；第一组 -0.003472 [-0.125000,+0.125000]
- M13_EXPERT_TRIPLE：rank -0.059028 [-0.166667,+0.041667]；第一组 -0.031250 [-0.131944,+0.062500]
- M1_RRR：rank -0.003472 [-0.020833,+0.000000]；第一组 -0.003472 [-0.020833,+0.000000]
- M2_SSS：rank +0.020833 [-0.204948,+0.284722]；第一组 +0.034722 [-0.072917,+0.156250]
- M3_D0_3：rank +0.045139 [-0.031250,+0.125000]；第一组 +0.034722 [-0.034722,+0.104167]
- M4_ABC：rank +0.020833 [+0.000000,+0.062500]；第一组 +0.020833 [+0.000000,+0.062500]
- M5_S_OLD_D0_A：rank +0.020833 [-0.142361,+0.187500]；第一组 -0.006944 [-0.111111,+0.104167]
- M6_S_NEW_D0_A：rank -0.003472 [-0.187587,+0.190972]；第一组 +0.045139 [-0.083333,+0.177083]
- M7_S_OLD_SLD_QB：rank +0.003472 [-0.243056,+0.194444]；第一组 +0.020833 [-0.111198,+0.145833]
- M8_S_NEW_SLD_QB：rank +0.006944 [-0.201389,+0.215278]；第一组 -0.003472 [-0.142361,+0.138889]
- M9_S_OLD_QB_HHE：rank +0.048611 [-0.083333,+0.177083]；第一组 +0.038194 [-0.041667,+0.125000]
- X01：rank -0.034722 [-0.197917,+0.142361]；第一组 -0.010417 [-0.114583,+0.093750]
- X02：rank +0.038194 [-0.065972,+0.145833]；第一组 +0.031250 [-0.048611,+0.107639]
- X03：rank +0.152778 [+0.031250,+0.284722]；第一组 +0.118056 [+0.031250,+0.215278]
- X04：rank -0.041667 [-0.135417,+0.069444]；第一组 -0.062500 [-0.145833,+0.031250]
- X05：rank -0.010417 [-0.114583,+0.104167]；第一组 -0.013889 [-0.093750,+0.079861]
- X06：rank +0.138889 [+0.031250,+0.260417]；第一组 +0.104167 [+0.020833,+0.184028]
- X07：rank -0.010417 [-0.097222,+0.076389]；第一组 -0.006944 [-0.065972,+0.052083]
- X08：rank +0.013889 [-0.114583,+0.156250]；第一组 +0.017361 [-0.065972,+0.104167]
- X09：rank -0.006944 [-0.114583,+0.104167]；第一组 -0.010417 [-0.086806,+0.069444]
### W_minus_U
22非POOL排名：-0.003157 [-0.036932,+0.029198]；六POOL：-0.157986 [-0.218171,-0.093750]；宏排名：-0.036334 [-0.067711,-0.005208]
逐重复：[-0.00615530303030303, 0.019412878787878788, -0.022727272727272728]
- D01：rank -0.194444 [-0.319444,-0.072917]；第一组 -0.166667 [-0.270833,-0.055556]
- D02：rank -0.107639 [-0.208333,-0.010417]；第一组 -0.076389 [-0.159809,+0.000000]
- D03：rank -0.118056 [-0.236111,-0.006944]；第一组 -0.059028 [-0.125000,+0.006944]
- H01：rank -0.170139 [-0.378472,+0.041667]；第一组 -0.083333 [-0.190972,+0.024306]
- H02：rank -0.114583 [-0.364583,+0.156250]；第一组 -0.079861 [-0.225694,+0.072917]
- H03：rank -0.243056 [-0.454861,-0.045139]；第一组 -0.093750 [-0.194444,+0.006944]
- M10_S_NEW_QB_HHE：rank -0.052083 [-0.177083,+0.072917]；第一组 -0.017361 [-0.142361,+0.086806]
- M11_S_OLD_SLD_HHE：rank -0.024306 [-0.159722,+0.131944]；第一组 -0.027778 [-0.118056,+0.069444]
- M12_S_NEW_SLD_HHE：rank -0.079861 [-0.250000,+0.083333]；第一组 -0.065972 [-0.180556,+0.041667]
- M13_EXPERT_TRIPLE：rank -0.048611 [-0.173611,+0.069444]；第一组 -0.020833 [-0.128472,+0.086806]
- M1_RRR：rank -0.003472 [-0.020833,+0.000000]；第一组 -0.003472 [-0.020833,+0.000000]
- M2_SSS：rank -0.093750 [-0.302083,+0.156250]；第一组 -0.020833 [-0.111111,+0.079861]
- M3_D0_3：rank +0.076389 [+0.003472,+0.156250]；第一组 +0.062500 [+0.000000,+0.135417]
- M4_ABC：rank +0.000000 [+0.000000,+0.000000]；第一组 +0.000000 [+0.000000,+0.000000]
- M5_S_OLD_D0_A：rank -0.048611 [-0.211806,+0.125000]；第一组 -0.031250 [-0.173698,+0.100694]
- M6_S_NEW_D0_A：rank -0.041667 [-0.239583,+0.177083]；第一组 +0.006944 [-0.135417,+0.149306]
- M7_S_OLD_SLD_QB：rank +0.045139 [-0.135503,+0.197917]；第一组 +0.027778 [-0.062587,+0.121528]
- M8_S_NEW_SLD_QB：rank +0.059028 [-0.125000,+0.246528]；第一组 +0.020833 [-0.083333,+0.121528]
- M9_S_OLD_QB_HHE：rank +0.010417 [-0.111198,+0.135417]；第一组 +0.003472 [-0.093750,+0.093750]
- X01：rank +0.072917 [-0.083333,+0.218750]；第一组 +0.059028 [-0.055556,+0.166753]
- X02：rank +0.017361 [-0.079861,+0.121528]；第一组 +0.024306 [-0.048611,+0.093750]
- X03：rank +0.017361 [-0.093750,+0.131944]；第一组 +0.031250 [-0.048611,+0.114583]
- X04：rank -0.013889 [-0.111198,+0.086806]；第一组 -0.017361 [-0.090278,+0.062500]
- X05：rank -0.024306 [-0.138889,+0.104167]；第一组 -0.024306 [-0.128472,+0.090278]
- X06：rank +0.038194 [-0.066059,+0.138889]；第一组 +0.038194 [-0.027778,+0.104167]
- X07：rank +0.013889 [-0.093750,+0.125000]；第一组 +0.017361 [-0.062500,+0.107639]
- X08：rank -0.041667 [-0.166667,+0.086806]；第一组 -0.031250 [-0.125000,+0.072917]
- X09：rank +0.052083 [-0.045139,+0.170139]；第一组 +0.041667 [-0.031250,+0.131944]
{
  "primary": false,
  "consistency": false,
  "pool_gain": true,
  "pool_noninferior": false,
  "guards": {
    "M13_EXPERT_TRIPLE": false,
    "M1_RRR": true,
    "M2_SSS": false,
    "M3_D0_3": false,
    "M4_ABC": true,
    "X01": false
  },
  "all_table_points": true,
  "macro_lower": true,
  "engineering_and_integrity": true
}

## 七模型28桌绝对表现

{
  "PARENT": {
    "D01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4166666666666667,
        0.6041666666666666
      ],
      "first_place_rate": 0.5104166666666666,
      "games": 96,
      "mean_rank": 1.5104166666666667,
      "mean_rank_ci": [
        1.40625,
        1.6041666666666667
      ],
      "mean_terminal_margin": -1.6666666666666667,
      "mean_terminal_score": 13.302083333333334,
      "seed_count": 24
    },
    "D02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.22916666666666666,
        0.3958333333333333
      ],
      "first_place_rate": 0.3125,
      "games": 96,
      "mean_rank": 2.0833333333333335,
      "mean_rank_ci": [
        1.9479166666666667,
        2.21875
      ],
      "mean_terminal_margin": -3.7604166666666665,
      "mean_terminal_score": 16.697916666666668,
      "seed_count": 24
    },
    "D03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.25,
        0.25
      ],
      "first_place_rate": 0.25,
      "games": 96,
      "mean_rank": 2.4791666666666665,
      "mean_rank_ci": [
        2.4479166666666665,
        2.5
      ],
      "mean_terminal_margin": -6.854166666666667,
      "mean_terminal_score": 17.9375,
      "seed_count": 24
    },
    "H01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.14583333333333334,
        0.3020833333333333
      ],
      "first_place_rate": 0.21875,
      "games": 96,
      "mean_rank": 2.3229166666666665,
      "mean_rank_ci": [
        2.125,
        2.5104166666666665
      ],
      "mean_terminal_margin": -7.3125,
      "mean_terminal_score": 13.34375,
      "seed_count": 24
    },
    "H02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.041666666666666664,
        0.15625
      ],
      "first_place_rate": 0.09375,
      "games": 96,
      "mean_rank": 2.9166666666666665,
      "mean_rank_ci": [
        2.75,
        3.0833333333333335
      ],
      "mean_terminal_margin": -4.541666666666667,
      "mean_terminal_score": 10.03125,
      "seed_count": 24
    },
    "H03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.0625,
        0.17708333333333334
      ],
      "first_place_rate": 0.11458333333333333,
      "games": 96,
      "mean_rank": 3.0729166666666665,
      "mean_rank_ci": [
        2.8541666666666665,
        3.28125
      ],
      "mean_terminal_margin": -4.760416666666667,
      "mean_terminal_score": 9.90625,
      "seed_count": 24
    },
    "M10_S_NEW_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4583333333333333,
        0.7083333333333334
      ],
      "first_place_rate": 0.5833333333333334,
      "games": 96,
      "mean_rank": 1.59375,
      "mean_rank_ci": [
        1.3958333333333333,
        1.8229166666666667
      ],
      "mean_terminal_margin": -3.3645833333333335,
      "mean_terminal_score": 41.770833333333336,
      "seed_count": 24
    },
    "M11_S_OLD_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.46875,
        0.7291666666666666
      ],
      "first_place_rate": 0.6041666666666666,
      "games": 96,
      "mean_rank": 1.5,
      "mean_rank_ci": [
        1.3333333333333333,
        1.6666666666666667
      ],
      "mean_terminal_margin": -2.6458333333333335,
      "mean_terminal_score": 43.177083333333336,
      "seed_count": 24
    },
    "M12_S_NEW_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.46875,
        0.6770833333333334
      ],
      "first_place_rate": 0.5729166666666666,
      "games": 96,
      "mean_rank": 1.6041666666666667,
      "mean_rank_ci": [
        1.4479166666666667,
        1.7708333333333333
      ],
      "mean_terminal_margin": -2.8645833333333335,
      "mean_terminal_score": 43.770833333333336,
      "seed_count": 24
    },
    "M13_EXPERT_TRIPLE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.65625,
        0.8229166666666666
      ],
      "first_place_rate": 0.7395833333333334,
      "games": 96,
      "mean_rank": 1.2708333333333333,
      "mean_rank_ci": [
        1.1770833333333333,
        1.3645833333333333
      ],
      "mean_terminal_margin": -1.9583333333333333,
      "mean_terminal_score": 46.239583333333336,
      "seed_count": 24
    },
    "M1_RRR": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 40.041666666666664,
      "seed_count": 24
    },
    "M2_SSS": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.2708333333333333,
        0.4583333333333333
      ],
      "first_place_rate": 0.3645833333333333,
      "games": 96,
      "mean_rank": 2.1145833333333335,
      "mean_rank_ci": [
        1.8854166666666667,
        2.3541666666666665
      ],
      "mean_terminal_margin": -5.333333333333333,
      "mean_terminal_score": 38.552083333333336,
      "seed_count": 24
    },
    "M3_D0_3": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.84375,
        0.96875
      ],
      "first_place_rate": 0.9166666666666666,
      "games": 96,
      "mean_rank": 1.09375,
      "mean_rank_ci": [
        1.03125,
        1.1666666666666667
      ],
      "mean_terminal_margin": -0.14583333333333334,
      "mean_terminal_score": 11.885416666666666,
      "seed_count": 24
    },
    "M4_ABC": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.9375,
        1.0
      ],
      "first_place_rate": 0.9791666666666666,
      "games": 96,
      "mean_rank": 1.0208333333333333,
      "mean_rank_ci": [
        1.0,
        1.0625
      ],
      "mean_terminal_margin": -0.020833333333333332,
      "mean_terminal_score": 22.020833333333332,
      "seed_count": 24
    },
    "M5_S_OLD_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.17708333333333334,
        0.3854166666666667
      ],
      "first_place_rate": 0.28125,
      "games": 96,
      "mean_rank": 1.8854166666666667,
      "mean_rank_ci": [
        1.7395833333333333,
        2.0208333333333335
      ],
      "mean_terminal_margin": -6.427083333333333,
      "mean_terminal_score": 39.708333333333336,
      "seed_count": 24
    },
    "M6_S_NEW_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.125,
        0.3229166666666667
      ],
      "first_place_rate": 0.21875,
      "games": 96,
      "mean_rank": 1.8854166666666667,
      "mean_rank_ci": [
        1.7604166666666667,
        2.0
      ],
      "mean_terminal_margin": -7.5625,
      "mean_terminal_score": 40.78125,
      "seed_count": 24
    },
    "M7_S_OLD_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.53125,
        0.7291666666666666
      ],
      "first_place_rate": 0.6354166666666666,
      "games": 96,
      "mean_rank": 1.5,
      "mean_rank_ci": [
        1.3541666666666667,
        1.65625
      ],
      "mean_terminal_margin": -2.5104166666666665,
      "mean_terminal_score": 45.427083333333336,
      "seed_count": 24
    },
    "M8_S_NEW_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5104166666666666,
        0.71875
      ],
      "first_place_rate": 0.6145833333333334,
      "games": 96,
      "mean_rank": 1.5520833333333333,
      "mean_rank_ci": [
        1.3854166666666667,
        1.7291666666666667
      ],
      "mean_terminal_margin": -2.6041666666666665,
      "mean_terminal_score": 46.145833333333336,
      "seed_count": 24
    },
    "M9_S_OLD_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.53125,
        0.7395833333333334
      ],
      "first_place_rate": 0.6354166666666666,
      "games": 96,
      "mean_rank": 1.4791666666666667,
      "mean_rank_ci": [
        1.34375,
        1.625
      ],
      "mean_terminal_margin": -2.7291666666666665,
      "mean_terminal_score": 40.541666666666664,
      "seed_count": 24
    },
    "X01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6875,
        0.8333333333333334
      ],
      "first_place_rate": 0.7604166666666666,
      "games": 96,
      "mean_rank": 1.34375,
      "mean_rank_ci": [
        1.2395833333333333,
        1.4583333333333333
      ],
      "mean_terminal_margin": -1.3333333333333333,
      "mean_terminal_score": 45.864583333333336,
      "seed_count": 24
    },
    "X02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.78125,
        0.90625
      ],
      "first_place_rate": 0.84375,
      "games": 96,
      "mean_rank": 1.2083333333333333,
      "mean_rank_ci": [
        1.1145833333333333,
        1.3020833333333333
      ],
      "mean_terminal_margin": -0.8541666666666666,
      "mean_terminal_score": 48.833333333333336,
      "seed_count": 24
    },
    "X03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.59375,
        0.78125
      ],
      "first_place_rate": 0.6875,
      "games": 96,
      "mean_rank": 1.3958333333333333,
      "mean_rank_ci": [
        1.28125,
        1.5208333333333333
      ],
      "mean_terminal_margin": -1.8645833333333333,
      "mean_terminal_score": 42.020833333333336,
      "seed_count": 24
    },
    "X04": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8333333333333334,
        0.9583333333333334
      ],
      "first_place_rate": 0.8958333333333334,
      "games": 96,
      "mean_rank": 1.15625,
      "mean_rank_ci": [
        1.0625,
        1.2604166666666667
      ],
      "mean_terminal_margin": -0.9479166666666666,
      "mean_terminal_score": 51.4375,
      "seed_count": 24
    },
    "X05": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6458333333333334,
        0.8125
      ],
      "first_place_rate": 0.7291666666666666,
      "games": 96,
      "mean_rank": 1.3645833333333333,
      "mean_rank_ci": [
        1.2291666666666667,
        1.5104166666666667
      ],
      "mean_terminal_margin": -1.8333333333333333,
      "mean_terminal_score": 45.1875,
      "seed_count": 24
    },
    "X06": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.625,
        0.7916666666666666
      ],
      "first_place_rate": 0.7083333333333334,
      "games": 96,
      "mean_rank": 1.3958333333333333,
      "mean_rank_ci": [
        1.2708333333333333,
        1.53125
      ],
      "mean_terminal_margin": -2.0416666666666665,
      "mean_terminal_score": 47.822916666666664,
      "seed_count": 24
    },
    "X07": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8541666666666666,
        0.96875
      ],
      "first_place_rate": 0.9166666666666666,
      "games": 96,
      "mean_rank": 1.1041666666666667,
      "mean_rank_ci": [
        1.0416666666666667,
        1.1770833333333333
      ],
      "mean_terminal_margin": -0.25,
      "mean_terminal_score": 45.9375,
      "seed_count": 24
    },
    "X08": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5625,
        0.7708333333333334
      ],
      "first_place_rate": 0.6666666666666666,
      "games": 96,
      "mean_rank": 1.40625,
      "mean_rank_ci": [
        1.2708333333333333,
        1.5520833333333333
      ],
      "mean_terminal_margin": -2.2916666666666665,
      "mean_terminal_score": 42.895833333333336,
      "seed_count": 24
    },
    "X09": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.78125,
        0.9166666666666666
      ],
      "first_place_rate": 0.8541666666666666,
      "games": 96,
      "mean_rank": 1.1770833333333333,
      "mean_rank_ci": [
        1.09375,
        1.2708333333333333
      ],
      "mean_terminal_margin": -0.7395833333333334,
      "mean_terminal_score": 43.375,
      "seed_count": 24
    }
  },
  "s0U": {
    "D01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.78125,
        0.8854166666666666
      ],
      "first_place_rate": 0.8333333333333334,
      "games": 96,
      "mean_rank": 1.1666666666666667,
      "mean_rank_ci": [
        1.1145833333333333,
        1.21875
      ],
      "mean_terminal_margin": -0.4479166666666667,
      "mean_terminal_score": 20.65625,
      "seed_count": 24
    },
    "D02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8958333333333334,
        0.9895833333333334
      ],
      "first_place_rate": 0.9479166666666666,
      "games": 96,
      "mean_rank": 1.0625,
      "mean_rank_ci": [
        1.0104166666666667,
        1.125
      ],
      "mean_terminal_margin": -0.125,
      "mean_terminal_score": 26.739583333333332,
      "seed_count": 24
    },
    "D03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.90625,
        0.9895833333333334
      ],
      "first_place_rate": 0.9479166666666666,
      "games": 96,
      "mean_rank": 1.0625,
      "mean_rank_ci": [
        1.0208333333333333,
        1.1145833333333333
      ],
      "mean_terminal_margin": -0.25,
      "mean_terminal_score": 26.364583333333332,
      "seed_count": 24
    },
    "H01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.21875,
        0.4166666666666667
      ],
      "first_place_rate": 0.3125,
      "games": 96,
      "mean_rank": 2.0416666666666665,
      "mean_rank_ci": [
        1.8645833333333333,
        2.21875
      ],
      "mean_terminal_margin": -4.020833333333333,
      "mean_terminal_score": 12.916666666666666,
      "seed_count": 24
    },
    "H02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5,
        0.6666666666666666
      ],
      "first_place_rate": 0.5833333333333334,
      "games": 96,
      "mean_rank": 1.9166666666666667,
      "mean_rank_ci": [
        1.7083333333333333,
        2.125
      ],
      "mean_terminal_margin": -1.9895833333333333,
      "mean_terminal_score": 17.416666666666668,
      "seed_count": 24
    },
    "H03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4895833333333333,
        0.6770833333333334
      ],
      "first_place_rate": 0.5833333333333334,
      "games": 96,
      "mean_rank": 1.7083333333333333,
      "mean_rank_ci": [
        1.5520833333333333,
        1.8648437499999961
      ],
      "mean_terminal_margin": -1.6875,
      "mean_terminal_score": 17.927083333333332,
      "seed_count": 24
    },
    "M10_S_NEW_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5416666666666666,
        0.78125
      ],
      "first_place_rate": 0.6666666666666666,
      "games": 96,
      "mean_rank": 1.4791666666666667,
      "mean_rank_ci": [
        1.3020833333333333,
        1.65625
      ],
      "mean_terminal_margin": -2.4166666666666665,
      "mean_terminal_score": 42.729166666666664,
      "seed_count": 24
    },
    "M11_S_OLD_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5416666666666666,
        0.7395833333333334
      ],
      "first_place_rate": 0.6354166666666666,
      "games": 96,
      "mean_rank": 1.4479166666666667,
      "mean_rank_ci": [
        1.3229166666666667,
        1.5729166666666667
      ],
      "mean_terminal_margin": -1.84375,
      "mean_terminal_score": 43.59375,
      "seed_count": 24
    },
    "M12_S_NEW_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5520833333333334,
        0.7604166666666666
      ],
      "first_place_rate": 0.65625,
      "games": 96,
      "mean_rank": 1.4791666666666667,
      "mean_rank_ci": [
        1.3229166666666667,
        1.6354166666666667
      ],
      "mean_terminal_margin": -2.375,
      "mean_terminal_score": 44.947916666666664,
      "seed_count": 24
    },
    "M13_EXPERT_TRIPLE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5833333333333334,
        0.78125
      ],
      "first_place_rate": 0.6875,
      "games": 96,
      "mean_rank": 1.3229166666666667,
      "mean_rank_ci": [
        1.2291666666666667,
        1.4270833333333333
      ],
      "mean_terminal_margin": -2.0625,
      "mean_terminal_score": 45.84375,
      "seed_count": 24
    },
    "M1_RRR": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 40.270833333333336,
      "seed_count": 24
    },
    "M2_SSS": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.34375,
        0.53125
      ],
      "first_place_rate": 0.4375,
      "games": 96,
      "mean_rank": 1.9895833333333333,
      "mean_rank_ci": [
        1.7604166666666667,
        2.2291666666666665
      ],
      "mean_terminal_margin": -4.3125,
      "mean_terminal_score": 39.020833333333336,
      "seed_count": 24
    },
    "M3_D0_3": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8854166666666666,
        0.9791666666666666
      ],
      "first_place_rate": 0.9375,
      "games": 96,
      "mean_rank": 1.0729166666666667,
      "mean_rank_ci": [
        1.0208333333333333,
        1.1354166666666667
      ],
      "mean_terminal_margin": -0.08333333333333333,
      "mean_terminal_score": 15.3125,
      "seed_count": 24
    },
    "M4_ABC": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 22.5625,
      "seed_count": 24
    },
    "M5_S_OLD_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.125,
        0.3020833333333333
      ],
      "first_place_rate": 0.20833333333333334,
      "games": 96,
      "mean_rank": 1.9479166666666667,
      "mean_rank_ci": [
        1.8020833333333333,
        2.09375
      ],
      "mean_terminal_margin": -6.229166666666667,
      "mean_terminal_score": 39.270833333333336,
      "seed_count": 24
    },
    "M6_S_NEW_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.09375,
        0.25
      ],
      "first_place_rate": 0.16666666666666666,
      "games": 96,
      "mean_rank": 1.9479166666666667,
      "mean_rank_ci": [
        1.84375,
        2.0520833333333335
      ],
      "mean_terminal_margin": -7.322916666666667,
      "mean_terminal_score": 38.90625,
      "seed_count": 24
    },
    "M7_S_OLD_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4270833333333333,
        0.6666666666666666
      ],
      "first_place_rate": 0.5416666666666666,
      "games": 96,
      "mean_rank": 1.6458333333333333,
      "mean_rank_ci": [
        1.4375,
        1.875
      ],
      "mean_terminal_margin": -3.0104166666666665,
      "mean_terminal_score": 44.375,
      "seed_count": 24
    },
    "M8_S_NEW_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4166666666666667,
        0.6354166666666666
      ],
      "first_place_rate": 0.5208333333333334,
      "games": 96,
      "mean_rank": 1.65625,
      "mean_rank_ci": [
        1.4895833333333333,
        1.8333333333333333
      ],
      "mean_terminal_margin": -3.1979166666666665,
      "mean_terminal_score": 44.9375,
      "seed_count": 24
    },
    "M9_S_OLD_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6145833333333334,
        0.7916666666666666
      ],
      "first_place_rate": 0.7083333333333334,
      "games": 96,
      "mean_rank": 1.4166666666666667,
      "mean_rank_ci": [
        1.28125,
        1.5625
      ],
      "mean_terminal_margin": -1.6354166666666667,
      "mean_terminal_score": 42.5625,
      "seed_count": 24
    },
    "X01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6041666666666666,
        0.7604166666666666
      ],
      "first_place_rate": 0.6875,
      "games": 96,
      "mean_rank": 1.4166666666666667,
      "mean_rank_ci": [
        1.3020833333333333,
        1.5416666666666667
      ],
      "mean_terminal_margin": -1.59375,
      "mean_terminal_score": 45.052083333333336,
      "seed_count": 24
    },
    "X02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7916666666666666,
        0.9166666666666666
      ],
      "first_place_rate": 0.8541666666666666,
      "games": 96,
      "mean_rank": 1.1979166666666667,
      "mean_rank_ci": [
        1.1041666666666667,
        1.3020833333333333
      ],
      "mean_terminal_margin": -0.7395833333333334,
      "mean_terminal_score": 49.40625,
      "seed_count": 24
    },
    "X03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7604166666666666,
        0.9166666666666666
      ],
      "first_place_rate": 0.84375,
      "games": 96,
      "mean_rank": 1.1666666666666667,
      "mean_rank_ci": [
        1.0833333333333333,
        1.2604166666666667
      ],
      "mean_terminal_margin": -0.78125,
      "mean_terminal_score": 44.854166666666664,
      "seed_count": 24
    },
    "X04": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7395833333333334,
        0.90625
      ],
      "first_place_rate": 0.8229166666666666,
      "games": 96,
      "mean_rank": 1.21875,
      "mean_rank_ci": [
        1.125,
        1.3229166666666667
      ],
      "mean_terminal_margin": -0.90625,
      "mean_terminal_score": 50.541666666666664,
      "seed_count": 24
    },
    "X05": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6145833333333334,
        0.8229166666666666
      ],
      "first_place_rate": 0.71875,
      "games": 96,
      "mean_rank": 1.40625,
      "mean_rank_ci": [
        1.25,
        1.5729166666666667
      ],
      "mean_terminal_margin": -1.9479166666666667,
      "mean_terminal_score": 44.927083333333336,
      "seed_count": 24
    },
    "X06": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.71875,
        0.84375
      ],
      "first_place_rate": 0.78125,
      "games": 96,
      "mean_rank": 1.3541666666666667,
      "mean_rank_ci": [
        1.2395833333333333,
        1.4791666666666667
      ],
      "mean_terminal_margin": -1.8333333333333333,
      "mean_terminal_score": 48.479166666666664,
      "seed_count": 24
    },
    "X07": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.90625,
        0.9791666666666666
      ],
      "first_place_rate": 0.9479166666666666,
      "games": 96,
      "mean_rank": 1.0625,
      "mean_rank_ci": [
        1.0208333333333333,
        1.1145833333333333
      ],
      "mean_terminal_margin": -0.15625,
      "mean_terminal_score": 46.145833333333336,
      "seed_count": 24
    },
    "X08": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.625,
        0.84375
      ],
      "first_place_rate": 0.7395833333333334,
      "games": 96,
      "mean_rank": 1.3333333333333333,
      "mean_rank_ci": [
        1.1979166666666667,
        1.4895833333333333
      ],
      "mean_terminal_margin": -1.90625,
      "mean_terminal_score": 43.822916666666664,
      "seed_count": 24
    },
    "X09": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.78125,
        0.90625
      ],
      "first_place_rate": 0.84375,
      "games": 96,
      "mean_rank": 1.1875,
      "mean_rank_ci": [
        1.1041666666666667,
        1.2708333333333333
      ],
      "mean_terminal_margin": -0.5104166666666666,
      "mean_terminal_score": 43.864583333333336,
      "seed_count": 24
    }
  },
  "s0W": {
    "D01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6041666666666666,
        0.8125
      ],
      "first_place_rate": 0.7083333333333334,
      "games": 96,
      "mean_rank": 1.3125,
      "mean_rank_ci": [
        1.1979166666666667,
        1.4375
      ],
      "mean_terminal_margin": -0.8333333333333334,
      "mean_terminal_score": 16.989583333333332,
      "seed_count": 24
    },
    "D02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.71875,
        0.9166666666666666
      ],
      "first_place_rate": 0.8229166666666666,
      "games": 96,
      "mean_rank": 1.21875,
      "mean_rank_ci": [
        1.1041666666666667,
        1.3541666666666667
      ],
      "mean_terminal_margin": -0.90625,
      "mean_terminal_score": 24.770833333333332,
      "seed_count": 24
    },
    "D03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7916666666666666,
        0.9166666666666666
      ],
      "first_place_rate": 0.8541666666666666,
      "games": 96,
      "mean_rank": 1.25,
      "mean_rank_ci": [
        1.1354166666666667,
        1.3854166666666667
      ],
      "mean_terminal_margin": -1.2916666666666667,
      "mean_terminal_score": 24.583333333333332,
      "seed_count": 24
    },
    "H01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.17708333333333334,
        0.3229166666666667
      ],
      "first_place_rate": 0.25,
      "games": 96,
      "mean_rank": 2.15625,
      "mean_rank_ci": [
        1.9583333333333333,
        2.3645833333333335
      ],
      "mean_terminal_margin": -5.604166666666667,
      "mean_terminal_score": 13.427083333333334,
      "seed_count": 24
    },
    "H02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.3020833333333333,
        0.5104166666666666
      ],
      "first_place_rate": 0.40625,
      "games": 96,
      "mean_rank": 2.1041666666666665,
      "mean_rank_ci": [
        1.8854166666666667,
        2.3229166666666665
      ],
      "mean_terminal_margin": -2.4791666666666665,
      "mean_terminal_score": 13.427083333333334,
      "seed_count": 24
    },
    "H03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.40625,
        0.6145833333333334
      ],
      "first_place_rate": 0.5104166666666666,
      "games": 96,
      "mean_rank": 1.90625,
      "mean_rank_ci": [
        1.6666666666666667,
        2.15625
      ],
      "mean_terminal_margin": -2.0625,
      "mean_terminal_score": 15.729166666666666,
      "seed_count": 24
    },
    "M10_S_NEW_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4583333333333333,
        0.6875
      ],
      "first_place_rate": 0.5729166666666666,
      "games": 96,
      "mean_rank": 1.5416666666666667,
      "mean_rank_ci": [
        1.3958333333333333,
        1.6875
      ],
      "mean_terminal_margin": -3.0104166666666665,
      "mean_terminal_score": 41.833333333333336,
      "seed_count": 24
    },
    "M11_S_OLD_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4895833333333333,
        0.6979166666666666
      ],
      "first_place_rate": 0.59375,
      "games": 96,
      "mean_rank": 1.5208333333333333,
      "mean_rank_ci": [
        1.375,
        1.6666666666666667
      ],
      "mean_terminal_margin": -2.75,
      "mean_terminal_score": 43.614583333333336,
      "seed_count": 24
    },
    "M12_S_NEW_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4270833333333333,
        0.6354166666666666
      ],
      "first_place_rate": 0.53125,
      "games": 96,
      "mean_rank": 1.625,
      "mean_rank_ci": [
        1.4583333333333333,
        1.8020833333333333
      ],
      "mean_terminal_margin": -3.0729166666666665,
      "mean_terminal_score": 43.177083333333336,
      "seed_count": 24
    },
    "M13_EXPERT_TRIPLE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6770833333333334,
        0.8541666666666666
      ],
      "first_place_rate": 0.7604166666666666,
      "games": 96,
      "mean_rank": 1.2708333333333333,
      "mean_rank_ci": [
        1.1664062500000003,
        1.3854166666666667
      ],
      "mean_terminal_margin": -1.7708333333333333,
      "mean_terminal_score": 47.0,
      "seed_count": 24
    },
    "M1_RRR": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 40.604166666666664,
      "seed_count": 24
    },
    "M2_SSS": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.3229166666666667,
        0.5416666666666666
      ],
      "first_place_rate": 0.4270833333333333,
      "games": 96,
      "mean_rank": 2.0,
      "mean_rank_ci": [
        1.7708333333333333,
        2.2291666666666665
      ],
      "mean_terminal_margin": -4.583333333333333,
      "mean_terminal_score": 40.354166666666664,
      "seed_count": 24
    },
    "M3_D0_3": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.90625,
        1.0
      ],
      "first_place_rate": 0.9583333333333334,
      "games": 96,
      "mean_rank": 1.0416666666666667,
      "mean_rank_ci": [
        1.0,
        1.09375
      ],
      "mean_terminal_margin": -0.041666666666666664,
      "mean_terminal_score": 14.614583333333334,
      "seed_count": 24
    },
    "M4_ABC": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 22.010416666666668,
      "seed_count": 24
    },
    "M5_S_OLD_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.16666666666666666,
        0.3645833333333333
      ],
      "first_place_rate": 0.2604166666666667,
      "games": 96,
      "mean_rank": 1.9270833333333333,
      "mean_rank_ci": [
        1.78125,
        2.0729166666666665
      ],
      "mean_terminal_margin": -7.572916666666667,
      "mean_terminal_score": 39.78125,
      "seed_count": 24
    },
    "M6_S_NEW_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.16666666666666666,
        0.3645833333333333
      ],
      "first_place_rate": 0.2604166666666667,
      "games": 96,
      "mean_rank": 1.9375,
      "mean_rank_ci": [
        1.78125,
        2.1041666666666665
      ],
      "mean_terminal_margin": -7.78125,
      "mean_terminal_score": 41.145833333333336,
      "seed_count": 24
    },
    "M7_S_OLD_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4479166666666667,
        0.65625
      ],
      "first_place_rate": 0.5520833333333334,
      "games": 96,
      "mean_rank": 1.6979166666666667,
      "mean_rank_ci": [
        1.4895833333333333,
        1.9270833333333333
      ],
      "mean_terminal_margin": -3.3333333333333335,
      "mean_terminal_score": 45.59375,
      "seed_count": 24
    },
    "M8_S_NEW_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.40625,
        0.6145833333333334
      ],
      "first_place_rate": 0.5104166666666666,
      "games": 96,
      "mean_rank": 1.6979166666666667,
      "mean_rank_ci": [
        1.53125,
        1.875
      ],
      "mean_terminal_margin": -3.5625,
      "mean_terminal_score": 43.927083333333336,
      "seed_count": 24
    },
    "M9_S_OLD_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5104166666666666,
        0.8020833333333334
      ],
      "first_place_rate": 0.6666666666666666,
      "games": 96,
      "mean_rank": 1.4270833333333333,
      "mean_rank_ci": [
        1.2395833333333333,
        1.6354166666666667
      ],
      "mean_terminal_margin": -2.4479166666666665,
      "mean_terminal_score": 41.364583333333336,
      "seed_count": 24
    },
    "X01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7916666666666666,
        0.8958333333333334
      ],
      "first_place_rate": 0.84375,
      "games": 96,
      "mean_rank": 1.2291666666666667,
      "mean_rank_ci": [
        1.1354166666666667,
        1.34375
      ],
      "mean_terminal_margin": -0.7395833333333334,
      "mean_terminal_score": 46.447916666666664,
      "seed_count": 24
    },
    "X02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7708333333333334,
        0.9166666666666666
      ],
      "first_place_rate": 0.84375,
      "games": 96,
      "mean_rank": 1.2083333333333333,
      "mean_rank_ci": [
        1.1041666666666667,
        1.3229166666666667
      ],
      "mean_terminal_margin": -0.8541666666666666,
      "mean_terminal_score": 49.760416666666664,
      "seed_count": 24
    },
    "X03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.78125,
        0.9166666666666666
      ],
      "first_place_rate": 0.8541666666666666,
      "games": 96,
      "mean_rank": 1.1979166666666667,
      "mean_rank_ci": [
        1.09375,
        1.3125
      ],
      "mean_terminal_margin": -0.9270833333333334,
      "mean_terminal_score": 43.302083333333336,
      "seed_count": 24
    },
    "X04": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7708333333333334,
        0.9270833333333334
      ],
      "first_place_rate": 0.8541666666666666,
      "games": 96,
      "mean_rank": 1.1666666666666667,
      "mean_rank_ci": [
        1.0729166666666667,
        1.2916666666666667
      ],
      "mean_terminal_margin": -0.6875,
      "mean_terminal_score": 52.125,
      "seed_count": 24
    },
    "X05": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5625,
        0.78125
      ],
      "first_place_rate": 0.6770833333333334,
      "games": 96,
      "mean_rank": 1.40625,
      "mean_rank_ci": [
        1.2604166666666667,
        1.5729166666666667
      ],
      "mean_terminal_margin": -2.0208333333333335,
      "mean_terminal_score": 45.010416666666664,
      "seed_count": 24
    },
    "X06": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.75,
        0.8854166666666666
      ],
      "first_place_rate": 0.8229166666666666,
      "games": 96,
      "mean_rank": 1.2604166666666667,
      "mean_rank_ci": [
        1.15625,
        1.3645833333333333
      ],
      "mean_terminal_margin": -1.0416666666666667,
      "mean_terminal_score": 49.979166666666664,
      "seed_count": 24
    },
    "X07": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.84375,
        0.9583333333333334
      ],
      "first_place_rate": 0.90625,
      "games": 96,
      "mean_rank": 1.125,
      "mean_rank_ci": [
        1.0416666666666667,
        1.2291666666666667
      ],
      "mean_terminal_margin": -0.5208333333333334,
      "mean_terminal_score": 46.40625,
      "seed_count": 24
    },
    "X08": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5729166666666666,
        0.7395833333333334
      ],
      "first_place_rate": 0.65625,
      "games": 96,
      "mean_rank": 1.4375,
      "mean_rank_ci": [
        1.3125,
        1.5625
      ],
      "mean_terminal_margin": -2.2916666666666665,
      "mean_terminal_score": 43.427083333333336,
      "seed_count": 24
    },
    "X09": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8020833333333334,
        0.9166666666666666
      ],
      "first_place_rate": 0.8645833333333334,
      "games": 96,
      "mean_rank": 1.1666666666666667,
      "mean_rank_ci": [
        1.09375,
        1.2395833333333333
      ],
      "mean_terminal_margin": -0.8333333333333334,
      "mean_terminal_score": 44.333333333333336,
      "seed_count": 24
    }
  },
  "s1U": {
    "D01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.84375,
        0.9583333333333334
      ],
      "first_place_rate": 0.90625,
      "games": 96,
      "mean_rank": 1.09375,
      "mean_rank_ci": [
        1.0416666666666667,
        1.15625
      ],
      "mean_terminal_margin": -0.40625,
      "mean_terminal_score": 21.885416666666668,
      "seed_count": 24
    },
    "D02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.90625,
        0.9895833333333334
      ],
      "first_place_rate": 0.9479166666666666,
      "games": 96,
      "mean_rank": 1.0625,
      "mean_rank_ci": [
        1.0208333333333333,
        1.1145833333333333
      ],
      "mean_terminal_margin": -0.11458333333333333,
      "mean_terminal_score": 27.052083333333332,
      "seed_count": 24
    },
    "D03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.90625,
        0.9895833333333334
      ],
      "first_place_rate": 0.9479166666666666,
      "games": 96,
      "mean_rank": 1.0625,
      "mean_rank_ci": [
        1.0208333333333333,
        1.125
      ],
      "mean_terminal_margin": -0.09375,
      "mean_terminal_score": 26.208333333333332,
      "seed_count": 24
    },
    "H01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.25,
        0.4583333333333333
      ],
      "first_place_rate": 0.3541666666666667,
      "games": 96,
      "mean_rank": 1.96875,
      "mean_rank_ci": [
        1.7916666666666667,
        2.1666666666666665
      ],
      "mean_terminal_margin": -4.416666666666667,
      "mean_terminal_score": 14.697916666666666,
      "seed_count": 24
    },
    "H02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5625,
        0.7604166666666666
      ],
      "first_place_rate": 0.6666666666666666,
      "games": 96,
      "mean_rank": 1.6145833333333333,
      "mean_rank_ci": [
        1.4166666666666667,
        1.8229166666666667
      ],
      "mean_terminal_margin": -1.4583333333333333,
      "mean_terminal_score": 18.729166666666668,
      "seed_count": 24
    },
    "H03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6770833333333334,
        0.84375
      ],
      "first_place_rate": 0.7604166666666666,
      "games": 96,
      "mean_rank": 1.4583333333333333,
      "mean_rank_ci": [
        1.28125,
        1.6458333333333333
      ],
      "mean_terminal_margin": -0.9375,
      "mean_terminal_score": 18.802083333333332,
      "seed_count": 24
    },
    "M10_S_NEW_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5729166666666666,
        0.7604166666666666
      ],
      "first_place_rate": 0.6666666666666666,
      "games": 96,
      "mean_rank": 1.4166666666666667,
      "mean_rank_ci": [
        1.3020833333333333,
        1.53125
      ],
      "mean_terminal_margin": -2.21875,
      "mean_terminal_score": 42.510416666666664,
      "seed_count": 24
    },
    "M11_S_OLD_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4895833333333333,
        0.71875
      ],
      "first_place_rate": 0.6041666666666666,
      "games": 96,
      "mean_rank": 1.5729166666666667,
      "mean_rank_ci": [
        1.40625,
        1.7395833333333333
      ],
      "mean_terminal_margin": -2.5,
      "mean_terminal_score": 43.385416666666664,
      "seed_count": 24
    },
    "M12_S_NEW_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5625,
        0.7604166666666666
      ],
      "first_place_rate": 0.6666666666666666,
      "games": 96,
      "mean_rank": 1.5104166666666667,
      "mean_rank_ci": [
        1.375,
        1.6458333333333333
      ],
      "mean_terminal_margin": -2.125,
      "mean_terminal_score": 45.15625,
      "seed_count": 24
    },
    "M13_EXPERT_TRIPLE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6875,
        0.8333333333333334
      ],
      "first_place_rate": 0.7604166666666666,
      "games": 96,
      "mean_rank": 1.25,
      "mean_rank_ci": [
        1.1666666666666667,
        1.3333333333333333
      ],
      "mean_terminal_margin": -1.4375,
      "mean_terminal_score": 47.270833333333336,
      "seed_count": 24
    },
    "M1_RRR": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 41.854166666666664,
      "seed_count": 24
    },
    "M2_SSS": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.3333333333333333,
        0.5208333333333334
      ],
      "first_place_rate": 0.4270833333333333,
      "games": 96,
      "mean_rank": 2.0104166666666665,
      "mean_rank_ci": [
        1.8229166666666667,
        2.2083333333333335
      ],
      "mean_terminal_margin": -4.197916666666667,
      "mean_terminal_score": 40.0625,
      "seed_count": 24
    },
    "M3_D0_3": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7604166666666666,
        0.8958333333333334
      ],
      "first_place_rate": 0.8333333333333334,
      "games": 96,
      "mean_rank": 1.1875,
      "mean_rank_ci": [
        1.1145833333333333,
        1.2708333333333333
      ],
      "mean_terminal_margin": -0.22916666666666666,
      "mean_terminal_score": 13.21875,
      "seed_count": 24
    },
    "M4_ABC": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 21.916666666666668,
      "seed_count": 24
    },
    "M5_S_OLD_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.21875,
        0.40625
      ],
      "first_place_rate": 0.3125,
      "games": 96,
      "mean_rank": 1.7708333333333333,
      "mean_rank_ci": [
        1.65625,
        1.8854166666666667
      ],
      "mean_terminal_margin": -5.583333333333333,
      "mean_terminal_score": 44.041666666666664,
      "seed_count": 24
    },
    "M6_S_NEW_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.22916666666666666,
        0.375
      ],
      "first_place_rate": 0.3020833333333333,
      "games": 96,
      "mean_rank": 1.7916666666666667,
      "mean_rank_ci": [
        1.6770833333333333,
        1.9166666666666667
      ],
      "mean_terminal_margin": -6.510416666666667,
      "mean_terminal_score": 43.322916666666664,
      "seed_count": 24
    },
    "M7_S_OLD_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5833333333333334,
        0.7916666666666666
      ],
      "first_place_rate": 0.6875,
      "games": 96,
      "mean_rank": 1.4583333333333333,
      "mean_rank_ci": [
        1.2916666666666667,
        1.625
      ],
      "mean_terminal_margin": -2.0833333333333335,
      "mean_terminal_score": 45.614583333333336,
      "seed_count": 24
    },
    "M8_S_NEW_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5625,
        0.78125
      ],
      "first_place_rate": 0.6770833333333334,
      "games": 96,
      "mean_rank": 1.5104166666666667,
      "mean_rank_ci": [
        1.3229166666666667,
        1.7291666666666667
      ],
      "mean_terminal_margin": -2.875,
      "mean_terminal_score": 47.0625,
      "seed_count": 24
    },
    "M9_S_OLD_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.59375,
        0.7604166666666666
      ],
      "first_place_rate": 0.6770833333333334,
      "games": 96,
      "mean_rank": 1.40625,
      "mean_rank_ci": [
        1.3020833333333333,
        1.5208333333333333
      ],
      "mean_terminal_margin": -2.4375,
      "mean_terminal_score": 43.46875,
      "seed_count": 24
    },
    "X01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6458333333333334,
        0.8333333333333334
      ],
      "first_place_rate": 0.7395833333333334,
      "games": 96,
      "mean_rank": 1.3958333333333333,
      "mean_rank_ci": [
        1.25,
        1.5520833333333333
      ],
      "mean_terminal_margin": -1.625,
      "mean_terminal_score": 44.885416666666664,
      "seed_count": 24
    },
    "X02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7604166666666666,
        0.90625
      ],
      "first_place_rate": 0.8333333333333334,
      "games": 96,
      "mean_rank": 1.2083333333333333,
      "mean_rank_ci": [
        1.1145833333333333,
        1.3125
      ],
      "mean_terminal_margin": -0.7291666666666666,
      "mean_terminal_score": 47.458333333333336,
      "seed_count": 24
    },
    "X03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6666666666666666,
        0.8125
      ],
      "first_place_rate": 0.7395833333333334,
      "games": 96,
      "mean_rank": 1.3125,
      "mean_rank_ci": [
        1.2291666666666667,
        1.3958333333333333
      ],
      "mean_terminal_margin": -1.4166666666666667,
      "mean_terminal_score": 43.302083333333336,
      "seed_count": 24
    },
    "X04": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7708333333333334,
        0.9270833333333334
      ],
      "first_place_rate": 0.8541666666666666,
      "games": 96,
      "mean_rank": 1.1979166666666667,
      "mean_rank_ci": [
        1.09375,
        1.3229166666666667
      ],
      "mean_terminal_margin": -0.9895833333333334,
      "mean_terminal_score": 51.291666666666664,
      "seed_count": 24
    },
    "X05": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6041666666666666,
        0.78125
      ],
      "first_place_rate": 0.6979166666666666,
      "games": 96,
      "mean_rank": 1.375,
      "mean_rank_ci": [
        1.2604166666666667,
        1.4895833333333333
      ],
      "mean_terminal_margin": -1.5,
      "mean_terminal_score": 46.354166666666664,
      "seed_count": 24
    },
    "X06": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6666666666666666,
        0.84375
      ],
      "first_place_rate": 0.7604166666666666,
      "games": 96,
      "mean_rank": 1.25,
      "mean_rank_ci": [
        1.1666666666666667,
        1.34375
      ],
      "mean_terminal_margin": -1.53125,
      "mean_terminal_score": 49.59375,
      "seed_count": 24
    },
    "X07": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7708333333333334,
        0.9270833333333334
      ],
      "first_place_rate": 0.8541666666666666,
      "games": 96,
      "mean_rank": 1.1770833333333333,
      "mean_rank_ci": [
        1.09375,
        1.2708333333333333
      ],
      "mean_terminal_margin": -0.4166666666666667,
      "mean_terminal_score": 44.854166666666664,
      "seed_count": 24
    },
    "X08": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6458333333333334,
        0.8229166666666666
      ],
      "first_place_rate": 0.7395833333333334,
      "games": 96,
      "mean_rank": 1.3333333333333333,
      "mean_rank_ci": [
        1.1979166666666667,
        1.4895833333333333
      ],
      "mean_terminal_margin": -1.59375,
      "mean_terminal_score": 44.71875,
      "seed_count": 24
    },
    "X09": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6875,
        0.8645833333333334
      ],
      "first_place_rate": 0.78125,
      "games": 96,
      "mean_rank": 1.2708333333333333,
      "mean_rank_ci": [
        1.15625,
        1.3958333333333333
      ],
      "mean_terminal_margin": -1.1354166666666667,
      "mean_terminal_score": 42.427083333333336,
      "seed_count": 24
    }
  },
  "s1W": {
    "D01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.625,
        0.8125
      ],
      "first_place_rate": 0.71875,
      "games": 96,
      "mean_rank": 1.3333333333333333,
      "mean_rank_ci": [
        1.21875,
        1.4583333333333333
      ],
      "mean_terminal_margin": -0.8020833333333334,
      "mean_terminal_score": 16.9375,
      "seed_count": 24
    },
    "D02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8541666666666666,
        0.96875
      ],
      "first_place_rate": 0.9166666666666666,
      "games": 96,
      "mean_rank": 1.125,
      "mean_rank_ci": [
        1.0416666666666667,
        1.2291666666666667
      ],
      "mean_terminal_margin": -0.4375,
      "mean_terminal_score": 26.84375,
      "seed_count": 24
    },
    "D03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.90625,
        0.9895833333333334
      ],
      "first_place_rate": 0.9479166666666666,
      "games": 96,
      "mean_rank": 1.0833333333333333,
      "mean_rank_ci": [
        1.0208333333333333,
        1.1666666666666667
      ],
      "mean_terminal_margin": -0.3958333333333333,
      "mean_terminal_score": 27.020833333333332,
      "seed_count": 24
    },
    "H01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.16666666666666666,
        0.3645833333333333
      ],
      "first_place_rate": 0.2604166666666667,
      "games": 96,
      "mean_rank": 2.2395833333333335,
      "mean_rank_ci": [
        2.03125,
        2.4479166666666665
      ],
      "mean_terminal_margin": -5.520833333333333,
      "mean_terminal_score": 14.09375,
      "seed_count": 24
    },
    "H02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6041666666666666,
        0.8023437499999962
      ],
      "first_place_rate": 0.7083333333333334,
      "games": 96,
      "mean_rank": 1.5729166666666667,
      "mean_rank_ci": [
        1.3541666666666667,
        1.84375
      ],
      "mean_terminal_margin": -1.5104166666666667,
      "mean_terminal_score": 19.21875,
      "seed_count": 24
    },
    "H03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5729166666666666,
        0.7604166666666666
      ],
      "first_place_rate": 0.6666666666666666,
      "games": 96,
      "mean_rank": 1.75,
      "mean_rank_ci": [
        1.53125,
        1.9895833333333333
      ],
      "mean_terminal_margin": -2.0416666666666665,
      "mean_terminal_score": 18.114583333333332,
      "seed_count": 24
    },
    "M10_S_NEW_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5833333333333334,
        0.7291666666666666
      ],
      "first_place_rate": 0.65625,
      "games": 96,
      "mean_rank": 1.4895833333333333,
      "mean_rank_ci": [
        1.3541666666666667,
        1.6354166666666667
      ],
      "mean_terminal_margin": -2.5104166666666665,
      "mean_terminal_score": 42.802083333333336,
      "seed_count": 24
    },
    "M11_S_OLD_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5104166666666666,
        0.7083333333333334
      ],
      "first_place_rate": 0.6041666666666666,
      "games": 96,
      "mean_rank": 1.5104166666666667,
      "mean_rank_ci": [
        1.3645833333333333,
        1.6666666666666667
      ],
      "mean_terminal_margin": -2.2291666666666665,
      "mean_terminal_score": 44.729166666666664,
      "seed_count": 24
    },
    "M12_S_NEW_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5729166666666666,
        0.7395833333333334
      ],
      "first_place_rate": 0.65625,
      "games": 96,
      "mean_rank": 1.4791666666666667,
      "mean_rank_ci": [
        1.34375,
        1.6145833333333333
      ],
      "mean_terminal_margin": -1.9895833333333333,
      "mean_terminal_score": 45.3125,
      "seed_count": 24
    },
    "M13_EXPERT_TRIPLE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5520833333333334,
        0.75
      ],
      "first_place_rate": 0.65625,
      "games": 96,
      "mean_rank": 1.3854166666666667,
      "mean_rank_ci": [
        1.2708333333333333,
        1.5
      ],
      "mean_terminal_margin": -2.0520833333333335,
      "mean_terminal_score": 46.0625,
      "seed_count": 24
    },
    "M1_RRR": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.96875,
        1.0
      ],
      "first_place_rate": 0.9895833333333334,
      "games": 96,
      "mean_rank": 1.0104166666666667,
      "mean_rank_ci": [
        1.0,
        1.03125
      ],
      "mean_terminal_margin": -0.03125,
      "mean_terminal_score": 41.0625,
      "seed_count": 24
    },
    "M2_SSS": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.34375,
        0.5104166666666666
      ],
      "first_place_rate": 0.4270833333333333,
      "games": 96,
      "mean_rank": 2.0416666666666665,
      "mean_rank_ci": [
        1.875,
        2.21875
      ],
      "mean_terminal_margin": -4.979166666666667,
      "mean_terminal_score": 39.604166666666664,
      "seed_count": 24
    },
    "M3_D0_3": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8541666666666666,
        0.9791666666666666
      ],
      "first_place_rate": 0.9270833333333334,
      "games": 96,
      "mean_rank": 1.0729166666666667,
      "mean_rank_ci": [
        1.0208333333333333,
        1.1458333333333333
      ],
      "mean_terminal_margin": -0.08333333333333333,
      "mean_terminal_score": 13.020833333333334,
      "seed_count": 24
    },
    "M4_ABC": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 21.895833333333332,
      "seed_count": 24
    },
    "M5_S_OLD_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.22916666666666666,
        0.4166666666666667
      ],
      "first_place_rate": 0.3229166666666667,
      "games": 96,
      "mean_rank": 1.7604166666666667,
      "mean_rank_ci": [
        1.6458333333333333,
        1.875
      ],
      "mean_terminal_margin": -6.416666666666667,
      "mean_terminal_score": 42.59375,
      "seed_count": 24
    },
    "M6_S_NEW_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.28125,
        0.4583333333333333
      ],
      "first_place_rate": 0.3645833333333333,
      "games": 96,
      "mean_rank": 1.6875,
      "mean_rank_ci": [
        1.5833333333333333,
        1.7916666666666667
      ],
      "mean_terminal_margin": -6.677083333333333,
      "mean_terminal_score": 44.083333333333336,
      "seed_count": 24
    },
    "M7_S_OLD_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6666666666666666,
        0.84375
      ],
      "first_place_rate": 0.7604166666666666,
      "games": 96,
      "mean_rank": 1.3333333333333333,
      "mean_rank_ci": [
        1.1875,
        1.5104166666666667
      ],
      "mean_terminal_margin": -1.3541666666666667,
      "mean_terminal_score": 46.78125,
      "seed_count": 24
    },
    "M8_S_NEW_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5833333333333334,
        0.78125
      ],
      "first_place_rate": 0.6875,
      "games": 96,
      "mean_rank": 1.4375,
      "mean_rank_ci": [
        1.2916666666666667,
        1.6041666666666667
      ],
      "mean_terminal_margin": -1.6770833333333333,
      "mean_terminal_score": 47.21875,
      "seed_count": 24
    },
    "M9_S_OLD_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6354166666666666,
        0.78125
      ],
      "first_place_rate": 0.7083333333333334,
      "games": 96,
      "mean_rank": 1.3645833333333333,
      "mean_rank_ci": [
        1.2604166666666667,
        1.46875
      ],
      "mean_terminal_margin": -1.84375,
      "mean_terminal_score": 43.65625,
      "seed_count": 24
    },
    "X01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.625,
        0.78125
      ],
      "first_place_rate": 0.6979166666666666,
      "games": 96,
      "mean_rank": 1.4479166666666667,
      "mean_rank_ci": [
        1.3229166666666667,
        1.5625
      ],
      "mean_terminal_margin": -1.6145833333333333,
      "mean_terminal_score": 45.895833333333336,
      "seed_count": 24
    },
    "X02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8125,
        0.9479166666666666
      ],
      "first_place_rate": 0.8854166666666666,
      "games": 96,
      "mean_rank": 1.1666666666666667,
      "mean_rank_ci": [
        1.0625,
        1.3125
      ],
      "mean_terminal_margin": -0.46875,
      "mean_terminal_score": 48.791666666666664,
      "seed_count": 24
    },
    "X03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7291666666666666,
        0.8541666666666666
      ],
      "first_place_rate": 0.7916666666666666,
      "games": 96,
      "mean_rank": 1.2604166666666667,
      "mean_rank_ci": [
        1.1770833333333333,
        1.3541666666666667
      ],
      "mean_terminal_margin": -1.0833333333333333,
      "mean_terminal_score": 41.0625,
      "seed_count": 24
    },
    "X04": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7291666666666666,
        0.9166666666666666
      ],
      "first_place_rate": 0.8333333333333334,
      "games": 96,
      "mean_rank": 1.1979166666666667,
      "mean_rank_ci": [
        1.09375,
        1.3125
      ],
      "mean_terminal_margin": -0.5833333333333334,
      "mean_terminal_score": 50.739583333333336,
      "seed_count": 24
    },
    "X05": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.65625,
        0.84375
      ],
      "first_place_rate": 0.75,
      "games": 96,
      "mean_rank": 1.3645833333333333,
      "mean_rank_ci": [
        1.2291666666666667,
        1.5104166666666667
      ],
      "mean_terminal_margin": -1.9895833333333333,
      "mean_terminal_score": 46.614583333333336,
      "seed_count": 24
    },
    "X06": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7083333333333334,
        0.8958333333333334
      ],
      "first_place_rate": 0.8020833333333334,
      "games": 96,
      "mean_rank": 1.25,
      "mean_rank_ci": [
        1.1351562500000003,
        1.375
      ],
      "mean_terminal_margin": -1.03125,
      "mean_terminal_score": 48.770833333333336,
      "seed_count": 24
    },
    "X07": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8229166666666666,
        0.9479166666666666
      ],
      "first_place_rate": 0.8854166666666666,
      "games": 96,
      "mean_rank": 1.1458333333333333,
      "mean_rank_ci": [
        1.0625,
        1.2395833333333333
      ],
      "mean_terminal_margin": -0.4270833333333333,
      "mean_terminal_score": 46.333333333333336,
      "seed_count": 24
    },
    "X08": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.59375,
        0.8020833333333334
      ],
      "first_place_rate": 0.6979166666666666,
      "games": 96,
      "mean_rank": 1.3541666666666667,
      "mean_rank_ci": [
        1.2291666666666667,
        1.4791666666666667
      ],
      "mean_terminal_margin": -1.9791666666666667,
      "mean_terminal_score": 43.5625,
      "seed_count": 24
    },
    "X09": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7395833333333334,
        0.8958333333333334
      ],
      "first_place_rate": 0.8229166666666666,
      "games": 96,
      "mean_rank": 1.21875,
      "mean_rank_ci": [
        1.125,
        1.3125
      ],
      "mean_terminal_margin": -0.5729166666666666,
      "mean_terminal_score": 42.0,
      "seed_count": 24
    }
  },
  "s2U": {
    "D01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8229166666666666,
        0.9583333333333334
      ],
      "first_place_rate": 0.8958333333333334,
      "games": 96,
      "mean_rank": 1.1041666666666667,
      "mean_rank_ci": [
        1.0416666666666667,
        1.1770833333333333
      ],
      "mean_terminal_margin": -0.28125,
      "mean_terminal_score": 22.3125,
      "seed_count": 24
    },
    "D02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.9375,
        1.0
      ],
      "first_place_rate": 0.96875,
      "games": 96,
      "mean_rank": 1.03125,
      "mean_rank_ci": [
        1.0,
        1.0625
      ],
      "mean_terminal_margin": -0.09375,
      "mean_terminal_score": 27.65625,
      "seed_count": 24
    },
    "D03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.96875,
        1.0
      ],
      "first_place_rate": 0.9895833333333334,
      "games": 96,
      "mean_rank": 1.0104166666666667,
      "mean_rank_ci": [
        1.0,
        1.03125
      ],
      "mean_terminal_margin": -0.052083333333333336,
      "mean_terminal_score": 26.59375,
      "seed_count": 24
    },
    "H01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.3125,
        0.4791666666666667
      ],
      "first_place_rate": 0.3958333333333333,
      "games": 96,
      "mean_rank": 1.9479166666666667,
      "mean_rank_ci": [
        1.7916666666666667,
        2.1041666666666665
      ],
      "mean_terminal_margin": -4.166666666666667,
      "mean_terminal_score": 15.041666666666666,
      "seed_count": 24
    },
    "H02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6979166666666666,
        0.84375
      ],
      "first_place_rate": 0.7708333333333334,
      "games": 96,
      "mean_rank": 1.375,
      "mean_rank_ci": [
        1.2395833333333333,
        1.5104166666666667
      ],
      "mean_terminal_margin": -0.7395833333333334,
      "mean_terminal_score": 20.114583333333332,
      "seed_count": 24
    },
    "H03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7395833333333334,
        0.8645833333333334
      ],
      "first_place_rate": 0.8020833333333334,
      "games": 96,
      "mean_rank": 1.3229166666666667,
      "mean_rank_ci": [
        1.2083333333333333,
        1.4375
      ],
      "mean_terminal_margin": -0.7395833333333334,
      "mean_terminal_score": 19.791666666666668,
      "seed_count": 24
    },
    "M10_S_NEW_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.46875,
        0.6666666666666666
      ],
      "first_place_rate": 0.5625,
      "games": 96,
      "mean_rank": 1.5729166666666667,
      "mean_rank_ci": [
        1.4166666666666667,
        1.75
      ],
      "mean_terminal_margin": -2.7604166666666665,
      "mean_terminal_score": 41.447916666666664,
      "seed_count": 24
    },
    "M11_S_OLD_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5208333333333334,
        0.6875
      ],
      "first_place_rate": 0.6041666666666666,
      "games": 96,
      "mean_rank": 1.5416666666666667,
      "mean_rank_ci": [
        1.40625,
        1.6770833333333333
      ],
      "mean_terminal_margin": -2.2916666666666665,
      "mean_terminal_score": 44.520833333333336,
      "seed_count": 24
    },
    "M12_S_NEW_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4895833333333333,
        0.6875
      ],
      "first_place_rate": 0.5833333333333334,
      "games": 96,
      "mean_rank": 1.5625,
      "mean_rank_ci": [
        1.4166666666666667,
        1.7083333333333333
      ],
      "mean_terminal_margin": -2.46875,
      "mean_terminal_score": 44.270833333333336,
      "seed_count": 24
    },
    "M13_EXPERT_TRIPLE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6666666666666666,
        0.8229166666666666
      ],
      "first_place_rate": 0.7395833333333334,
      "games": 96,
      "mean_rank": 1.2708333333333333,
      "mean_rank_ci": [
        1.1875,
        1.3541666666666667
      ],
      "mean_terminal_margin": -1.3645833333333333,
      "mean_terminal_score": 47.34375,
      "seed_count": 24
    },
    "M1_RRR": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 41.552083333333336,
      "seed_count": 24
    },
    "M2_SSS": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.28125,
        0.5104166666666666
      ],
      "first_place_rate": 0.3958333333333333,
      "games": 96,
      "mean_rank": 2.0,
      "mean_rank_ci": [
        1.7604166666666667,
        2.2291666666666665
      ],
      "mean_terminal_margin": -4.697916666666667,
      "mean_terminal_score": 39.197916666666664,
      "seed_count": 24
    },
    "M3_D0_3": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8333333333333334,
        0.9583333333333334
      ],
      "first_place_rate": 0.8958333333333334,
      "games": 96,
      "mean_rank": 1.1145833333333333,
      "mean_rank_ci": [
        1.0416666666666667,
        1.1979166666666667
      ],
      "mean_terminal_margin": -0.13541666666666666,
      "mean_terminal_score": 14.916666666666666,
      "seed_count": 24
    },
    "M4_ABC": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 22.489583333333332,
      "seed_count": 24
    },
    "M5_S_OLD_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.2708333333333333,
        0.5208333333333334
      ],
      "first_place_rate": 0.3958333333333333,
      "games": 96,
      "mean_rank": 1.7291666666666667,
      "mean_rank_ci": [
        1.5625,
        1.90625
      ],
      "mean_terminal_margin": -5.4375,
      "mean_terminal_score": 43.375,
      "seed_count": 24
    },
    "M6_S_NEW_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.19791666666666666,
        0.40625
      ],
      "first_place_rate": 0.3020833333333333,
      "games": 96,
      "mean_rank": 1.8020833333333333,
      "mean_rank_ci": [
        1.6458333333333333,
        1.9583333333333333
      ],
      "mean_terminal_margin": -6.885416666666667,
      "mean_terminal_score": 42.145833333333336,
      "seed_count": 24
    },
    "M7_S_OLD_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5520833333333334,
        0.7604166666666666
      ],
      "first_place_rate": 0.65625,
      "games": 96,
      "mean_rank": 1.5208333333333333,
      "mean_rank_ci": [
        1.34375,
        1.71875
      ],
      "mean_terminal_margin": -2.3229166666666665,
      "mean_terminal_score": 46.916666666666664,
      "seed_count": 24
    },
    "M8_S_NEW_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.46875,
        0.6770833333333334
      ],
      "first_place_rate": 0.5729166666666666,
      "games": 96,
      "mean_rank": 1.6458333333333333,
      "mean_rank_ci": [
        1.46875,
        1.84375
      ],
      "mean_terminal_margin": -2.9479166666666665,
      "mean_terminal_score": 45.322916666666664,
      "seed_count": 24
    },
    "M9_S_OLD_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5,
        0.7395833333333334
      ],
      "first_place_rate": 0.625,
      "games": 96,
      "mean_rank": 1.5,
      "mean_rank_ci": [
        1.3229166666666667,
        1.7083333333333333
      ],
      "mean_terminal_margin": -2.46875,
      "mean_terminal_score": 42.666666666666664,
      "seed_count": 24
    },
    "X01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5520833333333334,
        0.7395833333333334
      ],
      "first_place_rate": 0.6458333333333334,
      "games": 96,
      "mean_rank": 1.5416666666666667,
      "mean_rank_ci": [
        1.3958333333333333,
        1.6875
      ],
      "mean_terminal_margin": -1.8125,
      "mean_terminal_score": 44.34375,
      "seed_count": 24
    },
    "X02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7916666666666666,
        0.9375
      ],
      "first_place_rate": 0.8645833333333334,
      "games": 96,
      "mean_rank": 1.15625,
      "mean_rank_ci": [
        1.0729166666666667,
        1.2395833333333333
      ],
      "mean_terminal_margin": -0.6770833333333334,
      "mean_terminal_score": 48.895833333333336,
      "seed_count": 24
    },
    "X03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.65625,
        0.8229166666666666
      ],
      "first_place_rate": 0.7395833333333334,
      "games": 96,
      "mean_rank": 1.3020833333333333,
      "mean_rank_ci": [
        1.1979166666666667,
        1.4270833333333333
      ],
      "mean_terminal_margin": -1.4479166666666667,
      "mean_terminal_score": 42.15625,
      "seed_count": 24
    },
    "X04": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8125,
        0.9375
      ],
      "first_place_rate": 0.875,
      "games": 96,
      "mean_rank": 1.1354166666666667,
      "mean_rank_ci": [
        1.0729166666666667,
        1.2083333333333333
      ],
      "mean_terminal_margin": -0.6770833333333334,
      "mean_terminal_score": 51.708333333333336,
      "seed_count": 24
    },
    "X05": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7083333333333334,
        0.8854166666666666
      ],
      "first_place_rate": 0.8020833333333334,
      "games": 96,
      "mean_rank": 1.2708333333333333,
      "mean_rank_ci": [
        1.15625,
        1.3854166666666667
      ],
      "mean_terminal_margin": -1.2291666666666667,
      "mean_terminal_score": 46.885416666666664,
      "seed_count": 24
    },
    "X06": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7083333333333334,
        0.8541666666666666
      ],
      "first_place_rate": 0.78125,
      "games": 96,
      "mean_rank": 1.28125,
      "mean_rank_ci": [
        1.1770833333333333,
        1.3854166666666667
      ],
      "mean_terminal_margin": -1.3541666666666667,
      "mean_terminal_score": 49.0,
      "seed_count": 24
    },
    "X07": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8020833333333334,
        0.9375
      ],
      "first_place_rate": 0.875,
      "games": 96,
      "mean_rank": 1.1458333333333333,
      "mean_rank_ci": [
        1.0729166666666667,
        1.2291666666666667
      ],
      "mean_terminal_margin": -0.4270833333333333,
      "mean_terminal_score": 45.46875,
      "seed_count": 24
    },
    "X08": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5729166666666666,
        0.7502604166666629
      ],
      "first_place_rate": 0.6666666666666666,
      "games": 96,
      "mean_rank": 1.3854166666666667,
      "mean_rank_ci": [
        1.2604166666666667,
        1.53125
      ],
      "mean_terminal_margin": -1.8125,
      "mean_terminal_score": 43.59375,
      "seed_count": 24
    },
    "X09": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6979166666666666,
        0.8645833333333334
      ],
      "first_place_rate": 0.78125,
      "games": 96,
      "mean_rank": 1.25,
      "mean_rank_ci": [
        1.1458333333333333,
        1.3541666666666667
      ],
      "mean_terminal_margin": -1.46875,
      "mean_terminal_score": 43.458333333333336,
      "seed_count": 24
    }
  },
  "s2W": {
    "D01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6041666666666666,
        0.8020833333333334
      ],
      "first_place_rate": 0.7083333333333334,
      "games": 96,
      "mean_rank": 1.3020833333333333,
      "mean_rank_ci": [
        1.2083333333333333,
        1.40625
      ],
      "mean_terminal_margin": -1.1145833333333333,
      "mean_terminal_score": 16.541666666666668,
      "seed_count": 24
    },
    "D02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8333333333333334,
        0.9479166666666666
      ],
      "first_place_rate": 0.8958333333333334,
      "games": 96,
      "mean_rank": 1.1354166666666667,
      "mean_rank_ci": [
        1.0625,
        1.21875
      ],
      "mean_terminal_margin": -0.3645833333333333,
      "mean_terminal_score": 26.302083333333332,
      "seed_count": 24
    },
    "D03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8541666666666666,
        0.9479166666666666
      ],
      "first_place_rate": 0.90625,
      "games": 96,
      "mean_rank": 1.15625,
      "mean_rank_ci": [
        1.0729166666666667,
        1.25
      ],
      "mean_terminal_margin": -0.65625,
      "mean_terminal_score": 25.677083333333332,
      "seed_count": 24
    },
    "H01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.21875,
        0.3854166666666667
      ],
      "first_place_rate": 0.3020833333333333,
      "games": 96,
      "mean_rank": 2.0729166666666665,
      "mean_rank_ci": [
        1.8854166666666667,
        2.2708333333333335
      ],
      "mean_terminal_margin": -5.416666666666667,
      "mean_terminal_score": 14.072916666666666,
      "seed_count": 24
    },
    "H02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5625,
        0.7604166666666666
      ],
      "first_place_rate": 0.6666666666666666,
      "games": 96,
      "mean_rank": 1.5729166666666667,
      "mean_rank_ci": [
        1.3958333333333333,
        1.7604166666666667
      ],
      "mean_terminal_margin": -1.25,
      "mean_terminal_score": 19.270833333333332,
      "seed_count": 24
    },
    "H03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5833333333333334,
        0.7916666666666666
      ],
      "first_place_rate": 0.6875,
      "games": 96,
      "mean_rank": 1.5625,
      "mean_rank_ci": [
        1.375,
        1.75
      ],
      "mean_terminal_margin": -1.4375,
      "mean_terminal_score": 18.822916666666668,
      "seed_count": 24
    },
    "M10_S_NEW_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5,
        0.71875
      ],
      "first_place_rate": 0.6145833333333334,
      "games": 96,
      "mean_rank": 1.59375,
      "mean_rank_ci": [
        1.4166666666666667,
        1.7916666666666667
      ],
      "mean_terminal_margin": -2.875,
      "mean_terminal_score": 42.239583333333336,
      "seed_count": 24
    },
    "M11_S_OLD_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.46875,
        0.6666666666666666
      ],
      "first_place_rate": 0.5625,
      "games": 96,
      "mean_rank": 1.6041666666666667,
      "mean_rank_ci": [
        1.4479166666666667,
        1.7604166666666667
      ],
      "mean_terminal_margin": -2.65625,
      "mean_terminal_score": 42.9375,
      "seed_count": 24
    },
    "M12_S_NEW_SLD_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.4166666666666667,
        0.625
      ],
      "first_place_rate": 0.5208333333333334,
      "games": 96,
      "mean_rank": 1.6875,
      "mean_rank_ci": [
        1.5208333333333333,
        1.8645833333333333
      ],
      "mean_terminal_margin": -3.09375,
      "mean_terminal_score": 43.21875,
      "seed_count": 24
    },
    "M13_EXPERT_TRIPLE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6145833333333334,
        0.8020833333333334
      ],
      "first_place_rate": 0.7083333333333334,
      "games": 96,
      "mean_rank": 1.3333333333333333,
      "mean_rank_ci": [
        1.2395833333333333,
        1.4270833333333333
      ],
      "mean_terminal_margin": -1.34375,
      "mean_terminal_score": 47.520833333333336,
      "seed_count": 24
    },
    "M1_RRR": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 40.895833333333336,
      "seed_count": 24
    },
    "M2_SSS": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.2604166666666667,
        0.4270833333333333
      ],
      "first_place_rate": 0.34375,
      "games": 96,
      "mean_rank": 2.2395833333333335,
      "mean_rank_ci": [
        1.9895833333333333,
        2.4895833333333335
      ],
      "mean_terminal_margin": -5.833333333333333,
      "mean_terminal_score": 37.875,
      "seed_count": 24
    },
    "M3_D0_3": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.9375,
        1.0
      ],
      "first_place_rate": 0.96875,
      "games": 96,
      "mean_rank": 1.03125,
      "mean_rank_ci": [
        1.0,
        1.0625
      ],
      "mean_terminal_margin": -0.03125,
      "mean_terminal_score": 12.84375,
      "seed_count": 24
    },
    "M4_ABC": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        1.0,
        1.0
      ],
      "first_place_rate": 1.0,
      "games": 96,
      "mean_rank": 1.0,
      "mean_rank_ci": [
        1.0,
        1.0
      ],
      "mean_terminal_margin": 0.0,
      "mean_terminal_score": 22.28125,
      "seed_count": 24
    },
    "M5_S_OLD_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.13541666666666666,
        0.34375
      ],
      "first_place_rate": 0.23958333333333334,
      "games": 96,
      "mean_rank": 1.90625,
      "mean_rank_ci": [
        1.7604166666666667,
        2.0520833333333335
      ],
      "mean_terminal_margin": -6.697916666666667,
      "mean_terminal_score": 36.9375,
      "seed_count": 24
    },
    "M6_S_NEW_D0_A": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.09375,
        0.25
      ],
      "first_place_rate": 0.16666666666666666,
      "games": 96,
      "mean_rank": 2.0416666666666665,
      "mean_rank_ci": [
        1.90625,
        2.1770833333333335
      ],
      "mean_terminal_margin": -7.760416666666667,
      "mean_terminal_score": 37.989583333333336,
      "seed_count": 24
    },
    "M7_S_OLD_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5416666666666666,
        0.7604166666666666
      ],
      "first_place_rate": 0.65625,
      "games": 96,
      "mean_rank": 1.4583333333333333,
      "mean_rank_ci": [
        1.2916666666666667,
        1.65625
      ],
      "mean_terminal_margin": -2.0729166666666665,
      "mean_terminal_score": 46.260416666666664,
      "seed_count": 24
    },
    "M8_S_NEW_SLD_QB": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.53125,
        0.7291666666666666
      ],
      "first_place_rate": 0.6354166666666666,
      "games": 96,
      "mean_rank": 1.5,
      "mean_rank_ci": [
        1.34375,
        1.6770833333333333
      ],
      "mean_terminal_margin": -2.25,
      "mean_terminal_score": 46.541666666666664,
      "seed_count": 24
    },
    "M9_S_OLD_QB_HHE": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.5520833333333334,
        0.7395833333333334
      ],
      "first_place_rate": 0.6458333333333334,
      "games": 96,
      "mean_rank": 1.5,
      "mean_rank_ci": [
        1.3333333333333333,
        1.6875
      ],
      "mean_terminal_margin": -2.78125,
      "mean_terminal_score": 41.46875,
      "seed_count": 24
    },
    "X01": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6354166666666666,
        0.78125
      ],
      "first_place_rate": 0.7083333333333334,
      "games": 96,
      "mean_rank": 1.4583333333333333,
      "mean_rank_ci": [
        1.3229166666666667,
        1.6145833333333333
      ],
      "mean_terminal_margin": -1.59375,
      "mean_terminal_score": 44.5625,
      "seed_count": 24
    },
    "X02": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8333333333333334,
        0.9479166666666666
      ],
      "first_place_rate": 0.8958333333333334,
      "games": 96,
      "mean_rank": 1.1354166666666667,
      "mean_rank_ci": [
        1.0625,
        1.2083333333333333
      ],
      "mean_terminal_margin": -0.4270833333333333,
      "mean_terminal_score": 48.864583333333336,
      "seed_count": 24
    },
    "X03": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6770833333333334,
        0.8541666666666666
      ],
      "first_place_rate": 0.7708333333333334,
      "games": 96,
      "mean_rank": 1.2708333333333333,
      "mean_rank_ci": [
        1.1770833333333333,
        1.375
      ],
      "mean_terminal_margin": -1.3333333333333333,
      "mean_terminal_score": 43.302083333333336,
      "seed_count": 24
    },
    "X04": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7395833333333334,
        0.8854166666666666
      ],
      "first_place_rate": 0.8125,
      "games": 96,
      "mean_rank": 1.2291666666666667,
      "mean_rank_ci": [
        1.125,
        1.34375
      ],
      "mean_terminal_margin": -0.9479166666666666,
      "mean_terminal_score": 50.78125,
      "seed_count": 24
    },
    "X05": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6354166666666666,
        0.7916666666666666
      ],
      "first_place_rate": 0.71875,
      "games": 96,
      "mean_rank": 1.3541666666666667,
      "mean_rank_ci": [
        1.25,
        1.46875
      ],
      "mean_terminal_margin": -1.7083333333333333,
      "mean_terminal_score": 46.145833333333336,
      "seed_count": 24
    },
    "X06": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.7291666666666666,
        0.8958333333333334
      ],
      "first_place_rate": 0.8125,
      "games": 96,
      "mean_rank": 1.2604166666666667,
      "mean_rank_ci": [
        1.1458333333333333,
        1.3854166666666667
      ],
      "mean_terminal_margin": -0.9479166666666666,
      "mean_terminal_score": 48.59375,
      "seed_count": 24
    },
    "X07": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.8958333333333334,
        0.9791666666666666
      ],
      "first_place_rate": 0.9375,
      "games": 96,
      "mean_rank": 1.0729166666666667,
      "mean_rank_ci": [
        1.0208333333333333,
        1.1354166666666667
      ],
      "mean_terminal_margin": -0.2708333333333333,
      "mean_terminal_score": 46.25,
      "seed_count": 24
    },
    "X08": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.6041666666666666,
        0.7916666666666666
      ],
      "first_place_rate": 0.6979166666666666,
      "games": 96,
      "mean_rank": 1.3854166666666667,
      "mean_rank_ci": [
        1.2604166666666667,
        1.5208333333333333
      ],
      "mean_terminal_margin": -1.6979166666666667,
      "mean_terminal_score": 43.760416666666664,
      "seed_count": 24
    },
    "X09": {
      "absolute_ci_scope": "FIXED_ENDPOINT_SEED_ONLY_NOT_METHOD_LEVEL",
      "first_place_ci": [
        0.75,
        0.9270833333333334
      ],
      "first_place_rate": 0.84375,
      "games": 96,
      "mean_rank": 1.1666666666666667,
      "mean_rank_ci": [
        1.0729166666666667,
        1.2708333333333333
      ],
      "mean_terminal_margin": -0.6666666666666666,
      "mean_terminal_score": 44.010416666666664,
      "seed_count": 24
    }
  }
}

## F29父来源相同局面机制检查

{
  "identity": {
    "endpoints_sha256": "53F1EE688282CCC5432763F585BB21DD5161498FB3EA878C7025E3E45B77253A",
    "input_hashes": {
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\D03\\seed_0000\\commit.json": "3CAA915A5A1CDC5632E43DC59A89BF0F747862D83539C1F01A0E58426F6A6CA6",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\D03\\seed_0000\\rows.npz": "3BE98AC581AA729C714B3C11B843DAA1965940DE13428C5D3D0F892941AA0F52",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\D03\\seed_0000\\shard.json": "4F7C8EC8FAC4202BA053CB075CCB29622156B7A616634B071C0B9666B7C52C70",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\D03\\seed_0001\\commit.json": "C0183D1137A7E9347A97A68EB09BD245DA110AE22875DB089B4BC90D25079B7D",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\D03\\seed_0001\\rows.npz": "1C98B31434968E7A209DB822D51E6E4060CECDF4F3B8877777AC5DF48E70FFF1",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\D03\\seed_0001\\shard.json": "141AD2D7E2FC11C10C4C32F0BB6E8619860446DE716F638E85915C57CB9977E7",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M1_RRR\\seed_0000\\commit.json": "9A752267BBFF570DCA4678A58536FC29DC7C8710E643C4FFFB2638F548646786",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M1_RRR\\seed_0000\\rows.npz": "1342EF386C4F4C7A3137589119DE3D02AF9E6D525D8FD39FC3FFBB2C2B3524F6",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M1_RRR\\seed_0000\\shard.json": "FFF6F1A350B3147BA17C4885B5B0F0189EC8D84F580FB0B6114F1E1E110644BA",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M1_RRR\\seed_0001\\commit.json": "C561B01DA58F062DFCBC8781F2755413B7868CCB95DE8F35F8233AB36F8F08AF",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M1_RRR\\seed_0001\\rows.npz": "9C1AFCD849705B0797837DF27DF2898B9AB30B2E0FC9BB89EF03EEA060C709EC",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M1_RRR\\seed_0001\\shard.json": "69D4EF9F61D5BD839275D2979FBA5314BC1B113FD5E2D1F6EE034146CB0D56E2",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M2_SSS\\seed_0000\\commit.json": "08A63D96411F2FE52CF89723F9EF9B3A09409F3F9D97A5B9851FB01E3377BA8C",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M2_SSS\\seed_0000\\rows.npz": "9191D0C801A825C6C60A8C02CC87D6BACC9D9296814AE1528F5016E6C0A1486A",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M2_SSS\\seed_0000\\shard.json": "0E10663FCF5EABCE71B694BDBF5F56AB4A721F07A53AFD2406A0B6FA479006EA",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M2_SSS\\seed_0001\\commit.json": "09932146AD7D3FC7D069E3A0E07A850A73A8056D260BBCCCA730A411BD275BE1",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M2_SSS\\seed_0001\\rows.npz": "51A099D0E26D738D8D38FBBCF3D1B8BD397DBB2199D19D860B1B8EDBD59CEE86",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\M2_SSS\\seed_0001\\shard.json": "896390BCDAD534A70C41585EA9A823DE0BF76B3673C2AC649CF33D8983475235",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\X01\\seed_0000\\commit.json": "93D3BDF24AAD4D05BE9F9BD3112C41FA2B9934D30F1F9A85A2B7076CDCB5417C",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\X01\\seed_0000\\rows.npz": "4FF37A84DFDE2DEE19E343309A09236964F868D642FEE7CFFC4E43D8ECB47978",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\X01\\seed_0000\\shard.json": "CC53FB53E333CEDCAA92CBE7D5EA870A6C8DF0DDED1F24AC4700D71F190CBDD1",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\X01\\seed_0001\\commit.json": "91E7D9C6886C0B3F10302F9FCDE03570299BEA1573E65FDDF84CEB7BD816D7B2",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\X01\\seed_0001\\rows.npz": "26803319C01C392ED0AD880D6D9EFA4FE490E225E6E39C394017FBE136752D0A",
      "D:\\spark\\编程练习\\波多黎各\\runs\\strategy_diagnostics\\stage_f29_frozen_retention_diagnostics\\shards\\PARENT\\X01\\seed_0001\\shard.json": "C15B5D849BA4D29385ECEADF055ECCA28FE59EE3D67BBF5123EAE5C1E8BA6792"
    },
    "protocol": "stage_f30r_role_weighted_parent_anchor_v1",
    "source_hash": "0FB29B8DF78D47E3EB11E818A11002C4C6818AF5AB61FA9C49715BF78CEC0071"
  },
  "interpretation": "DESCRIPTIVE_REUSED_PARENT_STATES_NO_CAUSAL_OR_STRENGTH_CLAIM",
  "new_games": 0,
  "paired_U_minus_W": {
    "D03": {
      "ALL": {
        "changed": [
          0.01635111876075731,
          -0.02065404475043029,
          -0.00774526678141136
        ],
        "kl": [
          0.004564015061834931,
          -0.012121261774589727,
          0.0016534512811673119
        ],
        "tv": [
          0.0032372444440464596,
          -0.013904975916498703,
          -0.0002259025869797912
        ]
      },
      "other": {
        "changed": [
          0.005940594059405942,
          -0.023762376237623763,
          -0.019801980198019802
        ],
        "kl": [
          -0.004699556705116428,
          -0.012368559953003476,
          -0.005863277100152636
        ],
        "tv": [
          -0.005441032783224248,
          -0.01577693195823164,
          -0.007573749481266268
        ]
      },
      "role": {
        "changed": [
          0.0855263157894737,
          0.0,
          0.07236842105263158
        ],
        "kl": [
          0.06611801167118278,
          -0.010478030457498344,
          0.05160013328862223
        ],
        "tv": [
          0.06090211286209524,
          -0.0014663206391943573,
          0.04859860638163427
        ]
      }
    },
    "M1_RRR": {
      "ALL": {
        "changed": [
          0.008668730650154798,
          -0.014860681114551084,
          -0.02538699690402477
        ],
        "kl": [
          -0.0031888130048308705,
          -0.005046264891474847,
          -0.010065254535114143
        ],
        "tv": [
          -0.0035793460035425245,
          -0.006964349095646492,
          -0.012077156042428556
        ]
      },
      "other": {
        "changed": [
          0.0054310930074677535,
          -0.019008825526137137,
          -0.027834351663272236
        ],
        "kl": [
          -0.0051196510657152625,
          -0.006558726669411435,
          -0.011110481949319968
        ],
        "tv": [
          -0.005606246617480375,
          -0.0093316471378701,
          -0.01379238632228397
        ]
      },
      "role": {
        "changed": [
          0.04225352112676056,
          0.028169014084507032,
          0.0
        ],
        "kl": [
          0.0168402325140614,
          0.010642863269796937,
          0.0007771396981617815
        ],
        "tv": [
          0.017446179379066326,
          0.017592200314180115,
          0.005715338339451967
        ]
      }
    },
    "M2_SSS": {
      "ALL": {
        "changed": [
          -0.018138801261829655,
          -0.017350157728706624,
          -0.007886435331230283
        ],
        "kl": [
          -0.006189416913333811,
          -0.002362373531770755,
          -0.004186021850728964
        ],
        "tv": [
          -0.008142663193584556,
          -0.006483450494514733,
          -0.004954742127456675
        ]
      },
      "other": {
        "changed": [
          -0.020636285468615647,
          -0.01805674978503869,
          -0.006878761822871882
        ],
        "kl": [
          -0.008037097168805133,
          -0.002231114485930364,
          -0.005370908571990398
        ],
        "tv": [
          -0.010094286516932793,
          -0.006156341642597679,
          -0.006586123162697272
        ]
      },
      "role": {
        "changed": [
          0.009523809523809532,
          -0.009523809523809532,
          -0.01904761904761905
        ],
        "kl": [
          0.014275841535362859,
          -0.0038162237252219594,
          0.008938009166671517
        ],
        "tv": [
          0.013473888473596346,
          -0.010106570444796015,
          0.01311474495811299
        ]
      }
    },
    "X01": {
      "ALL": {
        "changed": [
          0.0063091482649842295,
          0.0,
          -0.007886435331230283
        ],
        "kl": [
          0.003888218282316844,
          -0.0008267469305103543,
          -0.00145293490527686
        ],
        "tv": [
          0.004268229622784801,
          -0.0015030505571501096,
          -0.003087264231165867
        ]
      },
      "other": {
        "changed": [
          0.0,
          -0.007060900264783758,
          -0.00794351279788173
        ],
        "kl": [
          -0.003861373556778276,
          -0.0036211098679061753,
          -0.0011697251345785284
        ],
        "tv": [
          -0.004272583986409527,
          -0.005588911000642977,
          -0.003371434312753439
        ]
      },
      "role": {
        "changed": [
          0.05925925925925925,
          0.05925925925925926,
          -0.00740740740740739
        ],
        "kl": [
          0.06892738534672255,
          0.022625202758893098,
          -0.0038297991289895222
        ],
        "tv": [
          0.07594779865402315,
          0.032787911535275216,
          -0.0007023405093975615
        ]
      }
    }
  },
  "source_seed_count": 2,
  "source_shards": 8,
  "status": "PASS",
  "summary": {
    "D03": {
      "s0U": {
        "ALL": {
          "changed": {
            "game_mean": 0.05688502408659799,
            "sample_mean": 0.0576592082616179
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.022045057642166965,
            "sample_mean": 0.022448285295079574
          },
          "samples": 1162,
          "source_games": 8,
          "tv": {
            "game_mean": 0.04329168429852841,
            "sample_mean": 0.04424674773469781
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.023368048193442917,
            "sample_mean": 0.024752475247524754
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.008493681323439006,
            "sample_mean": 0.009065678477000263
          },
          "samples": 1010,
          "source_games": 8,
          "tv": {
            "game_mean": 0.023503663162091244,
            "sample_mean": 0.02503644302068307
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.27361111111111114,
            "sample_mean": 0.27631578947368424
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.11075662213495686,
            "sample_mean": 0.11137218586258027
          },
          "samples": 152,
          "source_games": 8,
          "tv": {
            "game_mean": 0.17134096267109272,
            "sample_mean": 0.17189416721598
          }
        }
      },
      "s0W": {
        "ALL": {
          "changed": {
            "game_mean": 0.04049358153567137,
            "sample_mean": 0.04130808950086059
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.017491498402552208,
            "sample_mean": 0.017884270233244643
          },
          "samples": 1162,
          "source_games": 8,
          "tv": {
            "game_mean": 0.03993165988743623,
            "sample_mean": 0.04100950329065135
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.017391190992267328,
            "sample_mean": 0.01881188118811881
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.013157420431229062,
            "sample_mean": 0.01376523518211669
          },
          "samples": 1010,
          "source_games": 8,
          "tv": {
            "game_mean": 0.028817179967248325,
            "sample_mean": 0.030477475803907316
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.18888888888888888,
            "sample_mean": 0.19078947368421054
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.045042842962599625,
            "sample_mean": 0.04525417419139749
          },
          "samples": 152,
          "source_games": 8,
          "tv": {
            "game_mean": 0.11050585059274454,
            "sample_mean": 0.11099205435388476
          }
        }
      },
      "s1U": {
        "ALL": {
          "changed": {
            "game_mean": 0.05450359162414824,
            "sample_mean": 0.055077452667814115
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.02179479755798369,
            "sample_mean": 0.022122633219126962
          },
          "samples": 1162,
          "source_games": 8,
          "tv": {
            "game_mean": 0.03998751776706834,
            "sample_mean": 0.04076899947154117
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.012342305373588974,
            "sample_mean": 0.01287128712871287
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.007487279235086035,
            "sample_mean": 0.007762333763246279
          },
          "samples": 1010,
          "source_games": 8,
          "tv": {
            "game_mean": 0.018721892008577795,
            "sample_mean": 0.019746821272062016
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.33263888888888893,
            "sample_mean": 0.3355263157894737
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.11677860409383559,
            "sample_mean": 0.1175430440772815
          },
          "samples": 152,
          "source_games": 8,
          "tv": {
            "game_mean": 0.1800812111818232,
            "sample_mean": 0.18045584145492236
          }
        }
      },
      "s1W": {
        "ALL": {
          "changed": {
            "game_mean": 0.07494288424282382,
            "sample_mean": 0.0757314974182444
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.03340710229849622,
            "sample_mean": 0.03424389499371669
          },
          "samples": 1162,
          "source_games": 8,
          "tv": {
            "game_mean": 0.05331802610411471,
            "sample_mean": 0.05467397538803987
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.03556795298590973,
            "sample_mean": 0.03663366336633663
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.019264727188423925,
            "sample_mean": 0.020130893716249754
          },
          "samples": 1010,
          "source_games": 8,
          "tv": {
            "game_mean": 0.033758470153340894,
            "sample_mean": 0.03552375323029366
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.33263888888888893,
            "sample_mean": 0.3355263157894737
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.1279205042935953,
            "sample_mean": 0.12802107453477984
          },
          "samples": 152,
          "source_games": 8,
          "tv": {
            "game_mean": 0.181614008908865,
            "sample_mean": 0.1819221620941167
          }
        }
      },
      "s2U": {
        "ALL": {
          "changed": {
            "game_mean": 0.05443620078039094,
            "sample_mean": 0.055077452667814115
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.02337379649219477,
            "sample_mean": 0.023514146568466093
          },
          "samples": 1162,
          "source_games": 8,
          "tv": {
            "game_mean": 0.040392745850058635,
            "sample_mean": 0.040974031079756244
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.011241160618548365,
            "sample_mean": 0.011881188118811881
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.005338618617755128,
            "sample_mean": 0.005574803936025106
          },
          "samples": 1010,
          "source_games": 8,
          "tv": {
            "game_mean": 0.01627897865078011,
            "sample_mean": 0.017164582004272885
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.3388888888888889,
            "sample_mean": 0.34210526315789475
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.14226776519563927,
            "sample_mean": 0.14271635748139633
          },
          "samples": 152,
          "source_games": 8,
          "tv": {
            "game_mean": 0.19899103465043783,
            "sample_mean": 0.19918155454184958
          }
        }
      },
      "s2W": {
        "ALL": {
          "changed": {
            "game_mean": 0.06140695461178991,
            "sample_mean": 0.06282271944922548
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.021055503297877524,
            "sample_mean": 0.02186069528729878
          },
          "samples": 1162,
          "source_games": 8,
          "tv": {
            "game_mean": 0.039822230024134916,
            "sample_mean": 0.041199933666736036
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.028688994271641097,
            "sample_mean": 0.031683168316831684
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.01063958520885024,
            "sample_mean": 0.011438081036177742
          },
          "samples": 1010,
          "source_games": 8,
          "tv": {
            "game_mean": 0.02304756698554345,
            "sample_mean": 0.024738331485539153
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.2659722222222222,
            "sample_mean": 0.26973684210526316
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.09106453473052878,
            "sample_mean": 0.0911162241927741
          },
          "samples": 152,
          "source_games": 8,
          "tv": {
            "game_mean": 0.15040163583097538,
            "sample_mean": 0.1505829481602153
          }
        }
      }
    },
    "M1_RRR": {
      "s0U": {
        "ALL": {
          "changed": {
            "game_mean": 0.05574516603240628,
            "sample_mean": 0.05696594427244582
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.018500575338412376,
            "sample_mean": 0.018332245400758715
          },
          "samples": 1615,
          "source_games": 8,
          "tv": {
            "game_mean": 0.04145899483363266,
            "sample_mean": 0.04124167011377787
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.0461932503470909,
            "sample_mean": 0.048200950441276307
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.015153788228076073,
            "sample_mean": 0.0151991630113117
          },
          "samples": 1473,
          "source_games": 8,
          "tv": {
            "game_mean": 0.03509860997289177,
            "sample_mean": 0.03522698927138525
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.1471346104231166,
            "sample_mean": 0.14788732394366197
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.050898743320132056,
            "sample_mean": 0.05083245920114921
          },
          "samples": 142,
          "source_games": 8,
          "tv": {
            "game_mean": 0.10402146964243758,
            "sample_mean": 0.1036333946267661
          }
        }
      },
      "s0W": {
        "ALL": {
          "changed": {
            "game_mean": 0.047292732342995386,
            "sample_mean": 0.04829721362229102
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.02130814851345811,
            "sample_mean": 0.021521058405589585
          },
          "samples": 1615,
          "source_games": 8,
          "tv": {
            "game_mean": 0.044591113699526286,
            "sample_mean": 0.044821016117320395
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.041210401733971114,
            "sample_mean": 0.04276985743380855
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.02017222023310067,
            "sample_mean": 0.020318814077026962
          },
          "samples": 1473,
          "source_games": 8,
          "tv": {
            "game_mean": 0.040612116404543805,
            "sample_mean": 0.04083323588886562
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.10355822153422772,
            "sample_mean": 0.1056338028169014
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.03403258189126984,
            "sample_mean": 0.03399222668708781
          },
          "samples": 142,
          "source_games": 8,
          "tv": {
            "game_mean": 0.08660771083513688,
            "sample_mean": 0.08618721524769977
          }
        }
      },
      "s1U": {
        "ALL": {
          "changed": {
            "game_mean": 0.032761650896660124,
            "sample_mean": 0.03343653250773994
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.015781199399914923,
            "sample_mean": 0.015683360416898252
          },
          "samples": 1615,
          "source_games": 8,
          "tv": {
            "game_mean": 0.03597679140482761,
            "sample_mean": 0.03592786736807545
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.01946780968269566,
            "sample_mean": 0.020366598778004074
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.010720348845366654,
            "sample_mean": 0.010714823387441149
          },
          "samples": 1473,
          "source_games": 8,
          "tv": {
            "game_mean": 0.026785563014244902,
            "sample_mean": 0.026960543101539187
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.1681050051599587,
            "sample_mean": 0.16901408450704225
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.0672519583066143,
            "sample_mean": 0.06722318467316808
          },
          "samples": 142,
          "source_games": 8,
          "tv": {
            "game_mean": 0.12899182555541897,
            "sample_mean": 0.1289480690906664
          }
        }
      },
      "s1W": {
        "ALL": {
          "changed": {
            "game_mean": 0.04729963353395148,
            "sample_mean": 0.04829721362229102
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.020659201204538267,
            "sample_mean": 0.0207296253083731
          },
          "samples": 1615,
          "source_games": 8,
          "tv": {
            "game_mean": 0.04281506366287075,
            "sample_mean": 0.04289221646372194
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.03846002155832431,
            "sample_mean": 0.03937542430414121
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.017319304081001886,
            "sample_mean": 0.017273550056852584
          },
          "samples": 1473,
          "source_games": 8,
          "tv": {
            "game_mean": 0.036288185643507484,
            "sample_mean": 0.036292190239409286
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.13744517543859647,
            "sample_mean": 0.14084507042253522
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.05593973623648571,
            "sample_mean": 0.056580321403371145
          },
          "samples": 142,
          "source_games": 8,
          "tv": {
            "game_mean": 0.11089183715591189,
            "sample_mean": 0.11135586877648627
          }
        }
      },
      "s2U": {
        "ALL": {
          "changed": {
            "game_mean": 0.029570324390293994,
            "sample_mean": 0.030959752321981424
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.012570212756057277,
            "sample_mean": 0.012662374921491276
          },
          "samples": 1615,
          "source_games": 8,
          "tv": {
            "game_mean": 0.03003949181222467,
            "sample_mean": 0.03013324196919327
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.016539673142398553,
            "sample_mean": 0.018329938900203666
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.008329037390692854,
            "sample_mean": 0.008493616806884003
          },
          "samples": 1473,
          "source_games": 8,
          "tv": {
            "game_mean": 0.021982208356692,
            "sample_mean": 0.02224250095830441
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.16419149896800825,
            "sample_mean": 0.1619718309859155
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.0559357647952171,
            "sample_mean": 0.05590590099766391
          },
          "samples": 142,
          "source_games": 8,
          "tv": {
            "game_mean": 0.11231575697204901,
            "sample_mean": 0.11198578780749813
          }
        }
      },
      "s2W": {
        "ALL": {
          "changed": {
            "game_mean": 0.05472593965015762,
            "sample_mean": 0.056346749226006194
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.02243408441577266,
            "sample_mean": 0.02272762945660542
          },
          "samples": 1615,
          "source_games": 8,
          "tv": {
            "game_mean": 0.04202201992157106,
            "sample_mean": 0.042210398011621825
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.044400496899509465,
            "sample_mean": 0.0461642905634759
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.019212615809663366,
            "sample_mean": 0.01960409875620397
          },
          "samples": 1473,
          "source_games": 8,
          "tv": {
            "game_mean": 0.0356411581270143,
            "sample_mean": 0.03603488728058838
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.1596346104231166,
            "sample_mean": 0.1619718309859155
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.053987558206325545,
            "sample_mean": 0.05512876129950213
          },
          "samples": 142,
          "source_games": 8,
          "tv": {
            "game_mean": 0.10510104832037094,
            "sample_mean": 0.10627044946804616
          }
        }
      }
    },
    "M2_SSS": {
      "s0U": {
        "ALL": {
          "changed": {
            "game_mean": 0.02547084362731311,
            "sample_mean": 0.025236593059936908
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.010954685348970407,
            "sample_mean": 0.010884185952328033
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.027338495237208556,
            "sample_mean": 0.027062722638264956
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.018365046798806524,
            "sample_mean": 0.018056749785038694
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.008069441218835854,
            "sample_mean": 0.008004801760607808
          },
          "samples": 1163,
          "source_games": 8,
          "tv": {
            "game_mean": 0.02158760510079185,
            "sample_mean": 0.0213423605529128
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.10391483516483516,
            "sample_mean": 0.10476190476190476
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.042636256143690335,
            "sample_mean": 0.042776793713953036
          },
          "samples": 105,
          "source_games": 8,
          "tv": {
            "game_mean": 0.09035478355783844,
            "sample_mean": 0.09042254268840355
          }
        }
      },
      "s0W": {
        "ALL": {
          "changed": {
            "game_mean": 0.04486758123627552,
            "sample_mean": 0.04337539432176656
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.017559421769615925,
            "sample_mean": 0.017073602865661845
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.035904116193922225,
            "sample_mean": 0.03520538583184951
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.04022108269601643,
            "sample_mean": 0.03869303525365434
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.016528976455181733,
            "sample_mean": 0.01604189892941294
          },
          "samples": 1163,
          "source_games": 8,
          "tv": {
            "game_mean": 0.032098243925097,
            "sample_mean": 0.03143664706984559
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.0951007326007326,
            "sample_mean": 0.09523809523809523
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.028669847194012638,
            "sample_mean": 0.028500952178590177
          },
          "samples": 105,
          "source_games": 8,
          "tv": {
            "game_mean": 0.07712358079629783,
            "sample_mean": 0.0769486542148072
          }
        }
      },
      "s1U": {
        "ALL": {
          "changed": {
            "game_mean": 0.017862686302922016,
            "sample_mean": 0.018138801261829655
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.009089951544955545,
            "sample_mean": 0.009112767990424063
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.023335576451183258,
            "sample_mean": 0.0232234205327083
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.010347740988097487,
            "sample_mean": 0.01117798796216681
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.0061784988375802935,
            "sample_mean": 0.0062880536526862514
          },
          "samples": 1163,
          "source_games": 8,
          "tv": {
            "game_mean": 0.01703576889751359,
            "sample_mean": 0.017126049528523864
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.09718406593406592,
            "sample_mean": 0.09523809523809523
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.04063936633035452,
            "sample_mean": 0.04039984203603429
          },
          "samples": 105,
          "source_games": 8,
          "tv": {
            "game_mean": 0.09117551278147965,
            "sample_mean": 0.0907590631790559
          }
        }
      },
      "s1W": {
        "ALL": {
          "changed": {
            "game_mean": 0.03635202670111699,
            "sample_mean": 0.03548895899053628
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.011447131333985467,
            "sample_mean": 0.011475141522194818
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.02989353711947343,
            "sample_mean": 0.029706871027223032
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.030382330654699002,
            "sample_mean": 0.029234737747205503
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.008455043046451713,
            "sample_mean": 0.008519168138616615
          },
          "samples": 1163,
          "source_games": 8,
          "tv": {
            "game_mean": 0.023372046689063564,
            "sample_mean": 0.023282391171121544
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.10322802197802197,
            "sample_mean": 0.10476190476190476
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.04428157786685302,
            "sample_mean": 0.04421606576125625
          },
          "samples": 105,
          "source_games": 8,
          "tv": {
            "game_mean": 0.10112858164060654,
            "sample_mean": 0.10086563362385191
          }
        }
      },
      "s2U": {
        "ALL": {
          "changed": {
            "game_mean": 0.02167844130981935,
            "sample_mean": 0.021293375394321766
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.006869657020318799,
            "sample_mean": 0.006829607842839174
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.02035089351739451,
            "sample_mean": 0.020126048351572112
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.01677482432143082,
            "sample_mean": 0.017196904557179708
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.004133527218994662,
            "sample_mean": 0.004214894818857553
          },
          "samples": 1163,
          "source_games": 8,
          "tv": {
            "game_mean": 0.014072550817209123,
            "sample_mean": 0.014066308006390613
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.06891025641025642,
            "sample_mean": 0.06666666666666667
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.03609973215634821,
            "sample_mean": 0.035790667337035606
          },
          "samples": 105,
          "source_games": 8,
          "tv": {
            "game_mean": 0.08777141690414336,
            "sample_mean": 0.08724488665105863
          }
        }
      },
      "s2W": {
        "ALL": {
          "changed": {
            "game_mean": 0.027833516274271962,
            "sample_mean": 0.02917981072555205
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.010826918935605593,
            "sample_mean": 0.011015629693568138
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.024941944717800098,
            "sample_mean": 0.025080790479028787
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.02234521013467807,
            "sample_mean": 0.02407566638005159
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.009236811759330742,
            "sample_mean": 0.009585803390847952
          },
          "samples": 1163,
          "source_games": 8,
          "tv": {
            "game_mean": 0.020284220998371377,
            "sample_mean": 0.020652431169087885
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.08537087912087912,
            "sample_mean": 0.08571428571428572
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.027309575217237418,
            "sample_mean": 0.02685265817036409
          },
          "samples": 105,
          "source_games": 8,
          "tv": {
            "game_mean": 0.07476759034768855,
            "sample_mean": 0.07413014169294564
          }
        }
      }
    },
    "X01": {
      "s0U": {
        "ALL": {
          "changed": {
            "game_mean": 0.02660681103075773,
            "sample_mean": 0.026025236593059938
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.012830654649985753,
            "sample_mean": 0.012614850202939957
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.025019844888472875,
            "sample_mean": 0.024469980969081286
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.012142382641327889,
            "sample_mean": 0.01147396293027361
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.004714158704908159,
            "sample_mean": 0.004524351321049369
          },
          "samples": 1133,
          "source_games": 8,
          "tv": {
            "game_mean": 0.013262858532437772,
            "sample_mean": 0.01265273589226162
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.14742647058823527,
            "sample_mean": 0.14814814814814814
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.08045098169854563,
            "sample_mean": 0.08051511118947356
          },
          "samples": 135,
          "source_games": 8,
          "tv": {
            "game_mean": 0.12343788944827537,
            "sample_mean": 0.12364730446564931
          }
        }
      },
      "s0W": {
        "ALL": {
          "changed": {
            "game_mean": 0.020755763510827075,
            "sample_mean": 0.01971608832807571
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.008929112380148468,
            "sample_mean": 0.008726631920623113
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.020851464208033074,
            "sample_mean": 0.020201751346296485
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.012313200875839769,
            "sample_mean": 0.01147396293027361
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.00864306755771849,
            "sample_mean": 0.008385724877827645
          },
          "samples": 1133,
          "source_games": 8,
          "tv": {
            "game_mean": 0.017690940153721163,
            "sample_mean": 0.016925319878671147
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.08988970588235293,
            "sample_mean": 0.08888888888888889
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.011584733904869995,
            "sample_mean": 0.011587725842751011
          },
          "samples": 135,
          "source_games": 8,
          "tv": {
            "game_mean": 0.04777152749326109,
            "sample_mean": 0.04769950581162616
          }
        }
      },
      "s1U": {
        "ALL": {
          "changed": {
            "game_mean": 0.02876702933560584,
            "sample_mean": 0.028391167192429023
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.010572181059890325,
            "sample_mean": 0.01040926175777908
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.023809105944684016,
            "sample_mean": 0.023294817606441694
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.011987835596599009,
            "sample_mean": 0.01147396293027361
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.003744221825091724,
            "sample_mean": 0.0036041411509778348
          },
          "samples": 1133,
          "source_games": 8,
          "tv": {
            "game_mean": 0.011504474817001958,
            "sample_mean": 0.010988506741797771
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.1672283496732026,
            "sample_mean": 0.17037037037037037
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.0671522937104527,
            "sample_mean": 0.06752186655411842
          },
          "samples": 135,
          "source_games": 8,
          "tv": {
            "game_mean": 0.12612550317954074,
            "sample_mean": 0.12657667101119405
          }
        }
      },
      "s1W": {
        "ALL": {
          "changed": {
            "game_mean": 0.028983107027418405,
            "sample_mean": 0.028391167192429023
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.01147105226952368,
            "sample_mean": 0.011236008688289435
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.025490256592363182,
            "sample_mean": 0.024797868163591804
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.019366473606487734,
            "sample_mean": 0.018534863195057368
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.0075670282667700305,
            "sample_mean": 0.00722525101888401
          },
          "samples": 1133,
          "source_games": 8,
          "tv": {
            "game_mean": 0.017466199516791178,
            "sample_mean": 0.01657741774244075
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.10789419934640523,
            "sample_mean": 0.1111111111111111
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.044598756886630536,
            "sample_mean": 0.04489666379522532
          },
          "samples": 135,
          "source_games": 8,
          "tv": {
            "game_mean": 0.09340500509137367,
            "sample_mean": 0.09378875947591883
          }
        }
      },
      "s2U": {
        "ALL": {
          "changed": {
            "game_mean": 0.01846163466550728,
            "sample_mean": 0.018138801261829655
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.00916750140085143,
            "sample_mean": 0.00902024757212212
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.019939167999708855,
            "sample_mean": 0.01946933506539908
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.0066927810481160945,
            "sample_mean": 0.00617828773168579
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.0031347846297996905,
            "sample_mean": 0.0029672798424631767
          },
          "samples": 1133,
          "source_games": 8,
          "tv": {
            "game_mean": 0.009529887489610447,
            "sample_mean": 0.009014195175216204
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.11657475490196079,
            "sample_mean": 0.11851851851851852
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.05959883733653055,
            "sample_mean": 0.059820339703259784
          },
          "samples": 135,
          "source_games": 8,
          "tv": {
            "game_mean": 0.10682849347073238,
            "sample_mean": 0.10721506466226721
          }
        }
      },
      "s2W": {
        "ALL": {
          "changed": {
            "game_mean": 0.026491860877966122,
            "sample_mean": 0.026025236593059938
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.01062904979754661,
            "sample_mean": 0.01047318247739898
          },
          "samples": 1268,
          "source_games": 8,
          "tv": {
            "game_mean": 0.023106470340709173,
            "sample_mean": 0.022556599296564946
          }
        },
        "other": {
          "changed": {
            "game_mean": 0.014517778523668761,
            "sample_mean": 0.01412180052956752
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.00434790504810934,
            "sample_mean": 0.004137004977041705
          },
          "samples": 1133,
          "source_games": 8,
          "tv": {
            "game_mean": 0.013053506507560495,
            "sample_mean": 0.012385629487969643
          }
        },
        "role": {
          "changed": {
            "game_mean": 0.12670547385620914,
            "sample_mean": 0.1259259259259259
          },
          "games_with_samples": 8,
          "kl": {
            "game_mean": 0.06335843266376698,
            "sample_mean": 0.0636501388322493
          },
          "samples": 135,
          "source_games": 8,
          "tv": {
            "game_mean": 0.10766625854329759,
            "sample_mean": 0.10791740517166477
          }
        }
      }
    }
  },
  "training_consumed": false
}

## 第四窗口接续与安全

窗口0001工程失败与旧F30的76pilot保留，不迁移；F30R从父重新96pilot。
维护监督绑定窗口0004及其不可变哈希/截止，已有提交不要求固定十个暂存文件或空提交。
长路径回归、真实Git提交路径、窗口绑定与重复启动保护纳入完整G1。
完整G1期间不修改源码；全量工程套件内独立训练仪器不计入生产样本。

### 四窗口时间与一次修复机会
[
  {
    "window_id": "0001",
    "started_at": 1791479397.661055,
    "ended_at": 1791489073.748437,
    "wall_seconds": 9676.087381839752
  },
  {
    "window_id": "0002",
    "started_at": 1791555528.6067054,
    "ended_at": 1791563826.054859,
    "wall_seconds": 8297.448153495789
  },
  {
    "window_id": "0003",
    "started_at": 1791566682.731423,
    "ended_at": 1791599620.7055416,
    "wall_seconds": 32937.974118709564
  },
  {
    "window_id": "0004",
    "started_at": 1791600114.5673554,
    "ended_at": 1791612110.4401371,
    "wall_seconds": 11995.87278175354
  }
]
null
null
null
null

### 用户修改截止政策：完成当前任务后停止
用户已取消10月10日18:00交付截止；0003已正常交接保留1433分片，本窗口补缺口直到当前任务完成。
本窗口沿用同一冻结实验，内部有限watchdog周期不等同于用户交付截止；本次已完成，不自动下一轮。
本窗口报告按实际COMPLETE或终止状态呈现，只有完整评测和G5通过后才形成有效统计。
{
  "authorization_prompt": "prompts/76_STAGE_F30R_COMPLETE_CURRENT_TASK_AUTHORIZATION_PROMPT.md",
  "authorized_resume_same_experiment": true,
  "formal_updates": 1536,
  "frozen_artifacts": {
    "PREPARATION_READY.json": {
      "mtime_ns": 1791573761832740800,
      "sha256": "597D8A185704A79D85F97E68E3E4382E79E4EBD145FC644FA8F486EDE6C61726"
    },
    "READY_FOR_FORMAL.json": {
      "mtime_ns": 1791576993745094100,
      "sha256": "EBC881DE8ED613C745AE39DD5032245447214D1F87CF8E4ACFDF920C703E9507"
    },
    "budget.json": {
      "mtime_ns": 1791576993648807200,
      "sha256": "FBA2ADCE2A7FD2F1AB6C756D808F97559CD35D0FCB8B935AA6B57813ABDF1392"
    },
    "calibration_task_manifest.json": {
      "mtime_ns": 1791575394761279800,
      "sha256": "C1403F1825459AC098B878A6AD79FDFA7CB0F9AF66B83D4AE620DAD6801DBC21"
    },
    "endpoint_models.json": {
      "mtime_ns": 1791595212863296700,
      "sha256": "53F1EE688282CCC5432763F585BB21DD5161498FB3EA878C7025E3E45B77253A"
    },
    "evaluation_task_manifest.json": {
      "mtime_ns": 1791595220752037700,
      "sha256": "74A4BEAA350818F8822ABECDE47CA4C588DF6B896377D49CD5C80D23CB3B4469"
    },
    "frozen_plan.json": {
      "mtime_ns": 1791576993737743200,
      "sha256": "CA769556C1B7A897130BEF3CA41F6943132FC55180C23F0BDD94D5B412CF2537"
    },
    "input_manifest.json": {
      "mtime_ns": 1791573761133371300,
      "sha256": "B0DD425455025BFA0EA61EBF60F5EAB6ADBB58DDC663445B71F7B352D3AD8888"
    },
    "local_backup.json": {
      "mtime_ns": 1791574237391067700,
      "sha256": "1AC4AA239752358E6AEB949925561854F132E9C58E25F572F103B345176CEADF"
    },
    "manifest.json": {
      "mtime_ns": 1791479491826392600,
      "sha256": "16323F4D28A132F1577995ED90210BD4C71561F1B4926A54B480025D35F020A6"
    },
    "pilot_summary.json": {
      "mtime_ns": 1791576993640623700,
      "sha256": "0230D111E4223CE6D1BDE3324C6BEF4D27ADA930B70E4F49032B7D10385A0D21"
    },
    "runtime_context.json": {
      "mtime_ns": 1791573761330026800,
      "sha256": "615685F49C56DE9FD69A616F3E50CE97BD6926B378E6991BE53AEED33BAC0EDA"
    },
    "seed_manifest.json": {
      "mtime_ns": 1791573761825977500,
      "sha256": "F5C5A2CFF887CE357C055258FC2E0333D20B969C1B6376AC5A721A78179C73E0"
    },
    "source_manifest.json": {
      "mtime_ns": 1791573761223097000,
      "sha256": "0FB29B8DF78D47E3EB11E818A11002C4C6818AF5AB61FA9C49715BF78CEC0071"
    },
    "training_summary.json": {
      "mtime_ns": 1791595212871404400,
      "sha256": "82D2DED28D8EB162356EB3796C71DEEB10D8AD10C167B6DF494242825B3CF501"
    },
    "validation_g1.json": {
      "mtime_ns": 1791573759960389300,
      "sha256": "5C8C466B9A3D73CFB9592EA70E7C5133ABED0695D446C79AC2EA6AA26EF0F946"
    }
  },
  "initial_eval_shards": 1433,
  "internal_guard_seconds": 86400,
  "operational_guard_stop_at": 1791686514.4271512,
  "pilot_updates": 96,
  "previous_closure_sha256": "EC407CE07697421A0C15390C842B8A7A2FD0A9E75AC36285F388F8DB8EC4E7CA",
  "previous_delivery_receipt_sha256": "FEE212BDE7A23B596CF6E0084E79EEF18C9BF375E4104447D0ED0CA75F9FE4B7",
  "previous_postcheck_sha256": "048146B3F3D7E2B8F5BA56869D2F09B22C57168807B77DE056ED0443E98A2255",
  "prompt_sha256": "D0FA23C9509DA9F686A16137C1232521427B7E805DD848E0190EBFACF3D8B5E2",
  "scientific_scope_unchanged": true,
  "source_commit": "e1abfd83796f542578201eb6be2b9f17450494a5",
  "target": "COMPLETE_CURRENT_F30R_AND_DELIVER",
  "user_deadline": null,
  "user_request": "可以不必在今天18:00截止，修改为把这部分任务做完。"
}

24seed探索性，父模型重复引用不增加训练重复；机制复用2seed，不证明角色改变致败。

## 哈希、Git与交付

{
  "manifest.json": "16323F4D28A132F1577995ED90210BD4C71561F1B4926A54B480025D35F020A6",
  "input_manifest.json": "B0DD425455025BFA0EA61EBF60F5EAB6ADBB58DDC663445B71F7B352D3AD8888",
  "source_manifest.json": "0FB29B8DF78D47E3EB11E818A11002C4C6818AF5AB61FA9C49715BF78CEC0071",
  "seed_manifest.json": "F5C5A2CFF887CE357C055258FC2E0333D20B969C1B6376AC5A721A78179C73E0",
  "PREPARATION_READY.json": "597D8A185704A79D85F97E68E3E4382E79E4EBD145FC644FA8F486EDE6C61726",
  "local_backup.json": "1AC4AA239752358E6AEB949925561854F132E9C58E25F572F103B345176CEADF",
  "pilot_summary.json": "0230D111E4223CE6D1BDE3324C6BEF4D27ADA930B70E4F49032B7D10385A0D21",
  "budget.json": "FBA2ADCE2A7FD2F1AB6C756D808F97559CD35D0FCB8B935AA6B57813ABDF1392",
  "frozen_plan.json": "CA769556C1B7A897130BEF3CA41F6943132FC55180C23F0BDD94D5B412CF2537",
  "READY_FOR_FORMAL.json": "EBC881DE8ED613C745AE39DD5032245447214D1F87CF8E4ACFDF920C703E9507",
  "training_summary.json": "82D2DED28D8EB162356EB3796C71DEEB10D8AD10C167B6DF494242825B3CF501",
  "endpoint_models.json": "53F1EE688282CCC5432763F585BB21DD5161498FB3EA878C7025E3E45B77253A",
  "calibration_task_manifest.json": "C1403F1825459AC098B878A6AD79FDFA7CB0F9AF66B83D4AE620DAD6801DBC21",
  "evaluation_task_manifest.json": "74A4BEAA350818F8822ABECDE47CA4C588DF6B896377D49CD5C80D23CB3B4469",
  "validation_g1.json": "5C8C466B9A3D73CFB9592EA70E7C5133ABED0695D446C79AC2EA6AA26EF0F946",
  "validation_g5.json": "0CB508D3BA95AC8FE83DE55F54171E6095802340EEE3FFFA2028E87519C0BD2F",
  "same_state_mechanism.json": "D3E694ED184D29D5CFDA952BEF2E189E846002E14D827F35FFB9FF6792D57DB7",
  "summary.json": "FFA845CDA07FCD2974EB7B7AC912C126BCCEF23B6DB41F7009C01D56E7DB8449",
  "final.json": "EE71D8F8918B114CD9092D0C0B1B0DDEAE1D7F51975168191242E038F71D6B9A"
}
父SHA：580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349
源提交：e1abfd83796f542578201eb6be2b9f17450494a5
工程检查点提交（非生产准入）：None
分支codex/stage-f30r-runtime-safe-anchor，origin1106266806/puerto-rico-rl。
仅本轮文件提交，33历史未跟踪保留；main/Tag/D0/H1未改，不消费真人，不自动下一轮。
报告独立提交/有限push之后delivery_receipt绑定实际文件SHA/Gitblob/完整commit/远程及最终进程核验。
源码远程状态：{"attempts": [], "backup_status": "SYNCED", "local_commit": "e1abfd83796f542578201eb6be2b9f17450494a5", "remote_verified_commit": "e1abfd83796f542578201eb6be2b9f17450494a5"}
模型及运行数据本地忽略，不宣称Git异地备份。未知耗时null。
{"command": ["python", "runs/engineering_validation/stage_f30r/window4_independent_statistics.py"], "ended_at": 1791613072.688189, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w4_independent_statistics_a2_acb72572.log", "log_sha256": "503D5338BC5446F52EB73D939DA1FAE75F83A3284117B764BB5DA281326F0851", "owner_created_ticks": 134360866621439064, "owner_pid": 12392, "started_at": 1791613063.274576, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window4_independent_statistics.py"], "ended_at": 1791613018.4899402, "exit_code": 1, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w4_independent_statistics_a7d20f5c.log", "log_sha256": "32435163C901356384F3660274F4BB41FADC1D3BDA8759CF5B4F0E26B0B5EBD1", "owner_created_ticks": 134360866075479566, "owner_pid": 4040, "started_at": 1791613008.6818304, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window4_terminal.py", "verify"], "ended_at": 1791612777.328703, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w4_terminal_verify_3ceddd78.log", "log_sha256": "DFD9AE224143980B6C659C349E3E670F709EA770ACD02A4FB6B1E7E6997897A7", "owner_created_ticks": 134360862225168428, "owner_pid": 3316, "started_at": 1791612623.691491, "survivors": [], "timed_out": false}
