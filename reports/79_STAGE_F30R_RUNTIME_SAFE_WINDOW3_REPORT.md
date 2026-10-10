# F30R：角色加权父策略约束长程对照——第三执行窗口报告

执行状态 **PAUSED**；证据标签 **NOT_ASSESSED**；promotion_status=NOT_AUTHORIZED。
U为全决策等权0.10父策略KL，W角色选择原始权重4、其他1，完整rollout均值归一化1。
两臂20%冻结池、lr0.000075，各从原F21 r0A及完整Adam初始化，正式524288样本。
平均权重相同不保证实际KL损失/梯度相同；W减弱其他决策相对约束，父模型不是正确答案。

## 时间、安全与数量

- 首次实施UTC / 北京时间：2026-10-08T17:09:57.661+00:00 / 2026-10-09T01:09:57.661+08:00
- 窗口开始：2026-10-09T17:24:42.731+00:00 / 2026-10-10T01:24:42.731+08:00；绝对截止：2026-10-10T10:00:00.000+00:00 / 2026-10-10T18:00:00.000+08:00
- 计算关闭：2026-10-10T02:33:40.705+00:00 / 2026-10-10T10:33:40.705+08:00；报告生成：2026-10-10T02:36:41.832+00:00 / 2026-10-10T10:36:41.832+08:00
- 总墙钟：120223.044487秒；三窗口合计（含暂停）实际时间。
- 本窗口墙钟32937.974119秒；暂停间隔69311.534832秒；三窗口排除暂停墙钟50911.509654秒。
- worker完整累计活动秒数未独立量测，null；可计量rollout/PPO/checkpoint秒数分别列出。
- 正式控制器、worker、验证进程及watchdog已核验退出，锁已释放；交付维护进程最后另行复核。

|集合|样本|update|分片|局数|
|---|---:|---:|---:|---:|
|PILOT|196608|96|—|1223训练对局|
|FORMAL|3145728|1536|—|19665训练对局|
|calibration|—|—|504/504|2016|
|evaluation|—|—|1433/4704|5732|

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

完整逐update遥测保存在本地忽略目录：D:\spark\编程练习\波多黎各\runs\ppo_baseline\stage_f30r_role_weighted_parent_anchor\windows\0003\update_curves.json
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
### G5：未完成

生产数量不含独立仪器训练和重放；全量套件也包含历史实验仪器回归。
64局仪器及真实两update恢复包含在工程套件中，以完整命令实际结果为准，生产量单列。
早期Ruff导入/长行、mypy本轮类型问题及所有失败/未完成尝试完整保留，未记生产update。

### 开发命令凭证
{"command": ["python", "-m", "pytest", "tests/training/test_training_window_safety.py", "tests/training/test_training_runtime_safety.py", "tests/training/test_stage_f30r_runtime.py", "-k", "not new_and_frozen and not runtime_update", "-q", "--basetemp", "runs/f30r_w3_boundary_a1", "-o", "cache_dir=runs/f30r_w3_boundary_cache"], "ended_at": 1791567035.910176, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_boundary_1c55ac00.log", "log_sha256": "29CA8B7387629B6635A662AF91EC5A1C937B93DD83925275DF2D959C1B7CBCE0", "owner_created_ticks": 134360405965785685, "owner_pid": 65608, "started_at": 1791566998.0106773, "survivors": [], "timed_out": false}
{"command": ["python", "-m", "pytest", "tests/training/test_training_window_safety.py", "tests/training/test_training_runtime_safety.py", "tests/training/test_stage_f30r_runtime.py", "-k", "not new_and_frozen and not runtime_update", "-q", "--basetemp", "runs/f30r_w3_boundary_a2", "-o", "cache_dir=runs/f30r_w3_boundary_cache"], "ended_at": 1791567117.7503638, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_boundary_a2_63605825.log", "log_sha256": "4C4FA321ED6A3BA81569417381E3093D5E961D47CB90A059153E4E7CB9535DC6", "owner_created_ticks": 134360406789575965, "owner_pid": 5276, "started_at": 1791567080.4334655, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window3_guardian_probe.py"], "ended_at": 1791567027.9119067, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_guardian_probe_534f472f.log", "log_sha256": "1D27F05D8161B3D20F1BFEC6AE33F1801F8327485070B3D91A72C777825D072F", "owner_created_ticks": 134360406197195915, "owner_pid": 69320, "started_at": 1791567021.3428528, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\window3_source_gate.py"], "ended_at": 1791574240.577789, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_source_gate_84be55ab.log", "log_sha256": "4199B1F7B66389256ABB25E7607DA66508B463E85EFFE51FD560F9013F75DC9B", "owner_created_ticks": 134360478334884783, "owner_pid": 50900, "started_at": 1791574234.6828697, "survivors": [], "timed_out": false}
{"command": ["python", "runs/engineering_validation/stage_f30r/window3_static.py"], "ended_at": 1791567250.4092565, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30r\\f30r_w3_static_262b81d2.log", "log_sha256": "DE0B746D8AFE0B5203BDB264AB2A359B2558E87126BA3B3371756DF5C17EDCE4", "owner_created_ticks": 134360408479084762, "owner_pid": 66040, "started_at": 1791567249.3213952, "survivors": [], "timed_out": false}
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
本窗口完整G1结果以本轮凭证及日志为准，不与旧部分通过合并。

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
  "compute_finish_at": 1791625500.0,
  "dispatch_stop_at": 1791624600.0,
  "manifest_hash": "16323F4D28A132F1577995ED90210BD4C71561F1B4926A54B480025D35F020A6",
  "previous_closure_sha256": "2D11D0D4665397B50891313CD1526A9FF1E104C8E38D566FE73691916B7CE512",
  "started_at": 1791566682.731423,
  "stop_at": 1791626400.0,
  "watchdog_reap_at": 1791626340.0,
  "window_id": "0003"
}
{
  "evaluation_dispatch_stop_at": 1791617138.5998833,
  "evaluation_finish_at": 1791618038.5998833,
  "g5_reserve_seconds": 7461.400116682053,
  "manifest_hash": "16323F4D28A132F1577995ED90210BD4C71561F1B4926A54B480025D35F020A6",
  "validation_finish_at": 1791625500.0,
  "validation_g1_sha256": "5C8C466B9A3D73CFB9592EA70E7C5133ABED0695D446C79AC2EA6AA26EF0F946",
  "window_hash": "717EF8B04BC9C24EB19CCA367AE8484843213D08F352ED3459299527D9F9A064",
  "window_id": "0003"
}
屏障：["segment_000065536.json", "segment_000131072.json", "segment_000196608.json", "segment_000262144.json", "segment_000327680.json", "segment_000393216.json", "segment_000458752.json", "segment_000524288.json"]
缺失：null
正常PAUSED接续须用户提供新截止并明确恢复：python scripts/train_stage_f30r.py --mode all --workers 4 --resume-paused --stop-at <新截止>。

统计未评估，正式数据或G5不足；不读取部分效果。

全部固定门槛均NOT_ASSESSED：
1.W-U在22非POOL桌排名改善≥0.10且95%下界>0；
2.至少两个训练重复改善>0、全部≥−0.10；
3.W-PARENT六POOL改善≥0.10且下界>0；
4.W-U六POOL下界≥−0.10；
5.M1/M2/M3/M4/M13/X01逐桌排名下界≥−0.10、第一组比例下界≥−0.03；
6.W-PARENT全部28桌点估计≥−0.10、宏平均下界≥0；
7.训练、课程、恢复、完整评测及G5通过。当前尚未获得这些证据。

## 第三窗口接续与安全

窗口0001工程失败与旧F30的76pilot保留，不迁移；F30R从父重新96pilot。
维护监督绑定窗口0003及其不可变哈希/截止，已有提交不要求固定十个暂存文件或空提交。
长路径回归、真实Git提交路径、窗口绑定与重复启动保护纳入完整G1。
完整G1期间不修改源码；全量工程套件内独立训练仪器不计入生产样本。

### 三窗口时间与一次修复机会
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
  }
]
{
  "at": 1791566682.772217,
  "baseline_commit": "08362b72d2052da5c0788ebf4fee63c2853e2586",
  "initial_preparation_finish_at": 1791572082.731423,
  "max_g1_attempts": 2,
  "original_started_at": 1791479397.661055,
  "previous_closure_sha256": "2D11D0D4665397B50891313CD1526A9FF1E104C8E38D566FE73691916B7CE512",
  "repair_seconds": 5400,
  "status": "AUTHORIZED",
  "stop_at": 1791626400.0,
  "user_prompt": "F30R third execution window"
}
null
{
  "G1_attempt_restarted": false,
  "at": 1791567742.8555932,
  "controller_pid": 11104,
  "controller_restarted": false,
  "controller_ticks": 134360408857511296,
  "previous_owner_pid": 60516,
  "previous_owner_ticks": 134360408839414176,
  "previous_timeout_seconds": 300,
  "reason": "independent preflight inventory reentry needs a total validation limit, not worker initialization limit",
  "replacement_timeout_seconds": 1200
}
{
  "authorization": "user explicitly requested completion instead of 18:00 deadline",
  "reason": "COMPLETION_POLICY_HANDOFF",
  "request_id": "6cc63cc3fc884d4db5721de92cdaa4b9",
  "requested_at": 1791599604.1636288,
  "user_requested": false
}

### 用户修改截止政策：完成当前任务后停止
用户已取消今天18:00的交付截止。本窗口为接续而正常PAUSED，已有训练和1433评测分片保留；
下一窗口继续同一冻结实验，内部有限watchdog周期不等同于用户交付截止。
本窗口报告为交接记录，最终统计和交付将在完整评测/G5后生成。
{
  "at": 1791599604.086977,
  "automatic_resume_same_experiment_after_verified_pause": true,
  "evaluation_commits_before_pause": 1429,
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
  "internal_guard_seconds": 86400,
  "prompt_sha256": "D0FA23C9509DA9F686A16137C1232521427B7E805DD848E0190EBFACF3D8B5E2",
  "scientific_scope_unchanged": true,
  "target": "COMPLETE_CURRENT_F30R_AND_DELIVER",
  "user_deadline": null,
  "user_request": "可以不必在今天18:00截止，修改为把这部分任务做完。"
}
实际为自动交付预留暂停：COMPLETION_POLICY_HANDOFF；不是用户主动暂停。控制器通用USER_REQUEST标签不改变请求来源。
{
  "attempt": 1,
  "mode": "preflight",
  "nonce": "5a1ceb68e2884e54a347535f07a07976",
  "owner_pid": 60516,
  "retry_evidence": null,
  "window_id": "0003",
  "window_sha256": "717EF8B04BC9C24EB19CCA367AE8484843213D08F352ED3459299527D9F9A064"
}
{
  "at": 1791567745.1475043,
  "controller": {
    "command": [
      "C:\\Python\\Python314\\python.exe",
      "-u",
      "scripts/train_stage_f30r.py",
      "--mode",
      "preflight",
      "--workers",
      "4"
    ],
    "created_at": 1791567285.7511292,
    "created_ticks": 134360408857511296,
    "launched_at": 1791567285.7634547,
    "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f30r_role_weighted_parent_anchor\\windows\\0003\\preflight_attempts\\01\\preflight_controller.log",
    "pid": 11104,
    "window_id": "0003"
  },
  "created_ticks": 134360413432473728,
  "pid": 41384
}
{
  "command": [
    "C:\\Python\\Python314\\python.exe",
    "-u",
    "scripts/train_stage_f30r.py",
    "--mode",
    "preflight",
    "--workers",
    "4"
  ],
  "created_at": 1791567285.7511292,
  "created_ticks": 134360408857511296,
  "launched_at": 1791567285.7634547,
  "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f30r_role_weighted_parent_anchor\\windows\\0003\\preflight_attempts\\01\\preflight_controller.log",
  "pid": 11104,
  "window_id": "0003"
}
{
  "at": 1791574232.5629494,
  "attempt": 1,
  "source_hash": "0FB29B8DF78D47E3EB11E818A11002C4C6818AF5AB61FA9C49715BF78CEC0071",
  "status": "PASS",
  "validation_sha256": "5C8C466B9A3D73CFB9592EA70E7C5133ABED0695D446C79AC2EA6AA26EF0F946"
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
  "validation_g1.json": "5C8C466B9A3D73CFB9592EA70E7C5133ABED0695D446C79AC2EA6AA26EF0F946"
}
父SHA：580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349
源提交：e1abfd83796f542578201eb6be2b9f17450494a5
工程检查点提交（非生产准入）：None
分支codex/stage-f30r-runtime-safe-anchor，origin1106266806/puerto-rico-rl。
仅本轮文件提交，33历史未跟踪保留；main/Tag/D0/H1未改，不消费真人，不自动下一轮。
报告独立提交/有限push之后delivery_receipt绑定实际文件SHA/Gitblob/完整commit/远程及最终进程核验。
源码远程状态：{"attempts": [], "backup_status": "SYNCED", "local_commit": "e1abfd83796f542578201eb6be2b9f17450494a5", "remote_verified_commit": "e1abfd83796f542578201eb6be2b9f17450494a5"}
模型及运行数据本地忽略，不宣称Git异地备份。未知耗时null。
