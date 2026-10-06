# F27低学习率模型池比例对照：第二执行窗口报告

状态`COMPLETE`；证据`NO_SUPPORTED_POOL_RATIO_REPAIR`；晋级`NOT_AUTHORIZED`。

对应Prompt64与Prompt65，分支codex/stage-f27-pool-ratio-retention。原F21 r0A及完整Adam；两臂学习率0.000075、额外角色熵0，仅改变冻结模型池比例20%/10%。D0保持冠军。

## 时间与安全窗口

- 原实验开始：2026-10-06T09:57:45.154+00:00 / 2026-10-06T17:57:45.154+08:00。
- 第二窗口开始：2026-10-06T14:40:59.316+00:00 / 2026-10-06T22:40:59.316+08:00；截止：2026-10-07T03:00:00.000+00:00 / 2026-10-07T11:00:00.000+08:00。
- 实际安全闭合：2026-10-06T21:18:02.035+00:00 / 2026-10-07T05:18:02.035+08:00；报告生成：2026-10-06T21:41:12.293+00:00 / 2026-10-07T05:41:12.293+08:00。
- 两窗口间暂停间隔：6943.788秒；本窗口墙钟：23822.720秒；原manifest至闭合：40816.881秒。
- 10:30派发截止、10:45计算结束、10:55网络关闭、10:59最后回收、11:00总截止。实际评测截止另由G1计时冻结，不延后。

## 数量与提交事实

|集合|目标|实际|
|---|---:|---:|
|PILOT|48 update / 98,304样本|48 update / 98304样本|
|FORMAL|384 update / 786,432样本|384 update / 786432样本|
|CALIBRATION|504分片 / 2,016局|504分片 / 2016局|
|EVALUATION|4,704分片 / 18,816局|4704分片 / 18816局|

|种类|运行|样本|update|完整对局|池样本比例|
|---|---|---:|---:|---:|---:|
|PILOT|s0P20|16384|8|101|12.951660%|
|PILOT|s0P10|16384|8|104|12.304688%|
|PILOT|s1P20|16384|8|101|13.262939%|
|PILOT|s1P10|16384|8|102|13.372803%|
|PILOT|s2P20|16384|8|98|22.808838%|
|PILOT|s2P10|16384|8|102|12.902832%|
|FORMAL|s0P20|131072|64|814|20.043945%|
|FORMAL|s0P10|131072|64|822|9.426117%|
|FORMAL|s1P20|131072|64|822|20.695496%|
|FORMAL|s1P10|131072|64|816|10.687256%|
|FORMAL|s2P20|131072|64|818|19.918060%|
|FORMAL|s2P10|131072|64|820|9.512329%|

半rollout/半update不计完成；最新指针为唯一训练提交事实。仪器更新与64局重放不计生产数量。

完整课程与角色样本分布、模型哈希及累计计时：

```json
[
  {
    "kind": "PILOT",
    "run": "s0P20",
    "samples": 16384,
    "updates": 8,
    "games": 101,
    "roles": 1739,
    "buckets": {
      "ANCHOR_HISTORICAL": 3659,
      "STRATEGIC_DUAL": 1976,
      "MIXED_STRATEGIC_EXPERT": 4447,
      "EXPERT_CONTROL": 1958,
      "CONVERSION_CHALLENGE": 2222,
      "FROZEN_POOL": 2122
    },
    "checkpoint_sha256": "5DDE3591A30B4193CD7B228A2B5869692E8BFC19F75A91FED5257252AC8BAC9C",
    "rollout_seconds": 184.0156782999984,
    "ppo_seconds": 12.928252100013196,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 16384,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 33,
          "sample_count": 3659,
          "percentage_training": 0.22332763671875,
          "learner_seats": {
            "0": 8,
            "1": 8,
            "2": 9,
            "3": 8
          },
          "composition_counts": {
            "D0+A+B": 5,
            "D0+A+C": 5,
            "D0+B+C": 5,
            "A+B+C": 5,
            "D0+D0+A": 5,
            "D0+D0+B": 4,
            "D0+D0+C": 4
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 12,
          "sample_count": 1976,
          "percentage_training": 0.12060546875,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 2,
            "S_NEW+S_NEW+S_NEW": 2,
            "S_OLD+S_NEW+D0": 2,
            "S_OLD+S_NEW+A": 2,
            "S_OLD+S_NEW+B": 2,
            "S_OLD+S_NEW+C": 2
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 24,
          "sample_count": 4447,
          "percentage_training": 0.27142333984375,
          "learner_seats": {
            "0": 7,
            "1": 6,
            "2": 5,
            "3": 6
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 3,
            "S_OLD+QB_v3+HHE_v3": 3,
            "S_NEW+QB_v3+HHE_v3": 5,
            "S_OLD+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+HHE_v3": 3
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 11,
          "sample_count": 1958,
          "percentage_training": 0.1195068359375,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 2
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 3,
            "QB_v3+HHE_v3+D0": 2
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 12,
          "sample_count": 2222,
          "percentage_training": 0.1356201171875,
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
          "episode_count": 13,
          "sample_count": 2122,
          "percentage_training": 0.1295166015625,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 4
          },
          "composition_counts": {
            "P0+P0+P0": 4,
            "P1+P1+P1": 3,
            "P2+P2+P2": 3,
            "P0+P1+P2": 3
          }
        }
      }
    },
    "other_decision_samples": 14645,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 0.8820780000532977,
    "timed_rollout_ppo_checkpoint_seconds": 197.8260084000649
  },
  {
    "kind": "PILOT",
    "run": "s0P10",
    "samples": 16384,
    "updates": 8,
    "games": 104,
    "roles": 1763,
    "buckets": {
      "ANCHOR_HISTORICAL": 3827,
      "STRATEGIC_DUAL": 2169,
      "MIXED_STRATEGIC_EXPERT": 3876,
      "EXPERT_CONTROL": 2118,
      "CONVERSION_CHALLENGE": 2378,
      "FROZEN_POOL": 2016
    },
    "checkpoint_sha256": "64434ECB344405BDD21B3D743DA8C1EA7CFBFB0D1A1BD00165C2BC8D81E983AB",
    "rollout_seconds": 186.5527101000771,
    "ppo_seconds": 13.060822299914435,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 16384,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 36,
          "sample_count": 3827,
          "percentage_training": 0.23358154296875,
          "learner_seats": {
            "0": 8,
            "1": 9,
            "2": 10,
            "3": 9
          },
          "composition_counts": {
            "D0+A+B": 6,
            "D0+A+C": 5,
            "D0+B+C": 5,
            "A+B+C": 5,
            "D0+D0+A": 5,
            "D0+D0+B": 5,
            "D0+D0+C": 5
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 13,
          "sample_count": 2169,
          "percentage_training": 0.13238525390625,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 4
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 3,
            "S_NEW+S_NEW+S_NEW": 2,
            "S_OLD+S_NEW+D0": 2,
            "S_OLD+S_NEW+A": 2,
            "S_OLD+S_NEW+B": 2,
            "S_OLD+S_NEW+C": 2
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 22,
          "sample_count": 3876,
          "percentage_training": 0.236572265625,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 5,
            "3": 5
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 3,
            "S_OLD+QB_v3+HHE_v3": 3,
            "S_NEW+QB_v3+HHE_v3": 5,
            "S_OLD+SLD_v3+HHE_v3": 4,
            "S_NEW+SLD_v3+HHE_v3": 2
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 12,
          "sample_count": 2118,
          "percentage_training": 0.1292724609375,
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
          "episode_count": 12,
          "sample_count": 2378,
          "percentage_training": 0.1451416015625,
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
          "episode_count": 13,
          "sample_count": 2016,
          "percentage_training": 0.123046875,
          "learner_seats": {
            "0": 4,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "P0+P0+P0": 4,
            "P1+P1+P1": 3,
            "P2+P2+P2": 3,
            "P0+P1+P2": 3
          }
        }
      }
    },
    "other_decision_samples": 14621,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 0.8379192000138573,
    "timed_rollout_ppo_checkpoint_seconds": 200.45145160000538
  },
  {
    "kind": "PILOT",
    "run": "s1P20",
    "samples": 16384,
    "updates": 8,
    "games": 101,
    "roles": 1710,
    "buckets": {
      "ANCHOR_HISTORICAL": 3172,
      "STRATEGIC_DUAL": 2071,
      "MIXED_STRATEGIC_EXPERT": 4977,
      "EXPERT_CONTROL": 1748,
      "CONVERSION_CHALLENGE": 2243,
      "FROZEN_POOL": 2173
    },
    "checkpoint_sha256": "8C255589F7A2195982378649A63D27C81B9D90C0B38AB905E47A8589AA606787",
    "rollout_seconds": 184.70037579996279,
    "ppo_seconds": 13.122783600061666,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 16384,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 29,
          "sample_count": 3172,
          "percentage_training": 0.193603515625,
          "learner_seats": {
            "0": 7,
            "1": 6,
            "2": 8,
            "3": 8
          },
          "composition_counts": {
            "D0+A+B": 5,
            "D0+A+C": 4,
            "D0+B+C": 4,
            "A+B+C": 4,
            "D0+D0+A": 4,
            "D0+D0+B": 4,
            "D0+D0+C": 4
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 13,
          "sample_count": 2071,
          "percentage_training": 0.12640380859375,
          "learner_seats": {
            "0": 3,
            "1": 4,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 3,
            "S_NEW+S_NEW+S_NEW": 2,
            "S_OLD+S_NEW+D0": 2,
            "S_OLD+S_NEW+A": 2,
            "S_OLD+S_NEW+B": 2,
            "S_OLD+S_NEW+C": 2
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 28,
          "sample_count": 4977,
          "percentage_training": 0.30377197265625,
          "learner_seats": {
            "0": 8,
            "1": 8,
            "2": 6,
            "3": 6
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 7,
            "S_NEW+SLD_v3+QB_v3": 3,
            "S_OLD+QB_v3+HHE_v3": 3,
            "S_NEW+QB_v3+HHE_v3": 6,
            "S_OLD+SLD_v3+HHE_v3": 6,
            "S_NEW+SLD_v3+HHE_v3": 3
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 10,
          "sample_count": 1748,
          "percentage_training": 0.106689453125,
          "learner_seats": {
            "0": 2,
            "1": 2,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 2,
            "QB_v3+HHE_v3+D0": 2
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 12,
          "sample_count": 2243,
          "percentage_training": 0.13690185546875,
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
          "episode_count": 13,
          "sample_count": 2173,
          "percentage_training": 0.13262939453125,
          "learner_seats": {
            "0": 4,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "P0+P0+P0": 4,
            "P1+P1+P1": 3,
            "P2+P2+P2": 3,
            "P0+P1+P2": 3
          }
        }
      }
    },
    "other_decision_samples": 14674,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 0.8282166999415495,
    "timed_rollout_ppo_checkpoint_seconds": 198.651376099966
  },
  {
    "kind": "PILOT",
    "run": "s1P10",
    "samples": 16384,
    "updates": 8,
    "games": 102,
    "roles": 1746,
    "buckets": {
      "ANCHOR_HISTORICAL": 3439,
      "STRATEGIC_DUAL": 2182,
      "MIXED_STRATEGIC_EXPERT": 4809,
      "EXPERT_CONTROL": 1803,
      "CONVERSION_CHALLENGE": 1960,
      "FROZEN_POOL": 2191
    },
    "checkpoint_sha256": "5A79DB7A352FBC110F3AAE272220EC8CC04B65D7097C13F0783F70BB70CFB48C",
    "rollout_seconds": 184.7642959000077,
    "ppo_seconds": 13.317513399990276,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 16384,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 30,
          "sample_count": 3439,
          "percentage_training": 0.20989990234375,
          "learner_seats": {
            "0": 7,
            "1": 7,
            "2": 8,
            "3": 8
          },
          "composition_counts": {
            "D0+A+B": 5,
            "D0+A+C": 5,
            "D0+B+C": 4,
            "A+B+C": 4,
            "D0+D0+A": 4,
            "D0+D0+B": 4,
            "D0+D0+C": 4
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 14,
          "sample_count": 2182,
          "percentage_training": 0.1331787109375,
          "learner_seats": {
            "0": 4,
            "1": 4,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 3,
            "S_NEW+S_NEW+S_NEW": 3,
            "S_OLD+S_NEW+D0": 2,
            "S_OLD+S_NEW+A": 2,
            "S_OLD+S_NEW+B": 2,
            "S_OLD+S_NEW+C": 2
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 27,
          "sample_count": 4809,
          "percentage_training": 0.29351806640625,
          "learner_seats": {
            "0": 7,
            "1": 8,
            "2": 6,
            "3": 6
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 6,
            "S_NEW+SLD_v3+QB_v3": 3,
            "S_OLD+QB_v3+HHE_v3": 3,
            "S_NEW+QB_v3+HHE_v3": 6,
            "S_OLD+SLD_v3+HHE_v3": 6,
            "S_NEW+SLD_v3+HHE_v3": 3
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 11,
          "sample_count": 1803,
          "percentage_training": 0.11004638671875,
          "learner_seats": {
            "0": 3,
            "1": 2,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 3,
            "QB_v3+HHE_v3+D0": 2
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 11,
          "sample_count": 1960,
          "percentage_training": 0.11962890625,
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
          "episode_count": 13,
          "sample_count": 2191,
          "percentage_training": 0.13372802734375,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 4,
            "3": 3
          },
          "composition_counts": {
            "P0+P0+P0": 4,
            "P1+P1+P1": 3,
            "P2+P2+P2": 3,
            "P0+P1+P2": 3
          }
        }
      }
    },
    "other_decision_samples": 14638,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 0.8327403998700902,
    "timed_rollout_ppo_checkpoint_seconds": 198.91454969986808
  },
  {
    "kind": "PILOT",
    "run": "s2P20",
    "samples": 16384,
    "updates": 8,
    "games": 98,
    "roles": 1660,
    "buckets": {
      "ANCHOR_HISTORICAL": 2310,
      "STRATEGIC_DUAL": 1759,
      "MIXED_STRATEGIC_EXPERT": 4414,
      "EXPERT_CONTROL": 1894,
      "CONVERSION_CHALLENGE": 2270,
      "FROZEN_POOL": 3737
    },
    "checkpoint_sha256": "120805C71CDC8E5BAA4D5DA030DDCDDC83C348A15DCCBA6152DD70227D04631D",
    "rollout_seconds": 174.8977163999807,
    "ppo_seconds": 11.864896299957763,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 16384,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 19,
          "sample_count": 2310,
          "percentage_training": 0.1409912109375,
          "learner_seats": {
            "0": 5,
            "1": 5,
            "2": 5,
            "3": 4
          },
          "composition_counts": {
            "D0+A+B": 3,
            "D0+A+C": 3,
            "D0+B+C": 3,
            "A+B+C": 3,
            "D0+D0+A": 3,
            "D0+D0+B": 2,
            "D0+D0+C": 2
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 11,
          "sample_count": 1759,
          "percentage_training": 0.10736083984375,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 2
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 2,
            "S_NEW+S_NEW+S_NEW": 2,
            "S_OLD+S_NEW+D0": 2,
            "S_OLD+S_NEW+A": 2,
            "S_OLD+S_NEW+B": 2,
            "S_OLD+S_NEW+C": 1
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 24,
          "sample_count": 4414,
          "percentage_training": 0.2694091796875,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 6,
            "3": 6
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 3,
            "S_OLD+QB_v3+HHE_v3": 3,
            "S_NEW+QB_v3+HHE_v3": 5,
            "S_OLD+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+HHE_v3": 3
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 11,
          "sample_count": 1894,
          "percentage_training": 0.1156005859375,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 2
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 3,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 3,
            "QB_v3+HHE_v3+D0": 2
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 13,
          "sample_count": 2270,
          "percentage_training": 0.1385498046875,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 3,
            "3": 4
          },
          "composition_counts": {
            "S_NEW+D0+A": 5,
            "S_OLD+D0+B": 4,
            "S_NEW+D0+C": 4
          }
        },
        "FROZEN_POOL": {
          "episode_count": 24,
          "sample_count": 3737,
          "percentage_training": 0.22808837890625,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 5,
            "3": 7
          },
          "composition_counts": {
            "P0+P0+P0": 6,
            "P1+P1+P1": 6,
            "P2+P2+P2": 6,
            "P0+P1+P2": 6
          }
        }
      }
    },
    "other_decision_samples": 14724,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 0.7764858999871649,
    "timed_rollout_ppo_checkpoint_seconds": 187.53909859992564
  },
  {
    "kind": "PILOT",
    "run": "s2P10",
    "samples": 16384,
    "updates": 8,
    "games": 102,
    "roles": 1763,
    "buckets": {
      "ANCHOR_HISTORICAL": 3932,
      "STRATEGIC_DUAL": 1896,
      "MIXED_STRATEGIC_EXPERT": 4137,
      "EXPERT_CONTROL": 2043,
      "CONVERSION_CHALLENGE": 2262,
      "FROZEN_POOL": 2114
    },
    "checkpoint_sha256": "AD24880BF4F5604A33F096340A16F074109B7EB02042A810E5BA05F26C7A744A",
    "rollout_seconds": 174.21468109998386,
    "ppo_seconds": 11.984637100016698,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 16384,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 35,
          "sample_count": 3932,
          "percentage_training": 0.239990234375,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 9,
            "3": 8
          },
          "composition_counts": {
            "D0+A+B": 5,
            "D0+A+C": 5,
            "D0+B+C": 5,
            "A+B+C": 5,
            "D0+D0+A": 5,
            "D0+D0+B": 5,
            "D0+D0+C": 5
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 11,
          "sample_count": 1896,
          "percentage_training": 0.11572265625,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 2,
            "3": 3
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 2,
            "S_NEW+S_NEW+S_NEW": 2,
            "S_OLD+S_NEW+D0": 2,
            "S_OLD+S_NEW+A": 2,
            "S_OLD+S_NEW+B": 2,
            "S_OLD+S_NEW+C": 1
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 23,
          "sample_count": 4137,
          "percentage_training": 0.25250244140625,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 5,
            "3": 6
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 5,
            "S_NEW+SLD_v3+QB_v3": 3,
            "S_OLD+QB_v3+HHE_v3": 3,
            "S_NEW+QB_v3+HHE_v3": 5,
            "S_OLD+SLD_v3+HHE_v3": 5,
            "S_NEW+SLD_v3+HHE_v3": 2
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 12,
          "sample_count": 2043,
          "percentage_training": 0.12469482421875,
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
          "episode_count": 12,
          "sample_count": 2262,
          "percentage_training": 0.1380615234375,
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
          "episode_count": 13,
          "sample_count": 2114,
          "percentage_training": 0.1290283203125,
          "learner_seats": {
            "0": 3,
            "1": 3,
            "2": 4,
            "3": 3
          },
          "composition_counts": {
            "P0+P0+P0": 4,
            "P1+P1+P1": 3,
            "P2+P2+P2": 3,
            "P0+P1+P2": 3
          }
        }
      }
    },
    "other_decision_samples": 14621,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 0.7801932000438683,
    "timed_rollout_ppo_checkpoint_seconds": 186.97951140004443
  },
  {
    "kind": "FORMAL",
    "run": "s0P20",
    "samples": 131072,
    "updates": 64,
    "games": 814,
    "roles": 13219,
    "buckets": {
      "ANCHOR_HISTORICAL": 25784,
      "STRATEGIC_DUAL": 21420,
      "MIXED_STRATEGIC_EXPERT": 36853,
      "EXPERT_CONTROL": 10114,
      "CONVERSION_CHALLENGE": 10629,
      "FROZEN_POOL": 26272
    },
    "checkpoint_sha256": "F8BF198B190378D2D846C50AE39DF83C8E3DDF51CDF13D88E5C6A397CDB4DC80",
    "rollout_seconds": 1415.682796899986,
    "ppo_seconds": 100.59394599974621,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 131072,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 215,
          "sample_count": 25784,
          "percentage_training": 0.19671630859375,
          "learner_seats": {
            "0": 55,
            "1": 52,
            "2": 55,
            "3": 53
          },
          "composition_counts": {
            "D0+A+B": 31,
            "D0+A+C": 31,
            "D0+B+C": 31,
            "A+B+C": 31,
            "D0+D0+A": 31,
            "D0+D0+B": 30,
            "D0+D0+C": 30
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 125,
          "sample_count": 21420,
          "percentage_training": 0.163421630859375,
          "learner_seats": {
            "0": 30,
            "1": 33,
            "2": 32,
            "3": 30
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 21,
            "S_NEW+S_NEW+S_NEW": 21,
            "S_OLD+S_NEW+D0": 21,
            "S_OLD+S_NEW+A": 21,
            "S_OLD+S_NEW+B": 21,
            "S_OLD+S_NEW+C": 20
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 201,
          "sample_count": 36853,
          "percentage_training": 0.28116607666015625,
          "learner_seats": {
            "0": 52,
            "1": 50,
            "2": 48,
            "3": 51
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 45,
            "S_NEW+SLD_v3+QB_v3": 23,
            "S_OLD+QB_v3+HHE_v3": 23,
            "S_NEW+QB_v3+HHE_v3": 44,
            "S_OLD+SLD_v3+HHE_v3": 44,
            "S_NEW+SLD_v3+HHE_v3": 22
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 58,
          "sample_count": 10114,
          "percentage_training": 0.0771636962890625,
          "learner_seats": {
            "0": 15,
            "1": 13,
            "2": 15,
            "3": 15
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 15,
            "SLD_v3+QB_v3+D0": 15,
            "SLD_v3+HHE_v3+D0": 14,
            "QB_v3+HHE_v3+D0": 14
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 57,
          "sample_count": 10629,
          "percentage_training": 0.08109283447265625,
          "learner_seats": {
            "0": 13,
            "1": 16,
            "2": 14,
            "3": 14
          },
          "composition_counts": {
            "S_NEW+D0+A": 19,
            "S_OLD+D0+B": 19,
            "S_NEW+D0+C": 19
          }
        },
        "FROZEN_POOL": {
          "episode_count": 162,
          "sample_count": 26272,
          "percentage_training": 0.200439453125,
          "learner_seats": {
            "0": 40,
            "1": 41,
            "2": 40,
            "3": 41
          },
          "composition_counts": {
            "P0+P0+P0": 41,
            "P1+P1+P1": 41,
            "P2+P2+P2": 40,
            "P0+P1+P2": 40
          }
        }
      }
    },
    "other_decision_samples": 117853,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 7.211306899727788,
    "timed_rollout_ppo_checkpoint_seconds": 1523.48804979946
  },
  {
    "kind": "FORMAL",
    "run": "s0P10",
    "samples": 131072,
    "updates": 64,
    "games": 822,
    "roles": 13393,
    "buckets": {
      "ANCHOR_HISTORICAL": 29793,
      "STRATEGIC_DUAL": 23118,
      "MIXED_STRATEGIC_EXPERT": 41708,
      "EXPERT_CONTROL": 11669,
      "CONVERSION_CHALLENGE": 12429,
      "FROZEN_POOL": 12355
    },
    "checkpoint_sha256": "E9533711744A6B45924F81539B2A596EF529B9E21AEDE84FF67704D6C90FBFC0",
    "rollout_seconds": 1453.5462835998042,
    "ppo_seconds": 100.5400659001898,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 131072,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 249,
          "sample_count": 29793,
          "percentage_training": 0.22730255126953125,
          "learner_seats": {
            "0": 62,
            "1": 61,
            "2": 65,
            "3": 61
          },
          "composition_counts": {
            "D0+A+B": 36,
            "D0+A+C": 36,
            "D0+B+C": 36,
            "A+B+C": 36,
            "D0+D0+A": 35,
            "D0+D0+B": 35,
            "D0+D0+C": 35
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 135,
          "sample_count": 23118,
          "percentage_training": 0.1763763427734375,
          "learner_seats": {
            "0": 33,
            "1": 36,
            "2": 33,
            "3": 33
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 23,
            "S_NEW+S_NEW+S_NEW": 23,
            "S_OLD+S_NEW+D0": 23,
            "S_OLD+S_NEW+A": 22,
            "S_OLD+S_NEW+B": 22,
            "S_OLD+S_NEW+C": 22
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 234,
          "sample_count": 41708,
          "percentage_training": 0.318206787109375,
          "learner_seats": {
            "0": 59,
            "1": 59,
            "2": 58,
            "3": 58
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 52,
            "S_NEW+SLD_v3+QB_v3": 26,
            "S_OLD+QB_v3+HHE_v3": 26,
            "S_NEW+QB_v3+HHE_v3": 52,
            "S_OLD+SLD_v3+HHE_v3": 52,
            "S_NEW+SLD_v3+HHE_v3": 26
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 66,
          "sample_count": 11669,
          "percentage_training": 0.08902740478515625,
          "learner_seats": {
            "0": 18,
            "1": 15,
            "2": 15,
            "3": 18
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 17,
            "SLD_v3+QB_v3+D0": 17,
            "SLD_v3+HHE_v3+D0": 16,
            "QB_v3+HHE_v3+D0": 16
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 68,
          "sample_count": 12429,
          "percentage_training": 0.09482574462890625,
          "learner_seats": {
            "0": 17,
            "1": 17,
            "2": 16,
            "3": 18
          },
          "composition_counts": {
            "S_NEW+D0+A": 23,
            "S_OLD+D0+B": 23,
            "S_NEW+D0+C": 22
          }
        },
        "FROZEN_POOL": {
          "episode_count": 74,
          "sample_count": 12355,
          "percentage_training": 0.09426116943359375,
          "learner_seats": {
            "0": 18,
            "1": 19,
            "2": 19,
            "3": 18
          },
          "composition_counts": {
            "P0+P0+P0": 19,
            "P1+P1+P1": 19,
            "P2+P2+P2": 18,
            "P0+P1+P2": 18
          }
        }
      }
    },
    "other_decision_samples": 117679,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 7.216923899948597,
    "timed_rollout_ppo_checkpoint_seconds": 1561.3032733999426
  },
  {
    "kind": "FORMAL",
    "run": "s1P20",
    "samples": 131072,
    "updates": 64,
    "games": 822,
    "roles": 13179,
    "buckets": {
      "ANCHOR_HISTORICAL": 26265,
      "STRATEGIC_DUAL": 20970,
      "MIXED_STRATEGIC_EXPERT": 36051,
      "EXPERT_CONTROL": 9885,
      "CONVERSION_CHALLENGE": 10775,
      "FROZEN_POOL": 27126
    },
    "checkpoint_sha256": "098EFBF15ACA0DB9496F48B3ACADAA5070E6D9646F7E921A44E3F1807460C9A1",
    "rollout_seconds": 1487.1857220999664,
    "ppo_seconds": 99.8440363999689,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 131072,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 225,
          "sample_count": 26265,
          "percentage_training": 0.20038604736328125,
          "learner_seats": {
            "0": 57,
            "1": 55,
            "2": 57,
            "3": 56
          },
          "composition_counts": {
            "D0+A+B": 33,
            "D0+A+C": 32,
            "D0+B+C": 32,
            "A+B+C": 32,
            "D0+D0+A": 32,
            "D0+D0+B": 32,
            "D0+D0+C": 32
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 121,
          "sample_count": 20970,
          "percentage_training": 0.1599884033203125,
          "learner_seats": {
            "0": 29,
            "1": 31,
            "2": 32,
            "3": 29
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 21,
            "S_NEW+S_NEW+S_NEW": 20,
            "S_OLD+S_NEW+D0": 20,
            "S_OLD+S_NEW+A": 20,
            "S_OLD+S_NEW+B": 20,
            "S_OLD+S_NEW+C": 20
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 197,
          "sample_count": 36051,
          "percentage_training": 0.27504730224609375,
          "learner_seats": {
            "0": 50,
            "1": 49,
            "2": 48,
            "3": 50
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 43,
            "S_NEW+SLD_v3+QB_v3": 22,
            "S_OLD+QB_v3+HHE_v3": 22,
            "S_NEW+QB_v3+HHE_v3": 44,
            "S_OLD+SLD_v3+HHE_v3": 44,
            "S_NEW+SLD_v3+HHE_v3": 22
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 57,
          "sample_count": 9885,
          "percentage_training": 0.07541656494140625,
          "learner_seats": {
            "0": 14,
            "1": 13,
            "2": 15,
            "3": 15
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 15,
            "SLD_v3+QB_v3+D0": 14,
            "SLD_v3+HHE_v3+D0": 14,
            "QB_v3+HHE_v3+D0": 14
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 59,
          "sample_count": 10775,
          "percentage_training": 0.08220672607421875,
          "learner_seats": {
            "0": 15,
            "1": 15,
            "2": 14,
            "3": 15
          },
          "composition_counts": {
            "S_NEW+D0+A": 20,
            "S_OLD+D0+B": 20,
            "S_NEW+D0+C": 19
          }
        },
        "FROZEN_POOL": {
          "episode_count": 167,
          "sample_count": 27126,
          "percentage_training": 0.2069549560546875,
          "learner_seats": {
            "0": 42,
            "1": 44,
            "2": 40,
            "3": 41
          },
          "composition_counts": {
            "P0+P0+P0": 42,
            "P1+P1+P1": 42,
            "P2+P2+P2": 42,
            "P0+P1+P2": 41
          }
        }
      }
    },
    "other_decision_samples": 117893,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 7.233547100098804,
    "timed_rollout_ppo_checkpoint_seconds": 1594.263305600034
  },
  {
    "kind": "FORMAL",
    "run": "s1P10",
    "samples": 131072,
    "updates": 64,
    "games": 816,
    "roles": 13270,
    "buckets": {
      "ANCHOR_HISTORICAL": 29233,
      "STRATEGIC_DUAL": 22805,
      "MIXED_STRATEGIC_EXPERT": 40678,
      "EXPERT_CONTROL": 12371,
      "CONVERSION_CHALLENGE": 11977,
      "FROZEN_POOL": 14008
    },
    "checkpoint_sha256": "3542B1664A57DDF0B6A7651DAB84B1DD60BC99D7414D56B0FBDD8E8F209497E2",
    "rollout_seconds": 1441.5193881999003,
    "ppo_seconds": 99.9984090999933,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 131072,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 247,
          "sample_count": 29233,
          "percentage_training": 0.22303009033203125,
          "learner_seats": {
            "0": 60,
            "1": 59,
            "2": 64,
            "3": 64
          },
          "composition_counts": {
            "D0+A+B": 36,
            "D0+A+C": 36,
            "D0+B+C": 35,
            "A+B+C": 35,
            "D0+D0+A": 35,
            "D0+D0+B": 35,
            "D0+D0+C": 35
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 132,
          "sample_count": 22805,
          "percentage_training": 0.17398834228515625,
          "learner_seats": {
            "0": 34,
            "1": 33,
            "2": 32,
            "3": 33
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 22,
            "S_NEW+S_NEW+S_NEW": 22,
            "S_OLD+S_NEW+D0": 22,
            "S_OLD+S_NEW+A": 22,
            "S_OLD+S_NEW+B": 22,
            "S_OLD+S_NEW+C": 22
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 221,
          "sample_count": 40678,
          "percentage_training": 0.3103485107421875,
          "learner_seats": {
            "0": 56,
            "1": 56,
            "2": 53,
            "3": 56
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 49,
            "S_NEW+SLD_v3+QB_v3": 25,
            "S_OLD+QB_v3+HHE_v3": 25,
            "S_NEW+QB_v3+HHE_v3": 49,
            "S_OLD+SLD_v3+HHE_v3": 49,
            "S_NEW+SLD_v3+HHE_v3": 24
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 71,
          "sample_count": 12371,
          "percentage_training": 0.09438323974609375,
          "learner_seats": {
            "0": 18,
            "1": 18,
            "2": 18,
            "3": 17
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 18,
            "SLD_v3+QB_v3+D0": 18,
            "SLD_v3+HHE_v3+D0": 18,
            "QB_v3+HHE_v3+D0": 17
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 64,
          "sample_count": 11977,
          "percentage_training": 0.09137725830078125,
          "learner_seats": {
            "0": 16,
            "1": 15,
            "2": 18,
            "3": 15
          },
          "composition_counts": {
            "S_NEW+D0+A": 22,
            "S_OLD+D0+B": 21,
            "S_NEW+D0+C": 21
          }
        },
        "FROZEN_POOL": {
          "episode_count": 85,
          "sample_count": 14008,
          "percentage_training": 0.10687255859375,
          "learner_seats": {
            "0": 21,
            "1": 24,
            "2": 20,
            "3": 20
          },
          "composition_counts": {
            "P0+P0+P0": 22,
            "P1+P1+P1": 21,
            "P2+P2+P2": 21,
            "P0+P1+P2": 21
          }
        }
      }
    },
    "other_decision_samples": 117802,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 7.207135100150481,
    "timed_rollout_ppo_checkpoint_seconds": 1548.724932400044
  },
  {
    "kind": "FORMAL",
    "run": "s2P20",
    "samples": 131072,
    "updates": 64,
    "games": 818,
    "roles": 13350,
    "buckets": {
      "ANCHOR_HISTORICAL": 27398,
      "STRATEGIC_DUAL": 20860,
      "MIXED_STRATEGIC_EXPERT": 36231,
      "EXPERT_CONTROL": 10168,
      "CONVERSION_CHALLENGE": 10308,
      "FROZEN_POOL": 26107
    },
    "checkpoint_sha256": "38F55C140814582FA9B5BC0DD4AF21C6B2ADA845733B02AB88B7CA5A3ABFBA5C",
    "rollout_seconds": 1330.7495602001436,
    "ppo_seconds": 93.26939200022025,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 131072,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 232,
          "sample_count": 27398,
          "percentage_training": 0.2090301513671875,
          "learner_seats": {
            "0": 59,
            "1": 58,
            "2": 58,
            "3": 57
          },
          "composition_counts": {
            "D0+A+B": 34,
            "D0+A+C": 33,
            "D0+B+C": 33,
            "A+B+C": 33,
            "D0+D0+A": 33,
            "D0+D0+B": 33,
            "D0+D0+C": 33
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 121,
          "sample_count": 20860,
          "percentage_training": 0.159149169921875,
          "learner_seats": {
            "0": 30,
            "1": 30,
            "2": 31,
            "3": 30
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 21,
            "S_NEW+S_NEW+S_NEW": 20,
            "S_OLD+S_NEW+D0": 20,
            "S_OLD+S_NEW+A": 20,
            "S_OLD+S_NEW+B": 20,
            "S_OLD+S_NEW+C": 20
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 197,
          "sample_count": 36231,
          "percentage_training": 0.27642059326171875,
          "learner_seats": {
            "0": 46,
            "1": 50,
            "2": 50,
            "3": 51
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 43,
            "S_NEW+SLD_v3+QB_v3": 22,
            "S_OLD+QB_v3+HHE_v3": 22,
            "S_NEW+QB_v3+HHE_v3": 44,
            "S_OLD+SLD_v3+HHE_v3": 44,
            "S_NEW+SLD_v3+HHE_v3": 22
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 56,
          "sample_count": 10168,
          "percentage_training": 0.07757568359375,
          "learner_seats": {
            "0": 14,
            "1": 15,
            "2": 14,
            "3": 13
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 14,
            "SLD_v3+QB_v3+D0": 14,
            "SLD_v3+HHE_v3+D0": 14,
            "QB_v3+HHE_v3+D0": 14
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 57,
          "sample_count": 10308,
          "percentage_training": 0.078643798828125,
          "learner_seats": {
            "0": 14,
            "1": 14,
            "2": 15,
            "3": 14
          },
          "composition_counts": {
            "S_NEW+D0+A": 19,
            "S_OLD+D0+B": 19,
            "S_NEW+D0+C": 19
          }
        },
        "FROZEN_POOL": {
          "episode_count": 159,
          "sample_count": 26107,
          "percentage_training": 0.19918060302734375,
          "learner_seats": {
            "0": 43,
            "1": 39,
            "2": 37,
            "3": 40
          },
          "composition_counts": {
            "P0+P0+P0": 40,
            "P1+P1+P1": 40,
            "P2+P2+P2": 40,
            "P0+P1+P2": 39
          }
        }
      }
    },
    "other_decision_samples": 117722,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 6.609402799571399,
    "timed_rollout_ppo_checkpoint_seconds": 1430.6283549999353
  },
  {
    "kind": "FORMAL",
    "run": "s2P10",
    "samples": 131072,
    "updates": 64,
    "games": 820,
    "roles": 13432,
    "buckets": {
      "ANCHOR_HISTORICAL": 30051,
      "STRATEGIC_DUAL": 22836,
      "MIXED_STRATEGIC_EXPERT": 40537,
      "EXPERT_CONTROL": 12131,
      "CONVERSION_CHALLENGE": 13049,
      "FROZEN_POOL": 12468
    },
    "checkpoint_sha256": "0D4CCE14A29F83833B2F638740096721E6AF694290A829AF14A63F547969E216",
    "rollout_seconds": 1372.265635299671,
    "ppo_seconds": 93.36425129999407,
    "worker_active_seconds": null,
    "full_curriculum_distribution": {
      "total_samples": 131072,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 253,
          "sample_count": 30051,
          "percentage_training": 0.22927093505859375,
          "learner_seats": {
            "0": 65,
            "1": 61,
            "2": 65,
            "3": 62
          },
          "composition_counts": {
            "D0+A+B": 37,
            "D0+A+C": 36,
            "D0+B+C": 36,
            "A+B+C": 36,
            "D0+D0+A": 36,
            "D0+D0+B": 36,
            "D0+D0+C": 36
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 132,
          "sample_count": 22836,
          "percentage_training": 0.174224853515625,
          "learner_seats": {
            "0": 33,
            "1": 33,
            "2": 33,
            "3": 33
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 22,
            "S_NEW+S_NEW+S_NEW": 22,
            "S_OLD+S_NEW+D0": 22,
            "S_OLD+S_NEW+A": 22,
            "S_OLD+S_NEW+B": 22,
            "S_OLD+S_NEW+C": 22
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 223,
          "sample_count": 40537,
          "percentage_training": 0.30927276611328125,
          "learner_seats": {
            "0": 54,
            "1": 58,
            "2": 57,
            "3": 54
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 49,
            "S_NEW+SLD_v3+QB_v3": 25,
            "S_OLD+QB_v3+HHE_v3": 25,
            "S_NEW+QB_v3+HHE_v3": 50,
            "S_OLD+SLD_v3+HHE_v3": 49,
            "S_NEW+SLD_v3+HHE_v3": 25
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 68,
          "sample_count": 12131,
          "percentage_training": 0.09255218505859375,
          "learner_seats": {
            "0": 17,
            "1": 17,
            "2": 16,
            "3": 18
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 17,
            "SLD_v3+QB_v3+D0": 17,
            "SLD_v3+HHE_v3+D0": 17,
            "QB_v3+HHE_v3+D0": 17
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 71,
          "sample_count": 13049,
          "percentage_training": 0.09955596923828125,
          "learner_seats": {
            "0": 18,
            "1": 17,
            "2": 17,
            "3": 19
          },
          "composition_counts": {
            "S_NEW+D0+A": 24,
            "S_OLD+D0+B": 24,
            "S_NEW+D0+C": 23
          }
        },
        "FROZEN_POOL": {
          "episode_count": 77,
          "sample_count": 12468,
          "percentage_training": 0.095123291015625,
          "learner_seats": {
            "0": 19,
            "1": 20,
            "2": 18,
            "3": 20
          },
          "composition_counts": {
            "P0+P0+P0": 20,
            "P1+P1+P1": 19,
            "P2+P2+P2": 19,
            "P0+P1+P2": 19
          }
        }
      }
    },
    "other_decision_samples": 117640,
    "role_distribution_definition": "role selection versus all other learner decisions",
    "checkpoint_seconds": 6.646419799886644,
    "timed_rollout_ppo_checkpoint_seconds": 1472.2763063995517
  }
]
```

## 工程验收与异常

- G1 `C:\Python\Python314\python.exe -m pytest --maxfail=1 -p tests.training.f25_legacy_compat -p tests.training.f27_legacy_web_compat -q --basetemp runs/f27_g1_pytest_tmp -o cache_dir=runs/f27_g1_pytest_cache`：退出码0，3253.321秒，562测试通过；日志SHA `C01C1811DE489C4278C85579EBBC72E4D281828ED50756AB65595C6FE2545720`。
- G1 `C:\Python\Python314\python.exe -m ruff check src tests scripts validation`：退出码0，0.523秒；日志SHA `82B3E6A6C090A57601D22943BD23FCA9218D1031DBE5A7B754092F9A156B4F18`。
- G1 `C:\Python\Python314\python.exe -m ruff format --check scripts/stage_f27.py scripts/train_stage_f27.py scripts/evaluate_stage_f27.py tests/training/test_stage_f27_training.py tests/training/test_stage_f27_evaluation.py tests/training/f25_legacy_compat.py tests/training/f27_legacy_web_compat.py`：退出码0，0.280秒；日志SHA `0321FFFCB91606A42C0A19D8C1121D5C544379D663821FCE616C71A7BB62F6B5`。
- G1 `C:\Python\Python314\python.exe -m mypy src --cache-dir runs/f27_g1_mypy_cache`：退出码0，31.013秒；日志SHA `EBC452C04843A6E276FCBCB457BB24C28FD326FFD6DBABB8C368B2549602046E`。
- G1 `C:\Python\Python314\python.exe -m mypy scripts/stage_f27.py scripts/train_stage_f27.py scripts/evaluate_stage_f27.py --follow-imports=silent --cache-dir runs/f27_g1_mypy_cache`：退出码0，15.182秒；日志SHA `281A094C39385B4D7B53E5DB635F52158036861433C2A4975B9039E77A627A24`。
- G1 `C:\Python\Python314\python.exe -m compileall -q src scripts tests validation`：退出码0，0.271秒；日志SHA `E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855`。
- G1 `C:\Python\Python314\python.exe scripts/play_random_games.py --games 10 --seed 0`：退出码0，0.519秒；日志SHA `98B289718609A1ED2619AA30F2E7A48BBEEB09469B8C163028060B9CF328A9EF`。
- G1 `C:\Python\Python314\python.exe scripts/validate_cross_process_replay.py --games 2 --seed 0`：退出码0，1.292秒；日志SHA `C6237684F7B6C20F8D470A59DB72531F2977578577FFE1704959255D8EE509ED`。
- G5 `C:\Python\Python314\python.exe -m pytest --maxfail=1 -p tests.training.f25_legacy_compat -p tests.training.f27_legacy_web_compat -q --basetemp runs/f27_g5_pytest_tmp -o cache_dir=runs/f27_g5_pytest_cache`：退出码0，2266.349秒，562测试通过；日志SHA `7DC40EAF2C998433392F18FA3A9AD8518B231B96F6EB07B43E073B3E52AC1513`。
- G5 `C:\Python\Python314\python.exe -m ruff check src tests scripts validation`：退出码0，0.555秒；日志SHA `82B3E6A6C090A57601D22943BD23FCA9218D1031DBE5A7B754092F9A156B4F18`。
- G5 `C:\Python\Python314\python.exe -m ruff format --check scripts/stage_f27.py scripts/train_stage_f27.py scripts/evaluate_stage_f27.py tests/training/test_stage_f27_training.py tests/training/test_stage_f27_evaluation.py tests/training/f25_legacy_compat.py tests/training/f27_legacy_web_compat.py`：退出码0，0.282秒；日志SHA `0321FFFCB91606A42C0A19D8C1121D5C544379D663821FCE616C71A7BB62F6B5`。
- G5 `C:\Python\Python314\python.exe -m mypy src --cache-dir runs/f27_g5_mypy_cache`：退出码0，30.295秒；日志SHA `EBC452C04843A6E276FCBCB457BB24C28FD326FFD6DBABB8C368B2549602046E`。
- G5 `C:\Python\Python314\python.exe -m mypy scripts/stage_f27.py scripts/train_stage_f27.py scripts/evaluate_stage_f27.py --follow-imports=silent --cache-dir runs/f27_g5_mypy_cache`：退出码0，15.246秒；日志SHA `281A094C39385B4D7B53E5DB635F52158036861433C2A4975B9039E77A627A24`。
- G5 `C:\Python\Python314\python.exe -m compileall -q src scripts tests validation`：退出码0，0.294秒；日志SHA `E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855`。
- G5 `C:\Python\Python314\python.exe scripts/play_random_games.py --games 10 --seed 0`：退出码0，0.565秒；日志SHA `98B289718609A1ED2619AA30F2E7A48BBEEB09469B8C163028060B9CF328A9EF`。
- G5 `C:\Python\Python314\python.exe scripts/validate_cross_process_replay.py --games 2 --seed 0`：退出码0，1.154秒；日志SHA `C6237684F7B6C20F8D470A59DB72531F2977578577FFE1704959255D8EE509ED`。

第一窗口失败和取消尝试完整保留在Report68及validation_attempts；最终源码必须独立全量通过。补充插件只鉴真已授权H1服务文件变化和既有历史测试时钟，不跳过新失败、不替换真实PPO或游戏。

本窗口终止/暂停原因：

```json
{
  "ended_at": 1791321481.5404937,
  "learning_evidence_status": "NO_SUPPORTED_POOL_RATIO_REPAIR",
  "promotion_status": "NOT_AUTHORIZED",
  "protocol": "stage_f27_pool_ratio_retention_v1",
  "started_at": 1791280665.1549635,
  "status": "COMPLETE",
  "summary_sha256": "0F5C5B43E5B3CEE15B55435AAFF1B8256AB621BA3BBFF48ED31CC5FEB9AED185"
}
```

## 预算、阶段与活动计时

`budget.json`：

```json
{
  "decided_at": 1791305464.5626514,
  "decision": {
    "estimated_evaluation_seconds": 14896.900481,
    "estimated_train_seconds": 4445.598022,
    "safety_factor": 1.25,
    "scope": "COMPLETE_EXPERIMENT_NO_WINDOW_FEASIBILITY_GATE",
    "target_samples": 131072
  },
  "pilot_summary_sha256": "E1780967029D02BD08CAA65FEAC22C8768F70673DD2DED258B314889F84CD7E2",
  "protocol": "stage_f27_pool_ratio_retention_v1",
  "status": "PASS"
}
```

`pilot_summary.json`：

```json
{
  "calibration": {
    "complete": 504,
    "shutdown_seconds": 0.9594554901123047,
    "status": "PASS",
    "total": 504,
    "unknown_timing": false,
    "wall_seconds": 1116.2998275756836
  },
  "evaluation_estimates": [
    10418.79839070638,
    11577.80114278337,
    14896.900481
  ],
  "pilot_cycle_seconds": 440.0210229877266,
  "seed_hash": "BEF4B759125DD646B0D33D5A2C7A4A3513938836093E54CFED12FCA0AEF9FC08",
  "source_hash": "5233CCE4E09472266040847873E3DAD833EF0F95B3DD515C78CFF63F8CD8D142",
  "status": "PASS",
  "waves": [
    {
      "acks": {
        "s0P10": [
          {
            "added_samples": 2048,
            "checkpoint_seconds": 0.08913620002567768,
            "deadline_at": 1791304839.9627979,
            "dispatched_at": 1791303939.9627979,
            "reconstructed": false,
            "role_samples": 177,
            "rollout_seconds": 30.80094079999253,
            "sha256": "5BE2A009B028392DC69518A17DC741B9774FD86CB6B457518DCE21DE02555658",
            "task_id": "train/PILOT/s0P10/000002048",
            "update_count": 1,
            "update_seconds": 1.7144384999992326,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 4096,
            "checkpoint_seconds": 0.1140719999675639,
            "deadline_at": 1791304872.744722,
            "dispatched_at": 1791303972.744722,
            "reconstructed": false,
            "role_samples": 324,
            "rollout_seconds": 17.972731099987868,
            "sha256": "A5144440CC06EC923286DAA34110136F8C9610190532A0BE77885095BB1D7B7F",
            "task_id": "train/PILOT/s0P10/000004096",
            "update_count": 2,
            "update_seconds": 1.656790099979844,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 6144,
            "checkpoint_seconds": 0.11048240005038679,
            "deadline_at": 1791304892.7103522,
            "dispatched_at": 1791303992.7103522,
            "reconstructed": false,
            "role_samples": 201,
            "rollout_seconds": 16.83300840004813,
            "sha256": "586EBC692DDAA062CBBA563735D4944E27E67880A4806C00D945C6568A112891",
            "task_id": "train/PILOT/s0P10/000006144",
            "update_count": 3,
            "update_seconds": 1.6212253000121564,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 8192,
            "checkpoint_seconds": 0.10796759999357164,
            "deadline_at": 1791304911.517511,
            "dispatched_at": 1791304011.517511,
            "reconstructed": false,
            "role_samples": 202,
            "rollout_seconds": 18.937681999988854,
            "sha256": "7A72C977967066603BABED9BA2C320BD80537FA4161FEFC5F89060BD26A9EB06",
            "task_id": "train/PILOT/s0P10/000008192",
            "update_count": 4,
            "update_seconds": 1.6187673999811523,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 10240,
            "checkpoint_seconds": 0.10508479998679832,
            "deadline_at": 1791304932.416387,
            "dispatched_at": 1791304032.416387,
            "reconstructed": false,
            "role_samples": 195,
            "rollout_seconds": 20.29719470004784,
            "sha256": "C4872F4DA49C28E06F82DAFE0D3E623CE268AD0F97C48C42B5A4A4BFAF33B2A3",
            "task_id": "train/PILOT/s0P10/000010240",
            "update_count": 5,
            "update_seconds": 1.7358678999589756,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 12288,
            "checkpoint_seconds": 0.1079854000126943,
            "deadline_at": 1791304954.800979,
            "dispatched_at": 1791304054.800979,
            "reconstructed": false,
            "role_samples": 169,
            "rollout_seconds": 27.744551000010688,
            "sha256": "6943B0657CAB29117D4C5004F6B79A124B699E4A2104535AB8D6EC76BF3C05A7",
            "task_id": "train/PILOT/s0P10/000012288",
            "update_count": 6,
            "update_seconds": 1.5968270000303164,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 14336,
            "checkpoint_seconds": 0.1075375999789685,
            "deadline_at": 1791304984.4832807,
            "dispatched_at": 1791304084.4832807,
            "reconstructed": false,
            "role_samples": 184,
            "rollout_seconds": 34.298064499977045,
            "sha256": "3721269CDFBF35F141A200BB38175839F3D86B8FEEFDB4D2D0EBFDA19AD8F1BC",
            "task_id": "train/PILOT/s0P10/000014336",
            "update_count": 7,
            "update_seconds": 1.6595322999637574,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 16384,
            "checkpoint_seconds": 0.09565319999819621,
            "deadline_at": 1791305020.7873378,
            "dispatched_at": 1791304120.7873378,
            "reconstructed": false,
            "role_samples": 311,
            "rollout_seconds": 19.668537600024138,
            "sha256": "64434ECB344405BDD21B3D743DA8C1EA7CFBFB0D1A1BD00165C2BC8D81E983AB",
            "task_id": "train/PILOT/s0P10/000016384",
            "update_count": 8,
            "update_seconds": 1.457373799989,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          }
        ],
        "s0P20": [
          {
            "added_samples": 2048,
            "checkpoint_seconds": 0.0949657000019215,
            "deadline_at": 1791304839.9503157,
            "dispatched_at": 1791303939.9503157,
            "reconstructed": false,
            "role_samples": 177,
            "rollout_seconds": 30.2070429000305,
            "sha256": "7D9436C76F37F51FF3C7331F61151FB50D10A7E0ABAF1FCE0AA2021848FBF3E7",
            "task_id": "train/PILOT/s0P20/000002048",
            "update_count": 1,
            "update_seconds": 1.7052829000167549,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 4096,
            "checkpoint_seconds": 0.10513440001523122,
            "deadline_at": 1791304872.1364388,
            "dispatched_at": 1791303972.1364388,
            "reconstructed": false,
            "role_samples": 324,
            "rollout_seconds": 17.85485930001596,
            "sha256": "81E2B854B879B5C773BAF43447A3DE3086D4E90BFE2CFF022F02EC825338EF2E",
            "task_id": "train/PILOT/s0P20/000004096",
            "update_count": 2,
            "update_seconds": 1.640513300022576,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 6144,
            "checkpoint_seconds": 0.12090370000805706,
            "deadline_at": 1791304891.9615936,
            "dispatched_at": 1791303991.9615936,
            "reconstructed": false,
            "role_samples": 214,
            "rollout_seconds": 17.692780899989884,
            "sha256": "827690DCD2A990CC106011E6B94E9CCC1B8B632BCA6697FE524AFF4E038CF076",
            "task_id": "train/PILOT/s0P20/000006144",
            "update_count": 3,
            "update_seconds": 1.6386273999814875,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 8192,
            "checkpoint_seconds": 0.11564580001868308,
            "deadline_at": 1791304911.6650476,
            "dispatched_at": 1791304011.6650476,
            "reconstructed": false,
            "role_samples": 185,
            "rollout_seconds": 17.722034500038717,
            "sha256": "A2E11276033E07701EB0BDFB1B4DE7F5CB7DC8AB2B5420258E824576E1681B60",
            "task_id": "train/PILOT/s0P20/000008192",
            "update_count": 4,
            "update_seconds": 1.5374090999830514,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 10240,
            "checkpoint_seconds": 0.11911430000327528,
            "deadline_at": 1791304931.2858956,
            "dispatched_at": 1791304031.2858956,
            "reconstructed": false,
            "role_samples": 206,
            "rollout_seconds": 19.828665099979844,
            "sha256": "BD34C5BE67D94C05DD5FF1FD690BDCE52A8FFA56F4CD0534C63F340C7FE451D8",
            "task_id": "train/PILOT/s0P20/000010240",
            "update_count": 5,
            "update_seconds": 1.6629237000015564,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 12288,
            "checkpoint_seconds": 0.11083019996294752,
            "deadline_at": 1791304953.146834,
            "dispatched_at": 1791304053.146834,
            "reconstructed": false,
            "role_samples": 193,
            "rollout_seconds": 30.929020299983677,
            "sha256": "203F82EF903373E39C4397691C48AD769D2A4ACB1CB4F353411D36A43B00B272",
            "task_id": "train/PILOT/s0P20/000012288",
            "update_count": 6,
            "update_seconds": 1.654078199993819,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 14336,
            "checkpoint_seconds": 0.10826639999868348,
            "deadline_at": 1791304986.0845685,
            "dispatched_at": 1791304086.0845685,
            "reconstructed": false,
            "role_samples": 160,
            "rollout_seconds": 29.42740559997037,
            "sha256": "85D8D4C02D78E6EECBCAA9F08577E3FC23AF19A9AAF7C2D1D3B011FDC1CA7346",
            "task_id": "train/PILOT/s0P20/000014336",
            "update_count": 7,
            "update_seconds": 1.5485640999977477,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 16384,
            "checkpoint_seconds": 0.10721750004449859,
            "deadline_at": 1791305017.400513,
            "dispatched_at": 1791304117.400513,
            "reconstructed": false,
            "role_samples": 280,
            "rollout_seconds": 20.353869699989446,
            "sha256": "5DDE3591A30B4193CD7B228A2B5869692E8BFC19F75A91FED5257252AC8BAC9C",
            "task_id": "train/PILOT/s0P20/000016384",
            "update_count": 8,
            "update_seconds": 1.5408534000162035,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          }
        ],
        "s1P10": [
          {
            "added_samples": 2048,
            "checkpoint_seconds": 0.09288079995894805,
            "deadline_at": 1791304839.9867928,
            "dispatched_at": 1791303939.9867928,
            "reconstructed": false,
            "role_samples": 169,
            "rollout_seconds": 29.271140399971046,
            "sha256": "1114C82EE7C156075A7D6B3F0FA42E8B0683EB152826CD9E44CE9209EFCAD10C",
            "task_id": "train/PILOT/s1P10/000002048",
            "update_count": 1,
            "update_seconds": 1.6549297000165097,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 4096,
            "checkpoint_seconds": 0.10541050002211705,
            "deadline_at": 1791304871.2173653,
            "dispatched_at": 1791303971.2173653,
            "reconstructed": false,
            "role_samples": 292,
            "rollout_seconds": 19.359728000010364,
            "sha256": "E0B343A34271AC0D3644A65EA32EC3081EEFB24CC09FAF65CAA1C3A1634AE347",
            "task_id": "train/PILOT/s1P10/000004096",
            "update_count": 2,
            "update_seconds": 1.6799879999598488,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 6144,
            "checkpoint_seconds": 0.10379129997454584,
            "deadline_at": 1791304892.5838494,
            "dispatched_at": 1791303992.5838494,
            "reconstructed": false,
            "role_samples": 208,
            "rollout_seconds": 18.349701500032097,
            "sha256": "41C26A931CB30B8FDFECFF168B88DCB1C4CC36B6C7780A02B07950E877F725E5",
            "task_id": "train/PILOT/s1P10/000006144",
            "update_count": 3,
            "update_seconds": 1.6321753999800421,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 8192,
            "checkpoint_seconds": 0.10333700000774115,
            "deadline_at": 1791304912.8964522,
            "dispatched_at": 1791304012.8964522,
            "reconstructed": false,
            "role_samples": 191,
            "rollout_seconds": 18.258305999974255,
            "sha256": "FE57B1BA011E509D9C26BF26B31A5D78FBA4DAE6F3649D68CAE943115D2FB10B",
            "task_id": "train/PILOT/s1P10/000008192",
            "update_count": 4,
            "update_seconds": 1.6852563000284135,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 10240,
            "checkpoint_seconds": 0.1056070999475196,
            "deadline_at": 1791304933.1755016,
            "dispatched_at": 1791304033.1755016,
            "reconstructed": false,
            "role_samples": 198,
            "rollout_seconds": 19.12967709999066,
            "sha256": "F2B6A336B5A3D68118B8C8892E2D05D6CC0C33ACC57008863820665FA6BDAE84",
            "task_id": "train/PILOT/s1P10/000010240",
            "update_count": 5,
            "update_seconds": 1.7655838000355288,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 12288,
            "checkpoint_seconds": 0.10718059999635443,
            "deadline_at": 1791304954.4076793,
            "dispatched_at": 1791304054.4076793,
            "reconstructed": false,
            "role_samples": 193,
            "rollout_seconds": 31.338735900004394,
            "sha256": "D9C0B95C6C8A2F126B477D87AF0895B9ED7B8E3ECD39F41EA5B658D68A9F7C54",
            "task_id": "train/PILOT/s1P10/000012288",
            "update_count": 6,
            "update_seconds": 1.7008632000070065,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 14336,
            "checkpoint_seconds": 0.10423439997248352,
            "deadline_at": 1791304987.7858517,
            "dispatched_at": 1791304087.7858517,
            "reconstructed": false,
            "role_samples": 178,
            "rollout_seconds": 30.245654300029855,
            "sha256": "4EF3A4C385710C3826BC52F5DEBD1FC4339788ED2C0D12622D93FC80E0E09641",
            "task_id": "train/PILOT/s1P10/000014336",
            "update_count": 7,
            "update_seconds": 1.631763499986846,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 16384,
            "checkpoint_seconds": 0.11029869999038056,
            "deadline_at": 1791305020.0065174,
            "dispatched_at": 1791304120.0065174,
            "reconstructed": false,
            "role_samples": 317,
            "rollout_seconds": 18.81135269999504,
            "sha256": "5A79DB7A352FBC110F3AAE272220EC8CC04B65D7097C13F0783F70BB70CFB48C",
            "task_id": "train/PILOT/s1P10/000016384",
            "update_count": 8,
            "update_seconds": 1.56695349997608,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          }
        ],
        "s1P20": [
          {
            "added_samples": 2048,
            "checkpoint_seconds": 0.09288289997493848,
            "deadline_at": 1791304839.975101,
            "dispatched_at": 1791303939.975101,
            "reconstructed": false,
            "role_samples": 169,
            "rollout_seconds": 29.244972799962852,
            "sha256": "2A1E402A7EE17A09C914A2D35F7181DFF7694C66FFACC652770A1F0738645B82",
            "task_id": "train/PILOT/s1P20/000002048",
            "update_count": 1,
            "update_seconds": 1.6602177000022493,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 4096,
            "checkpoint_seconds": 0.09885669994400814,
            "deadline_at": 1791304871.1543655,
            "dispatched_at": 1791303971.1543655,
            "reconstructed": false,
            "role_samples": 292,
            "rollout_seconds": 19.346425499999896,
            "sha256": "33F2936770BDD6A5D1CF3BA35C81A2CFE2A8BF3BC75371305AC61195846CCF00",
            "task_id": "train/PILOT/s1P20/000004096",
            "update_count": 2,
            "update_seconds": 1.6476020999834873,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 6144,
            "checkpoint_seconds": 0.10279440000886098,
            "deadline_at": 1791304892.4819868,
            "dispatched_at": 1791303992.4819868,
            "reconstructed": false,
            "role_samples": 220,
            "rollout_seconds": 18.75179329997627,
            "sha256": "65E87AF8FE48D1F5395064F505F7DC9D99186CFBCBC6D41C10A3C2BB9F8C4716",
            "task_id": "train/PILOT/s1P20/000006144",
            "update_count": 3,
            "update_seconds": 1.6579357999726199,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 8192,
            "checkpoint_seconds": 0.10661890002666041,
            "deadline_at": 1791304913.2229805,
            "dispatched_at": 1791304013.2229805,
            "reconstructed": false,
            "role_samples": 184,
            "rollout_seconds": 17.489398000005167,
            "sha256": "207C5264BAF7E84025EF7B865904F8CD2AB78FB511B2F8928C5900FA2FC6CCAE",
            "task_id": "train/PILOT/s1P20/000008192",
            "update_count": 4,
            "update_seconds": 1.6640006999950856,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 10240,
            "checkpoint_seconds": 0.11207989999093115,
            "deadline_at": 1791304932.723958,
            "dispatched_at": 1791304032.723958,
            "reconstructed": false,
            "role_samples": 196,
            "rollout_seconds": 19.127262599999085,
            "sha256": "B6D3A8468C02AAB144D88F2AADA8F3446B8205F2AF5FF8A9466B92D7543FF058",
            "task_id": "train/PILOT/s1P20/000010240",
            "update_count": 5,
            "update_seconds": 1.696910900005605,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 12288,
            "checkpoint_seconds": 0.10536529996898025,
            "deadline_at": 1791304953.8914037,
            "dispatched_at": 1791304053.8914037,
            "reconstructed": false,
            "role_samples": 189,
            "rollout_seconds": 31.02509569999529,
            "sha256": "41864D625A7C83A6A6E47283C5D3FDF17566A5BCB33B781D8F35E01D55CE2183",
            "task_id": "train/PILOT/s1P20/000012288",
            "update_count": 6,
            "update_seconds": 1.6379102000501007,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 14336,
            "checkpoint_seconds": 0.10716400004457682,
            "deadline_at": 1791304986.9032335,
            "dispatched_at": 1791304086.9032335,
            "reconstructed": false,
            "role_samples": 178,
            "rollout_seconds": 30.073893300024793,
            "sha256": "F47408A850F5FF2D8365F7018A8AD0AD4645FA580CB798EA005477581DA6A478",
            "task_id": "train/PILOT/s1P20/000014336",
            "update_count": 7,
            "update_seconds": 1.5708922000485472,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 16384,
            "checkpoint_seconds": 0.10245459998259321,
            "deadline_at": 1791305018.8958225,
            "dispatched_at": 1791304118.8958225,
            "reconstructed": false,
            "role_samples": 282,
            "rollout_seconds": 19.64153459999943,
            "sha256": "8C255589F7A2195982378649A63D27C81B9D90C0B38AB905E47A8589AA606787",
            "task_id": "train/PILOT/s1P20/000016384",
            "update_count": 8,
            "update_seconds": 1.5873140000039712,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          }
        ]
      },
      "activity_intervals": [
        {
          "ended_at": 1791304143.165441,
          "started_at": 1791303934.9228745
        }
      ],
      "cursors": {
        "s0P10": 16384,
        "s0P20": 16384,
        "s1P10": 16384,
        "s1P20": 16384
      },
      "ended_at": 1791304143.1879232,
      "load_seconds": 14.585766199976206,
      "run_ids": [
        "s0P20",
        "s0P10",
        "s1P20",
        "s1P10"
      ],
      "started_at": 1791303934.9228733,
      "status": "PASS",
      "unknown_activity_seconds": false,
      "unknown_checkpoint_seconds": false,
      "until_samples": 16384,
      "wall_seconds": 208.24256658554077
    },
    {
      "acks": {
        "s2P10": [
          {
            "added_samples": 2048,
            "checkpoint_seconds": 0.08304190001217648,
            "deadline_at": 1791305050.1681728,
            "dispatched_at": 1791304150.1681728,
            "reconstructed": false,
            "role_samples": 171,
            "rollout_seconds": 28.345204399956856,
            "sha256": "98F58A257F4D5E6BA27EB7A3E4E08DF60BE91D1D5D1C4A0A391D1F4F5D62A9AB",
            "task_id": "train/PILOT/s2P10/000002048",
            "update_count": 1,
            "update_seconds": 1.5350488999974914,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 4096,
            "checkpoint_seconds": 0.09336869994876906,
            "deadline_at": 1791305080.2943885,
            "dispatched_at": 1791304180.2943885,
            "reconstructed": false,
            "role_samples": 317,
            "rollout_seconds": 16.233779500005767,
            "sha256": "1D9B5A3E9185EB79DF44B3B8E1F6BAE59C022A1EF2EA90CB6D2C5E773D763B9C",
            "task_id": "train/PILOT/s2P10/000004096",
            "update_count": 2,
            "update_seconds": 1.5259205999900587,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 6144,
            "checkpoint_seconds": 0.09453450003638864,
            "deadline_at": 1791305098.3578424,
            "dispatched_at": 1791304198.3578424,
            "reconstructed": false,
            "role_samples": 211,
            "rollout_seconds": 16.065707899979316,
            "sha256": "348FFA4A7C61E50313AC20F24D87A0760C66B8850B23BA520B721C326F072B01",
            "task_id": "train/PILOT/s2P10/000006144",
            "update_count": 3,
            "update_seconds": 1.4821778999757953,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 8192,
            "checkpoint_seconds": 0.09995970001909882,
            "deadline_at": 1791305116.2266724,
            "dispatched_at": 1791304216.2266724,
            "reconstructed": false,
            "role_samples": 198,
            "rollout_seconds": 17.817325400013942,
            "sha256": "6BED7B76371BA6471BDFD91B3FAD7AF13ED01033DCF8DC1D519C52EBF03E71AF",
            "task_id": "train/PILOT/s2P10/000008192",
            "update_count": 4,
            "update_seconds": 1.4708785000257194,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 10240,
            "checkpoint_seconds": 0.10037000000011176,
            "deadline_at": 1791305135.8206823,
            "dispatched_at": 1791304235.8206823,
            "reconstructed": false,
            "role_samples": 196,
            "rollout_seconds": 18.81383110000752,
            "sha256": "1B27DBF278C1904872871C4C6782D4E4EB423700C873FFC043BC8AFF16FA4AC5",
            "task_id": "train/PILOT/s2P10/000010240",
            "update_count": 5,
            "update_seconds": 1.4580396000528708,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 12288,
            "checkpoint_seconds": 0.10484560002805665,
            "deadline_at": 1791305156.4129596,
            "dispatched_at": 1791304256.4129596,
            "reconstructed": false,
            "role_samples": 177,
            "rollout_seconds": 26.763000800041482,
            "sha256": "B1245D404C7F0771B087E59C77DEF9F142BA3CDAB4BBB8F80369AD92E8D3D307",
            "task_id": "train/PILOT/s2P10/000012288",
            "update_count": 6,
            "update_seconds": 1.4791076999972574,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 14336,
            "checkpoint_seconds": 0.10020670003723353,
            "deadline_at": 1791305184.9732354,
            "dispatched_at": 1791304284.9732354,
            "reconstructed": false,
            "role_samples": 187,
            "rollout_seconds": 31.92043229995761,
            "sha256": "217ED2931646AE47E2E3A7DF4720C8B3531ED8F704A408D8C082CF52A8188C9B",
            "task_id": "train/PILOT/s2P10/000014336",
            "update_count": 7,
            "update_seconds": 1.5291490000090562,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 16384,
            "checkpoint_seconds": 0.10386609996203333,
            "deadline_at": 1791305218.7504013,
            "dispatched_at": 1791304318.7504013,
            "reconstructed": false,
            "role_samples": 306,
            "rollout_seconds": 18.25539970002137,
            "sha256": "AD24880BF4F5604A33F096340A16F074109B7EB02042A810E5BA05F26C7A744A",
            "task_id": "train/PILOT/s2P10/000016384",
            "update_count": 8,
            "update_seconds": 1.504314899968449,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          }
        ],
        "s2P20": [
          {
            "added_samples": 2048,
            "checkpoint_seconds": 0.08556350000435486,
            "deadline_at": 1791305050.156657,
            "dispatched_at": 1791304150.156657,
            "reconstructed": false,
            "role_samples": 171,
            "rollout_seconds": 27.75164530001348,
            "sha256": "0E3061E43A93C781D22CC54852EE78C5F2279596B71B39C8839783FD0E457B26",
            "task_id": "train/PILOT/s2P20/000002048",
            "update_count": 1,
            "update_seconds": 1.479446100012865,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 4096,
            "checkpoint_seconds": 0.09411240002373233,
            "deadline_at": 1791305079.6480722,
            "dispatched_at": 1791304179.6480722,
            "reconstructed": false,
            "role_samples": 317,
            "rollout_seconds": 16.24491120001767,
            "sha256": "BAB1BA9A1E3E35F641B926E159EC516FC03BE38DFE9D07505B0A3923C0C35FF7",
            "task_id": "train/PILOT/s2P20/000004096",
            "update_count": 2,
            "update_seconds": 1.4579038000083528,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 6144,
            "checkpoint_seconds": 0.09637399995699525,
            "deadline_at": 1791305097.6462774,
            "dispatched_at": 1791304197.6462774,
            "reconstructed": false,
            "role_samples": 221,
            "rollout_seconds": 16.43396940000821,
            "sha256": "1A2989AC88D170B12CF292C9F75C65907E1BC73D28D923E905915181C36F7411",
            "task_id": "train/PILOT/s2P20/000006144",
            "update_count": 3,
            "update_seconds": 1.4618666999740526,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 8192,
            "checkpoint_seconds": 0.10134930000640452,
            "deadline_at": 1791305115.8422582,
            "dispatched_at": 1791304215.8422582,
            "reconstructed": false,
            "role_samples": 188,
            "rollout_seconds": 17.00783409998985,
            "sha256": "8D97337E97935991B94B1EC62BE6251C10D0904383ED9DAEF8DF00ABC4B438B3",
            "task_id": "train/PILOT/s2P20/000008192",
            "update_count": 4,
            "update_seconds": 1.4633490999694914,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 10240,
            "checkpoint_seconds": 0.09864320000633597,
            "deadline_at": 1791305134.6382887,
            "dispatched_at": 1791304234.6382887,
            "reconstructed": false,
            "role_samples": 204,
            "rollout_seconds": 17.924398600007407,
            "sha256": "E55F82887E7B0D2B610623C819C4ECE5FB0AD01A072D5E77AE2DF66737B726C7",
            "task_id": "train/PILOT/s2P20/000010240",
            "update_count": 5,
            "update_seconds": 1.4523495000321418,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 12288,
            "checkpoint_seconds": 0.10068390000378713,
            "deadline_at": 1791305154.3260522,
            "dispatched_at": 1791304254.3260522,
            "reconstructed": false,
            "role_samples": 199,
            "rollout_seconds": 29.49998629995389,
            "sha256": "989DCE942CD0394C38DC7B1000423F8662DADDBDA6B4A684302D3F9C146DC9B2",
            "task_id": "train/PILOT/s2P20/000012288",
            "update_count": 6,
            "update_seconds": 1.5302814999595284,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 14336,
            "checkpoint_seconds": 0.1025971999624744,
            "deadline_at": 1791305185.6647627,
            "dispatched_at": 1791304285.6647627,
            "reconstructed": false,
            "role_samples": 179,
            "rollout_seconds": 29.66354360000696,
            "sha256": "082F949D1196F8BE210737A7E5977B194510794147CAC245CA65593AE2C81425",
            "task_id": "train/PILOT/s2P20/000014336",
            "update_count": 7,
            "update_seconds": 1.4685447000083514,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          },
          {
            "added_samples": 16384,
            "checkpoint_seconds": 0.09716240002308041,
            "deadline_at": 1791305217.1340222,
            "dispatched_at": 1791304317.1340222,
            "reconstructed": false,
            "role_samples": 181,
            "rollout_seconds": 20.371427899983246,
            "sha256": "120805C71CDC8E5BAA4D5DA030DDCDDC83C348A15DCCBA6152DD70227D04631D",
            "task_id": "train/PILOT/s2P20/000016384",
            "update_count": 8,
            "update_seconds": 1.55115489999298,
            "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
            "window_id": "0002"
          }
        ]
      },
      "activity_intervals": [
        {
          "ended_at": 1791304339.8433232,
          "started_at": 1791304145.5442836
        }
      ],
      "cursors": {
        "s2P10": 16384,
        "s2P20": 16384
      },
      "ended_at": 1791304339.8616836,
      "load_seconds": 6.590626399964094,
      "run_ids": [
        "s2P20",
        "s2P10"
      ],
      "started_at": 1791304145.544283,
      "status": "PASS",
      "unknown_activity_seconds": false,
      "unknown_checkpoint_seconds": false,
      "until_samples": 16384,
      "wall_seconds": 194.29903960227966
    }
  ]
}
```

`windows/0002/phase_schedule.json`：

```json
{
  "evaluation_dispatch_stop_at": 1791336071.9994018,
  "evaluation_finish_at": 1791336971.9994018,
  "g5_reserve_seconds": 4128.00059825182,
  "manifest_hash": "121765F20D8AE8E74F4310930B805D8A69A1F6551C6CF8D631967C031AC8BE6E",
  "validation_finish_at": 1791341100.0,
  "validation_g1_sha256": "25775F9700588395B5F31039CDA7B5477C88C58E629D573707281E32A2FABA5C",
  "window_hash": "98D560A12622953CE4AC7A080137034CAFA20B3355BC541B7A722FBAA64E9218",
  "window_id": "0002"
}
```

本窗口依据磁盘事实计算的缺失量：

```json
{
  "pilot_updates": 0,
  "formal_updates": 0,
  "calibration_shards": 0,
  "evaluation_shards": 0,
  "g1": false,
  "g5": false
}
```

保留的missing.json原始记录（如仍为旧窗口，则不代表本窗口当前数量）：

```json
{
  "evaluation": true,
  "g5": true,
  "pilot": true,
  "training": true
}
```

正式屏障：["segment_000065536.json", "segment_000131072.json"]

每阶段实际活动区间及波次墙钟：

`calibration_activity.json`：`{"intervals": [{"ended_at": 1791305457.7498493, "split": "CALIBRATION", "started_at": 1791304341.4500217}]}`

`evaluation_activity.json`：`{"intervals": [{"ended_at": 1791318981.7901533, "split": "EVALUATION", "started_at": 1791308653.4654267}]}`

`formal\wave_000065536_s0P20_s0P10_s1P20_s1P10.json`：`{"status": "PASS", "run_ids": ["s0P20", "s0P10", "s1P20", "s1P10"], "until_samples": 65536, "activity_intervals": [{"ended_at": 1791306331.67845, "started_at": 1791305480.1180096}], "wall_seconds": 851.5604405403137, "unknown_activity_seconds": false}`

`formal\wave_000065536_s2P20_s2P10.json`：`{"status": "PASS", "run_ids": ["s2P20", "s2P10"], "until_samples": 65536, "activity_intervals": [{"ended_at": 1791307074.7217803, "started_at": 1791306334.8885198}], "wall_seconds": 739.8332605361938, "unknown_activity_seconds": false}`

`formal\wave_000131072_s0P20_s0P10_s1P20_s1P10.json`：`{"status": "PASS", "run_ids": ["s0P20", "s0P10", "s1P20", "s1P10"], "until_samples": 131072, "activity_intervals": [{"ended_at": 1791307877.6653957, "started_at": 1791307079.6254215}], "wall_seconds": 798.0399742126465, "unknown_activity_seconds": false}`

`formal\wave_000131072_s2P20_s2P10.json`：`{"status": "PASS", "run_ids": ["s2P20", "s2P10"], "until_samples": 131072, "activity_intervals": [{"ended_at": 1791308639.5931609, "started_at": 1791307881.0202892}], "wall_seconds": 758.5728716850281, "unknown_activity_seconds": false}`

`pilot\wave_000016384_s0P20_s0P10_s1P20_s1P10.json`：`{"status": "PASS", "run_ids": ["s0P20", "s0P10", "s1P20", "s1P10"], "until_samples": 16384, "activity_intervals": [{"ended_at": 1791304143.165441, "started_at": 1791303934.9228745}], "wall_seconds": 208.24256658554077, "unknown_activity_seconds": false}`

`pilot\wave_000016384_s2P20_s2P10.json`：`{"status": "PASS", "run_ids": ["s2P20", "s2P10"], "until_samples": 16384, "activity_intervals": [{"ended_at": 1791304339.8433232, "started_at": 1791304145.5442836}], "wall_seconds": 194.29903960227966, "unknown_activity_seconds": false}`

实现、归档、Git等未独立测量的净耗时为null；并行worker累计秒数与总墙钟分开。

独立交付脚本在执行前修正了自检边界：正在运行的有界维护核验进程不被当成遗留生产进程；只排除PID、创建时间、所属监督器及实际父子关系均已核验的本次维护树，结束后交付凭证再检查全部登记进程退出。冻结执行源码、实验时钟和科学产物未修改。

本窗口第一轮全量pytest在416项通过后于旧F24共享临时文件竞态用例失败，耗时1233.11秒。原断言未输出实际子进程异常类型，不能补称具体异常；18次原样独立复现均出现真实FileNotFoundError发布碰撞。仅此旧用例的夹具改为串行准备、原屏障前释放锁再真实并发发布，保留旧写入函数和原断言。新增三次碰撞及缓存回归通过后，最终源码重新完整G1。早期未完整持久化的尝试源哈希为null，不补造凭证。

本窗口失败凭证索引：

- `failures\f731288957a048529d51708a004771bf.json` SHA `ACA900628711AC1B57290CA3669D6C484652CFB8C9DA17844001A64B033F9568`，ProtocolViolation，'se\nE        +  where False = all(<generator object test_old_shared_temporary_race_is_reproduced.<locals>.<genexpr> at 0x000001D62A79AE90>)\n\ntests\\training\\test_stage_f24_training.py:557: AssertionError\n=========================== short test summary info ===========================\nFAILED tests/training/test_stage_f24_training.py::test_old_shared_temporary_race_is_reproduced\n!!!!!!!!!!!!!!!!!!!!!!!!!! stopping after 1 failures !!!!!!!!!!!!!!!!!!!!!!!!!!\n1 failed, 416 passed in 1233.11s (0:20:33)\n'。

## 完整配对统计与门槛

只使用本轮24个新seed；三次训练重复与原始seed交叉重采样10,000次，统计seed27027。四座位先配对平均，父模型重复引用不增加独立训练重复。

主要问题的结果：P10相对P20在22个保留桌的平均排名改善为+0.016888 [-0.048295, +0.080019]。未达到改善至少0.10且区间下界大于0的预设门槛；区间跨过0，属于本轮证据不足，不能写成证明降低池比例无效。六POOL桌的相对差异同样需按其区间判断，点估计下降本身不等于已经证明明确退化。

### P10_minus_P20

22桌排名：+0.016888 [-0.048295, +0.080019]；六POOL排名：-0.145255 [-0.300347, +0.020255]；28桌宏平均：-0.017857 [-0.060268, +0.021329]。

逐重复22桌：[-0.017045454545454544, 0.07859848484848485, -0.010890151515151516]；逐重复POOL：[0.022569444444444444, -0.2934027777777778, -0.16493055555555555]。

|桌型|排名差与95%区间|第一组比例差与95%区间|
|---|---|---|
|D01|-0.194444 [-0.322917, -0.062500]|-0.142361 [-0.232639, -0.045139]|
|D02|-0.065972 [-0.246528, +0.093750]|-0.041667 [-0.180556, +0.093750]|
|D03|+0.024306 [-0.142361, +0.173611]|-0.003472 [-0.090278, +0.083333]|
|H01|-0.100694 [-0.482639, +0.333333]|-0.027778 [-0.208333, +0.156250]|
|H02|-0.302083 [-0.618056, +0.052083]|-0.152778 [-0.281250, -0.024306]|
|H03|-0.232639 [-0.659722, +0.197917]|-0.086806 [-0.250000, +0.069444]|
|M10_S_NEW_QB_HHE|+0.031250 [-0.138889, +0.204861]|+0.034722 [-0.062500, +0.135417]|
|M11_S_OLD_SLD_HHE|+0.065972 [-0.187500, +0.322917]|+0.027778 [-0.131944, +0.197917]|
|M12_S_NEW_SLD_HHE|+0.006944 [-0.156250, +0.163194]|+0.020833 [-0.076389, +0.121528]|
|M13_EXPERT_TRIPLE|+0.031250 [-0.093750, +0.152778]|+0.003472 [-0.086806, +0.093750]|
|M1_RRR|+0.003472 [-0.013889, +0.020833]|+0.003472 [-0.013889, +0.020833]|
|M2_SSS|+0.215278 [-0.145833, +0.593750]|+0.093750 [-0.017361, +0.204861]|
|M3_D0_3|-0.062500 [-0.152778, +0.020833]|-0.052083 [-0.131944, +0.020833]|
|M4_ABC|+0.003472 [+0.000000, +0.020833]|+0.003472 [+0.000000, +0.020833]|
|M5_S_OLD_D0_A|+0.041667 [-0.114583, +0.232639]|+0.041667 [-0.107639, +0.197917]|
|M6_S_NEW_D0_A|+0.104167 [-0.111111, +0.315972]|+0.062500 [-0.072917, +0.184028]|
|M7_S_OLD_SLD_QB|-0.093750 [-0.364583, +0.152778]|-0.017361 [-0.145833, +0.107639]|
|M8_S_NEW_SLD_QB|-0.006944 [-0.243056, +0.222222]|+0.034722 [-0.114583, +0.170139]|
|M9_S_OLD_QB_HHE|+0.079861 [-0.069444, +0.229253]|+0.055556 [-0.055556, +0.166667]|
|X01|-0.062500 [-0.520833, +0.291667]|-0.041667 [-0.364583, +0.190972]|
|X02|+0.013889 [-0.125000, +0.159722]|-0.010417 [-0.107639, +0.090278]|
|X03|+0.156250 [-0.010417, +0.364583]|+0.111111 [-0.010417, +0.246528]|
|X04|-0.069444 [-0.302083, +0.145833]|-0.059028 [-0.239583, +0.114583]|
|X05|+0.027778 [-0.250000, +0.291667]|+0.059028 [-0.145833, +0.246528]|
|X06|-0.048611 [-0.218750, +0.125000]|-0.027778 [-0.135417, +0.072917]|
|X07|+0.079861 [-0.079861, +0.229167]|+0.069444 [-0.041667, +0.166667]|
|X08|-0.142361 [-0.295139, +0.031250]|-0.083333 [-0.166667, +0.003472]|
|X09|-0.003472 [-0.111111, +0.107639]|-0.010417 [-0.093750, +0.069444]|

### P10_minus_PARENT

22桌排名：-0.002367 [-0.054455, +0.051298]；六POOL排名：+0.671875 [+0.545139, +0.807292]；28桌宏平均：+0.142113 [+0.105903, +0.177827]。

逐重复22桌：[-0.0023674242424242425, 0.03551136363636364, -0.04024621212121212]；逐重复POOL：[0.6597222222222222, 0.5677083333333334, 0.7881944444444444]。

|桌型|排名差与95%区间|第一组比例差与95%区间|
|---|---|---|
|D01|+0.208333 [+0.059028, +0.361111]|+0.222222 [+0.114583, +0.329861]|
|D02|+0.826389 [+0.583333, +1.038194]|+0.500000 [+0.347222, +0.628472]|
|D03|+1.211806 [+1.072917, +1.333333]|+0.562500 [+0.472222, +0.635417]|
|H01|+0.277778 [-0.024306, +0.576389]|+0.131944 [-0.017361, +0.274306]|
|H02|+0.781250 [+0.520833, +1.034722]|+0.381944 [+0.284722, +0.472222]|
|H03|+0.725694 [+0.277778, +1.187500]|+0.322917 [+0.152778, +0.500000]|
|M10_S_NEW_QB_HHE|+0.180556 [-0.020833, +0.381944]|+0.104167 [-0.017361, +0.232639]|
|M11_S_OLD_SLD_HHE|+0.059028 [-0.076389, +0.208333]|+0.020833 [-0.062500, +0.104167]|
|M12_S_NEW_SLD_HHE|+0.128472 [-0.076389, +0.364583]|+0.065972 [-0.062500, +0.208333]|
|M13_EXPERT_TRIPLE|-0.079861 [-0.190972, +0.027778]|-0.062500 [-0.138889, +0.013889]|
|M1_RRR|-0.003472 [-0.020833, +0.000000]|-0.003472 [-0.020833, +0.000000]|
|M2_SSS|+0.041667 [-0.229167, +0.312587]|+0.069444 [-0.031250, +0.163194]|
|M3_D0_3|-0.045139 [-0.135417, +0.041667]|-0.041667 [-0.118056, +0.027778]|
|M4_ABC|+0.010417 [+0.000000, +0.031250]|+0.010417 [+0.000000, +0.031250]|
|M5_S_OLD_D0_A|+0.121528 [-0.072917, +0.329861]|+0.107639 [-0.052083, +0.281250]|
|M6_S_NEW_D0_A|+0.128472 [-0.031250, +0.288194]|+0.138889 [+0.020833, +0.256944]|
|M7_S_OLD_SLD_QB|+0.145833 [-0.086806, +0.378472]|+0.128472 [+0.027778, +0.232639]|
|M8_S_NEW_SLD_QB|-0.093750 [-0.256944, +0.083333]|+0.020833 [-0.093750, +0.135417]|
|M9_S_OLD_QB_HHE|+0.208333 [+0.013889, +0.437500]|+0.072917 [-0.038194, +0.197917]|
|X01|-0.381944 [-0.569444, -0.222222]|-0.267361 [-0.395833, -0.163194]|
|X02|-0.013889 [-0.107639, +0.090278]|-0.006944 [-0.090278, +0.079861]|
|X03|+0.072917 [-0.093750, +0.232639]|+0.083333 [-0.041667, +0.204861]|
|X04|-0.149306 [-0.298611, -0.027778]|-0.086806 [-0.197917, +0.013889]|
|X05|-0.027778 [-0.156250, +0.104167]|+0.013889 [-0.079861, +0.107639]|
|X06|-0.069444 [-0.208333, +0.093750]|-0.052083 [-0.159722, +0.062500]|
|X07|-0.062500 [-0.177083, +0.041667]|-0.038194 [-0.104167, +0.031250]|
|X08|-0.250000 [-0.368056, -0.135417]|-0.180556 [-0.267361, -0.097222]|
|X09|+0.027778 [-0.093750, +0.156250]|+0.031250 [-0.072917, +0.128472]|

### P20_minus_PARENT

22桌排名：-0.019255 [-0.064556, +0.032197]；六POOL排名：+0.817130 [+0.637153, +0.975694]；28桌宏平均：+0.159970 [+0.119916, +0.202381]。

逐重复22桌：[0.014678030303030304, -0.043087121212121215, -0.029356060606060608]；逐重复POOL：[0.6371527777777778, 0.8611111111111112, 0.953125]。

|桌型|排名差与95%区间|第一组比例差与95%区间|
|---|---|---|
|D01|+0.402778 [+0.288194, +0.524306]|+0.364583 [+0.281250, +0.454861]|
|D02|+0.892361 [+0.708333, +1.072917]|+0.541667 [+0.434028, +0.638889]|
|D03|+1.187500 [+1.065972, +1.302083]|+0.565972 [+0.489583, +0.635417]|
|H01|+0.378472 [-0.055556, +0.760417]|+0.159722 [-0.020833, +0.329861]|
|H02|+1.083333 [+0.722135, +1.392361]|+0.534722 [+0.413194, +0.659722]|
|H03|+0.958333 [+0.489583, +1.388976]|+0.409722 [+0.250000, +0.562500]|
|M10_S_NEW_QB_HHE|+0.149306 [-0.069444, +0.354167]|+0.069444 [-0.062500, +0.194444]|
|M11_S_OLD_SLD_HHE|-0.006944 [-0.208333, +0.197917]|-0.006944 [-0.145833, +0.125000]|
|M12_S_NEW_SLD_HHE|+0.121528 [-0.093750, +0.364583]|+0.045139 [-0.072917, +0.173611]|
|M13_EXPERT_TRIPLE|-0.111111 [-0.229167, +0.013889]|-0.065972 [-0.145833, +0.024306]|
|M1_RRR|-0.006944 [-0.024306, +0.000000]|-0.006944 [-0.024306, +0.000000]|
|M2_SSS|-0.173611 [-0.461806, +0.083333]|-0.024306 [-0.135503, +0.083333]|
|M3_D0_3|+0.017361 [-0.062500, +0.100694]|+0.010417 [-0.062500, +0.083333]|
|M4_ABC|+0.006944 [-0.013889, +0.031250]|+0.006944 [-0.013889, +0.031250]|
|M5_S_OLD_D0_A|+0.079861 [-0.083333, +0.243056]|+0.065972 [-0.065972, +0.190972]|
|M6_S_NEW_D0_A|+0.024306 [-0.121528, +0.177083]|+0.076389 [-0.010417, +0.166667]|
|M7_S_OLD_SLD_QB|+0.239583 [+0.072917, +0.420139]|+0.145833 [+0.045052, +0.250000]|
|M8_S_NEW_SLD_QB|-0.086806 [-0.250000, +0.086806]|-0.013889 [-0.114583, +0.104167]|
|M9_S_OLD_QB_HHE|+0.128472 [-0.097222, +0.361111]|+0.017361 [-0.121528, +0.142448]|
|X01|-0.319444 [-0.625000, +0.031250]|-0.225694 [-0.416667, -0.010417]|
|X02|-0.027778 [-0.145833, +0.086806]|+0.003472 [-0.072917, +0.076389]|
|X03|-0.083333 [-0.250000, +0.083333]|-0.027778 [-0.131944, +0.083333]|
|X04|-0.079861 [-0.267361, +0.104167]|-0.027778 [-0.197917, +0.125000]|
|X05|-0.055556 [-0.298611, +0.211806]|-0.045139 [-0.208333, +0.138889]|
|X06|-0.020833 [-0.184028, +0.138889]|-0.024306 [-0.128472, +0.090278]|
|X07|-0.142361 [-0.260417, -0.017361]|-0.107639 [-0.194444, -0.010417]|
|X08|-0.107639 [-0.263889, +0.034722]|-0.097222 [-0.208333, +0.013889]|
|X09|+0.031250 [-0.086806, +0.152778]|+0.041667 [-0.052083, +0.131944]|

全部固定条件：

```json
{
  "22桌改善至少0.10且下界>0": false,
  "重复至少两个正、全部>=-0.10": false,
  "POOL相对父代改善至少0.10且下界>0": true,
  "POOL相对P20下界>=-0.10": false,
  "五控制桌及X01逐桌保留": false,
  "28桌点估计均>=-0.10": false,
  "28桌宏平均下界>=0": true,
  "课程、训练、完整评测、G5": true
}
```

### 七模型28桌绝对表现

|模型|桌型|平均排名|第一组率|终局分|分差|seed/局数|
|---|---|---:|---:|---:|---:|---|
|PARENT|D01|1.562500|0.500000|13.510417|-1.510417|24/96|
|PARENT|D02|2.010417|0.354167|17.541667|-3.697917|24/96|
|PARENT|D03|2.489583|0.250000|15.322917|-5.802083|24/96|
|PARENT|H01|2.385417|0.208333|13.416667|-7.052083|24/96|
|PARENT|H02|2.739583|0.104167|10.395833|-4.260417|24/96|
|PARENT|H03|2.645833|0.229167|11.312500|-3.666667|24/96|
|PARENT|M10_S_NEW_QB_HHE|1.677083|0.531250|41.020833|-2.781250|24/96|
|PARENT|M11_S_OLD_SLD_HHE|1.552083|0.614583|42.604167|-1.812500|24/96|
|PARENT|M12_S_NEW_SLD_HHE|1.708333|0.552083|41.864583|-2.666667|24/96|
|PARENT|M13_EXPERT_TRIPLE|1.260417|0.781250|46.270833|-0.875000|24/96|
|PARENT|M1_RRR|1.000000|1.000000|40.687500|0.000000|24/96|
|PARENT|M2_SSS|2.177083|0.322917|39.135417|-5.645833|24/96|
|PARENT|M3_D0_3|1.072917|0.937500|12.552083|-0.062500|24/96|
|PARENT|M4_ABC|1.010417|0.989583|21.875000|-0.020833|24/96|
|PARENT|M5_S_OLD_D0_A|1.958333|0.197917|39.312500|-8.520833|24/96|
|PARENT|M6_S_NEW_D0_A|2.000000|0.135417|40.177083|-9.125000|24/96|
|PARENT|M7_S_OLD_SLD_QB|1.864583|0.416667|44.125000|-3.385417|24/96|
|PARENT|M8_S_NEW_SLD_QB|1.572917|0.562500|45.687500|-3.229167|24/96|
|PARENT|M9_S_OLD_QB_HHE|1.625000|0.604167|41.322917|-2.364583|24/96|
|PARENT|X01|1.197917|0.875000|47.604167|-0.916667|24/96|
|PARENT|X02|1.229167|0.812500|47.031250|-0.927083|24/96|
|PARENT|X03|1.281250|0.760417|41.635417|-0.927083|24/96|
|PARENT|X04|1.208333|0.802083|49.125000|-0.562500|24/96|
|PARENT|X05|1.458333|0.656250|46.177083|-1.781250|24/96|
|PARENT|X06|1.281250|0.791667|47.739583|-1.552083|24/96|
|PARENT|X07|1.104167|0.916667|46.572917|-0.468750|24/96|
|PARENT|X08|1.302083|0.760417|43.927083|-1.093750|24/96|
|PARENT|X09|1.250000|0.791667|44.697917|-0.937500|24/96|
|s0P10|D01|1.437500|0.708333|16.385417|-1.000000|24/96|
|s0P10|D02|1.312500|0.760417|22.020833|-0.979167|24/96|
|s0P10|D03|1.187500|0.864583|25.062500|-0.875000|24/96|
|s0P10|H01|2.083333|0.354167|14.156250|-4.739583|24/96|
|s0P10|H02|1.947917|0.489583|13.447917|-2.479167|24/96|
|s0P10|H03|1.906250|0.552083|15.854167|-3.041667|24/96|
|s0P10|M10_S_NEW_QB_HHE|1.510417|0.604167|43.593750|-2.041667|24/96|
|s0P10|M11_S_OLD_SLD_HHE|1.562500|0.604167|44.312500|-2.072917|24/96|
|s0P10|M12_S_NEW_SLD_HHE|1.500000|0.666667|44.500000|-2.156250|24/96|
|s0P10|M13_EXPERT_TRIPLE|1.333333|0.718750|45.270833|-1.541667|24/96|
|s0P10|M1_RRR|1.010417|0.989583|41.968750|-0.041667|24/96|
|s0P10|M2_SSS|1.968750|0.416667|38.750000|-4.416667|24/96|
|s0P10|M3_D0_3|1.177083|0.854167|13.843750|-0.229167|24/96|
|s0P10|M4_ABC|1.000000|1.000000|22.958333|0.000000|24/96|
|s0P10|M5_S_OLD_D0_A|1.791667|0.364583|44.052083|-5.916667|24/96|
|s0P10|M6_S_NEW_D0_A|1.812500|0.312500|44.791667|-6.552083|24/96|
|s0P10|M7_S_OLD_SLD_QB|1.729167|0.531250|44.958333|-2.760417|24/96|
|s0P10|M8_S_NEW_SLD_QB|1.677083|0.583333|45.104167|-3.489583|24/96|
|s0P10|M9_S_OLD_QB_HHE|1.364583|0.697917|44.093750|-1.625000|24/96|
|s0P10|X01|1.697917|0.500000|43.562500|-2.854167|24/96|
|s0P10|X02|1.270833|0.802083|48.562500|-1.145833|24/96|
|s0P10|X03|1.125000|0.895833|40.916667|-0.531250|24/96|
|s0P10|X04|1.416667|0.677083|48.156250|-1.541667|24/96|
|s0P10|X05|1.520833|0.635417|44.510417|-2.562500|24/96|
|s0P10|X06|1.385417|0.708333|46.885417|-2.052083|24/96|
|s0P10|X07|1.187500|0.864583|46.541667|-0.604167|24/96|
|s0P10|X08|1.552083|0.604167|43.364583|-2.781250|24/96|
|s0P10|X09|1.250000|0.802083|43.375000|-1.072917|24/96|
|s0P20|D01|1.145833|0.885417|20.093750|-0.270833|24/96|
|s0P20|D02|1.104167|0.916667|25.833333|-0.562500|24/96|
|s0P20|D03|1.291667|0.843750|25.375000|-0.875000|24/96|
|s0P20|H01|2.437500|0.197917|13.364583|-6.916667|24/96|
|s0P20|H02|1.958333|0.614583|18.791667|-2.406250|24/96|
|s0P20|H03|2.072917|0.510417|15.406250|-2.604167|24/96|
|s0P20|M10_S_NEW_QB_HHE|1.635417|0.552083|42.458333|-2.947917|24/96|
|s0P20|M11_S_OLD_SLD_HHE|1.447917|0.687500|44.458333|-1.854167|24/96|
|s0P20|M12_S_NEW_SLD_HHE|1.447917|0.677083|44.447917|-1.791667|24/96|
|s0P20|M13_EXPERT_TRIPLE|1.312500|0.750000|45.281250|-1.333333|24/96|
|s0P20|M1_RRR|1.010417|0.989583|44.885417|-0.020833|24/96|
|s0P20|M2_SSS|2.531250|0.229167|35.093750|-7.333333|24/96|
|s0P20|M3_D0_3|1.093750|0.906250|14.937500|-0.125000|24/96|
|s0P20|M4_ABC|1.000000|1.000000|22.906250|0.000000|24/96|
|s0P20|M5_S_OLD_D0_A|1.895833|0.291667|41.604167|-6.822917|24/96|
|s0P20|M6_S_NEW_D0_A|2.020833|0.208333|42.416667|-7.145833|24/96|
|s0P20|M7_S_OLD_SLD_QB|1.697917|0.520833|43.145833|-3.395833|24/96|
|s0P20|M8_S_NEW_SLD_QB|1.666667|0.531250|45.177083|-2.875000|24/96|
|s0P20|M9_S_OLD_QB_HHE|1.500000|0.625000|41.333333|-3.218750|24/96|
|s0P20|X01|1.145833|0.875000|45.729167|-0.229167|24/96|
|s0P20|X02|1.229167|0.833333|47.312500|-0.927083|24/96|
|s0P20|X03|1.468750|0.666667|41.656250|-1.854167|24/96|
|s0P20|X04|1.135417|0.906250|49.958333|-1.010417|24/96|
|s0P20|X05|1.312500|0.770833|46.416667|-1.250000|24/96|
|s0P20|X06|1.239583|0.770833|47.260417|-1.489583|24/96|
|s0P20|X07|1.135417|0.885417|45.260417|-0.541667|24/96|
|s0P20|X08|1.333333|0.708333|43.854167|-1.437500|24/96|
|s0P20|X09|1.208333|0.843750|42.177083|-0.583333|24/96|
|s1P10|D01|1.343750|0.677083|15.197917|-0.843750|24/96|
|s1P10|D02|1.135417|0.875000|23.229167|-0.510417|24/96|
|s1P10|D03|1.343750|0.760417|21.166667|-1.416667|24/96|
|s1P10|H01|2.333333|0.229167|11.895833|-5.583333|24/96|
|s1P10|H02|2.000000|0.468750|13.177083|-2.364583|24/96|
|s1P10|H03|2.270833|0.406250|13.447917|-2.979167|24/96|
|s1P10|M10_S_NEW_QB_HHE|1.416667|0.697917|43.822917|-2.020833|24/96|
|s1P10|M11_S_OLD_SLD_HHE|1.500000|0.625000|44.833333|-2.062500|24/96|
|s1P10|M12_S_NEW_SLD_HHE|1.583333|0.625000|44.020833|-2.218750|24/96|
|s1P10|M13_EXPERT_TRIPLE|1.322917|0.739583|46.677083|-1.375000|24/96|
|s1P10|M1_RRR|1.000000|1.000000|42.156250|0.000000|24/96|
|s1P10|M2_SSS|2.177083|0.385417|38.395833|-5.177083|24/96|
|s1P10|M3_D0_3|1.052083|0.947917|12.437500|-0.093750|24/96|
|s1P10|M4_ABC|1.000000|1.000000|22.072917|0.000000|24/96|
|s1P10|M5_S_OLD_D0_A|1.833333|0.364583|40.218750|-6.625000|24/96|
|s1P10|M6_S_NEW_D0_A|1.822917|0.343750|41.239583|-7.156250|24/96|
|s1P10|M7_S_OLD_SLD_QB|1.593750|0.593750|45.000000|-2.687500|24/96|
|s1P10|M8_S_NEW_SLD_QB|1.572917|0.645833|45.885417|-2.979167|24/96|
|s1P10|M9_S_OLD_QB_HHE|1.375000|0.697917|44.645833|-1.458333|24/96|
|s1P10|X01|1.520833|0.656250|45.447917|-2.250000|24/96|
|s1P10|X02|1.197917|0.833333|48.010417|-0.541667|24/96|
|s1P10|X03|1.166667|0.875000|42.281250|-1.072917|24/96|
|s1P10|X04|1.312500|0.729167|47.552083|-1.781250|24/96|
|s1P10|X05|1.447917|0.697917|45.500000|-2.375000|24/96|
|s1P10|X06|1.260417|0.802083|48.312500|-1.062500|24/96|
|s1P10|X07|1.135417|0.885417|46.312500|-0.593750|24/96|
|s1P10|X08|1.531250|0.572917|43.822917|-2.364583|24/96|
|s1P10|X09|1.187500|0.843750|45.041667|-0.718750|24/96|
|s1P20|D01|1.187500|0.854167|18.760417|-0.520833|24/96|
|s1P20|D02|1.104167|0.906250|24.552083|-0.239583|24/96|
|s1P20|D03|1.354167|0.760417|22.281250|-1.260417|24/96|
|s1P20|H01|1.885417|0.416667|13.989583|-3.208333|24/96|
|s1P20|H02|1.447917|0.718750|14.364583|-1.177083|24/96|
|s1P20|H03|1.687500|0.625000|14.760417|-1.625000|24/96|
|s1P20|M10_S_NEW_QB_HHE|1.375000|0.687500|44.114583|-1.854167|24/96|
|s1P20|M11_S_OLD_SLD_HHE|1.489583|0.656250|43.791667|-1.875000|24/96|
|s1P20|M12_S_NEW_SLD_HHE|1.614583|0.583333|43.666667|-2.406250|24/96|
|s1P20|M13_EXPERT_TRIPLE|1.416667|0.677083|45.395833|-1.729167|24/96|
|s1P20|M1_RRR|1.000000|1.000000|41.760417|0.000000|24/96|
|s1P20|M2_SSS|2.375000|0.302083|37.427083|-6.166667|24/96|
|s1P20|M3_D0_3|1.062500|0.947917|14.593750|-0.093750|24/96|
|s1P20|M4_ABC|1.000000|1.000000|22.218750|0.000000|24/96|
|s1P20|M5_S_OLD_D0_A|1.906250|0.208333|43.343750|-8.822917|24/96|
|s1P20|M6_S_NEW_D0_A|2.010417|0.208333|43.072917|-9.864583|24/96|
|s1P20|M7_S_OLD_SLD_QB|1.656250|0.541667|44.625000|-2.843750|24/96|
|s1P20|M8_S_NEW_SLD_QB|1.729167|0.520833|45.312500|-2.614583|24/96|
|s1P20|M9_S_OLD_QB_HHE|1.375000|0.708333|43.562500|-2.281250|24/96|
|s1P20|X01|1.677083|0.562500|43.729167|-3.000000|24/96|
|s1P20|X02|1.312500|0.781250|46.333333|-0.854167|24/96|
|s1P20|X03|1.239583|0.791667|40.697917|-1.072917|24/96|
|s1P20|X04|1.427083|0.625000|46.645833|-2.552083|24/96|
|s1P20|X05|1.708333|0.489583|43.843750|-3.572917|24/96|
|s1P20|X06|1.333333|0.760417|47.572917|-1.322917|24/96|
|s1P20|X07|1.312500|0.750000|43.781250|-0.979167|24/96|
|s1P20|X08|1.531250|0.614583|42.604167|-2.062500|24/96|
|s1P20|X09|1.187500|0.843750|41.385417|-1.062500|24/96|
|s2P10|D01|1.281250|0.781250|18.166667|-0.541667|24/96|
|s2P10|D02|1.104167|0.927083|26.541667|-0.302083|24/96|
|s2P10|D03|1.302083|0.812500|23.270833|-1.052083|24/96|
|s2P10|H01|1.906250|0.437500|13.604167|-3.510417|24/96|
|s2P10|H02|1.927083|0.500000|13.208333|-2.458333|24/96|
|s2P10|H03|1.583333|0.697917|16.885417|-1.375000|24/96|
|s2P10|M10_S_NEW_QB_HHE|1.562500|0.604167|43.895833|-2.291667|24/96|
|s2P10|M11_S_OLD_SLD_HHE|1.416667|0.677083|44.552083|-1.864583|24/96|
|s2P10|M12_S_NEW_SLD_HHE|1.656250|0.562500|44.520833|-2.822917|24/96|
|s2P10|M13_EXPERT_TRIPLE|1.364583|0.697917|44.739583|-1.947917|24/96|
|s2P10|M1_RRR|1.000000|1.000000|41.770833|0.000000|24/96|
|s2P10|M2_SSS|2.260417|0.375000|38.427083|-5.625000|24/96|
|s2P10|M3_D0_3|1.125000|0.885417|12.614583|-0.197917|24/96|
|s2P10|M4_ABC|1.000000|1.000000|21.697917|0.000000|24/96|
|s2P10|M5_S_OLD_D0_A|1.885417|0.187500|38.156250|-8.854167|24/96|
|s2P10|M6_S_NEW_D0_A|1.979167|0.166667|40.645833|-9.875000|24/96|
|s2P10|M7_S_OLD_SLD_QB|1.833333|0.510417|45.000000|-3.895833|24/96|
|s2P10|M8_S_NEW_SLD_QB|1.750000|0.520833|45.302083|-3.854167|24/96|
|s2P10|M9_S_OLD_QB_HHE|1.510417|0.635417|42.854167|-1.906250|24/96|
|s2P10|X01|1.520833|0.666667|45.468750|-2.312500|24/96|
|s2P10|X02|1.260417|0.781250|47.802083|-1.145833|24/96|
|s2P10|X03|1.333333|0.760417|40.625000|-1.093750|24/96|
|s2P10|X04|1.343750|0.739583|49.208333|-1.437500|24/96|
|s2P10|X05|1.489583|0.677083|45.145833|-2.312500|24/96|
|s2P10|X06|1.406250|0.708333|46.791667|-1.687500|24/96|
|s2P10|X07|1.177083|0.885417|44.927083|-0.479167|24/96|
|s2P10|X08|1.572917|0.562500|42.875000|-2.791667|24/96|
|s2P10|X09|1.229167|0.822917|42.718750|-0.864583|24/96|
|s2P20|D01|1.145833|0.854167|16.572917|-0.291667|24/96|
|s2P20|D02|1.145833|0.864583|24.270833|-0.645833|24/96|
|s2P20|D03|1.260417|0.843750|23.802083|-1.125000|24/96|
|s2P20|H01|1.697917|0.489583|15.541667|-3.093750|24/96|
|s2P20|H02|1.562500|0.583333|16.093750|-1.260417|24/96|
|s2P20|H03|1.302083|0.781250|19.229167|-0.687500|24/96|
|s2P20|M10_S_NEW_QB_HHE|1.572917|0.562500|42.739583|-2.781250|24/96|
|s2P20|M11_S_OLD_SLD_HHE|1.739583|0.479167|42.375000|-3.062500|24/96|
|s2P20|M12_S_NEW_SLD_HHE|1.697917|0.531250|43.031250|-2.583333|24/96|
|s2P20|M13_EXPERT_TRIPLE|1.385417|0.718750|44.604167|-2.177083|24/96|
|s2P20|M1_RRR|1.010417|0.989583|39.614583|-0.010417|24/96|
|s2P20|M2_SSS|2.145833|0.364583|37.520833|-4.958333|24/96|
|s2P20|M3_D0_3|1.010417|0.989583|13.281250|-0.010417|24/96|
|s2P20|M4_ABC|1.010417|0.989583|21.583333|-0.010417|24/96|
|s2P20|M5_S_OLD_D0_A|1.833333|0.291667|38.322917|-5.687500|24/96|
|s2P20|M6_S_NEW_D0_A|1.895833|0.218750|39.312500|-6.083333|24/96|
|s2P20|M7_S_OLD_SLD_QB|1.520833|0.625000|45.822917|-1.979167|24/96|
|s2P20|M8_S_NEW_SLD_QB|1.583333|0.593750|45.104167|-2.895833|24/96|
|s2P20|M9_S_OLD_QB_HHE|1.614583|0.531250|40.447917|-2.968750|24/96|
|s2P20|X01|1.729167|0.510417|43.802083|-3.166667|24/96|
|s2P20|X02|1.229167|0.833333|48.218750|-1.041667|24/96|
|s2P20|X03|1.385417|0.739583|40.572917|-1.229167|24/96|
|s2P20|X04|1.302083|0.791667|48.093750|-1.739583|24/96|
|s2P20|X05|1.520833|0.572917|44.593750|-2.187500|24/96|
|s2P20|X06|1.333333|0.770833|48.031250|-1.302083|24/96|
|s2P20|X07|1.291667|0.791667|44.687500|-0.927083|24/96|
|s2P20|X08|1.364583|0.666667|43.583333|-1.437500|24/96|
|s2P20|X09|1.260417|0.812500|41.697917|-1.177083|24/96|

M2、M7–M12、专家集中桌、六POOL桌及控制/X01均在上表完整报告。24seed机制诊断只作描述，不现场调参；本轮为探索性证据，不自动替换人机版本。

## 来源、Git与安全退出

```json
{
  "manifest.json": "121765F20D8AE8E74F4310930B805D8A69A1F6551C6CF8D631967C031AC8BE6E",
  "source_manifest.json": "5233CCE4E09472266040847873E3DAD833EF0F95B3DD515C78CFF63F8CD8D142",
  "input_manifest.json": "28E37B1B8A079230110890948469116842BACD9C00A48AD491C2EF9025A55053",
  "seed_manifest.json": "BEF4B759125DD646B0D33D5A2C7A4A3513938836093E54CFED12FCA0AEF9FC08",
  "PREPARATION_READY.json": "534676DAFE1340B244C934EC607455F27C003259053D028998563C235EA26457",
  "local_backup.json": "3EB3DF2FDDE880CFF211C6AC2D564525D86D375ACE952DF688281A41DD80C5AA",
  "pilot_spec.json": "74F2F68B91241433469F34031FD0C3A3B20DBE0422EC58379B8B2EB324C84FFE",
  "pilot_summary.json": "E1780967029D02BD08CAA65FEAC22C8768F70673DD2DED258B314889F84CD7E2",
  "budget.json": "13A229CFB62AE585ED9633E557FD20EB26E0D6CC41E837D30034739EE36042CC",
  "frozen_plan.json": "48F9A8BFD25F9059BFFAE2FD602622FFEA37E09E530A6418618608A7D4FEE809",
  "READY_FOR_FORMAL.json": "215D890DD3B1BF4673D1F21E06ABB00EC27FCEE39E4CA8E4AA3A929A80851A90",
  "endpoint_models.json": "FEBB3CE599111875554BEE725410DCA0346642989606A8835BAB61EBBED39CD4",
  "calibration_task_manifest.json": "5063124860CE8565F6AACDF7DAD461EBA9B39ED19E0723C0A1223199539C2717",
  "evaluation_task_manifest.json": "BED50009286B8C645BA2B1F8F7D1DB36124B33996FA10E959180E485C18CA4E6",
  "validation_g1.json": "25775F9700588395B5F31039CDA7B5477C88C58E629D573707281E32A2FABA5C",
  "validation_g5.json": "065779C291F5BDDEC6BAF84E47535D75B6315B5EA0CA108CC702101A67790634",
  "summary.json": "0F5C5B43E5B3CEE15B55435AAFF1B8256AB621BA3BBFF48ED31CC5FEB9AED185",
  "final.json": "2F0089A43A6463B1CBE9E55CEFCBCA355B7C97DD6E7E4F7D5A13EB5EEE24007B",
  "protected_inventory.json": "0B54F578ABA1B333C78987AD370EBA9F19C9A84293AD1390013EE1C8D55C0219"
}
```

父SHA `580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349`；源码本地提交 `5775b597f8c03b7c21bb0a0b78c261b7f69f135d`。
closure SHA `36DB2B3729A7388A04DF3E176660481DBFD51A21562235CD5CA9A923A823652A`，登记进程及watchdog已退出，锁释放。
源码冻结与窗口报告分别提交；本报告提交后另写delivery_receipt绑定报告实际SHA、Git blob SHA、完整commit及远程核验。远程失败只记PUSH_PENDING，模型与运行数据未由Git备份。
33个历史未跟踪文件保留；main、Tag不改。

本实验已完成，无需恢复剩余任务。不自动开始下一窗口或下一实验；不晋级D0、不替换H1模型。

