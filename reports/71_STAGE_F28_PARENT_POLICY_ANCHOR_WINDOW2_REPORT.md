# F28：父策略KL约束与保留对照——第二执行窗口报告

状态：**COMPLETE**；探索性标签：**NO_SUPPORTED_PARENT_ANCHOR_REPAIR**；promotion_status=NOT_AUTHORIZED。

固定方案：C为标准PPO，K加入0.10×KL(parent||learner)。两臂学习率0.000075、20%冻结模型池；
三次配对重复，从原F21 r0A权重及完整Adam初始化。温度1，全部learner rollout决策等权。
父参考模型只读，不替learner选动作；本轮不消费真人数据、不改变D0或H1对手。

核心比较K−C在22个保留桌的排名改善：+0.037405 [-0.044038, +0.115061]；本轮未达到预设主门槛，因此没有建立固定0.10父策略约束能修复保留退化的证据。
K相对父模型在六POOL桌仍有收益：+0.786458 [+0.621528, +0.940394]；K相对C的POOL差为-0.034722 [-0.154514, +0.076389]，不能据绝对收益推导已满足相对非劣门槛。
此处为三个冻结训练终点、24个新seed的探索性结果；未通过不等于证明所有父策略约束无效。

## 时间与安全退出

- 实验起点UTC / 北京时间：2026-10-07T04:04:38.000+00:00 / 2026-10-07T12:04:38.000+08:00
- 窗口起点：2026-10-07T18:03:45.792+00:00 / 2026-10-08T02:03:45.792+08:00
- 绝对截止：2026-10-08T04:00:00.000+00:00 / 2026-10-08T12:00:00.000+08:00
- 计算安全关闭：2026-10-08T00:02:32.997+00:00 / 2026-10-08T08:02:32.997+08:00
- 报告生成：2026-10-08T00:13:01.640+00:00 / 2026-10-08T08:13:01.640+08:00
- 截至关闭总墙钟：71874.997343秒；不等同worker累计活动秒数。
- 本窗口墙钟：21527.205085秒；前一窗口关闭至本次开始暂停间隔：48638.088047秒。
- 两窗口活动墙钟合计：23236.909296秒；包含工程/保存，不等同worker活动秒数。
- controller.lock已释放；登记进程和watchdog实际身份核验无存活；closure SHA：C56A88E30AAEB25F0090D6A12436DC99087F04ABC9A6AF0FC421753435CD267F
- 已安全停止，可以合盖。最终报告提交后的进程复核另写delivery_receipt。

## 实际数量

| 集合 | 样本 | update | 分片 | 对局 |
|---|---:|---:|---:|---:|
| pilot | 98304 | 48 | — | 610完成训练对局 |
| 正式训练 | 786432 | 384 | — | 4901完成训练对局 |
| 校准 | — | — | 504/504 | 2016 |
| 正式评测 | — | — | 4704/4704 | 18816 |

G1/G5包含独立仪器训练和64局固定重放，单列工程证据，不计为生产训练或正式评测。

### 六运行与课程

| 运行 | 样本 | update | 完成对局 | 池比例 | 角色选择样本 | rollout秒 | PPO及诊断秒 | checkpoint秒 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| s0C | 131072 | 64 | 812 | 0.19976806640625 | 13188 | 1335.4855557998526 | 117.6985976001015 | 6.834284099983051 |
| s0K | 131072 | 64 | 816 | 0.202178955078125 | 13344 | 1334.8539046998485 | 166.73438790033106 | 6.6818555999198 |
| s1C | 131072 | 64 | 810 | 0.2053375244140625 | 13184 | 1335.1533212998766 | 116.1120650001103 | 6.766394799924456 |
| s1K | 131072 | 64 | 819 | 0.2038116455078125 | 13302 | 1334.102398699848 | 165.9930654002237 | 6.703978200035635 |
| s2C | 131072 | 64 | 825 | 0.2035064697265625 | 13248 | 1274.8971182000241 | 108.8651359002688 | 6.4203719001379795 |
| s2K | 131072 | 64 | 819 | 0.194305419921875 | 13301 | 1254.5730489999405 | 155.05020410008729 | 6.3739268002682365 |

并行worker的rollout/PPO/checkpoint累计计时不作为阶段墙钟。reference_forward_seconds是PPO更新计时的子集，不能再次相加。
未独立计量的worker完整活动秒数保留null。课程来自实际learner buffer，非池条件floors及池15%-25%机械验收。

#### PILOT s0C

```json
{
  "kind": "PILOT",
  "run": "s0C",
  "samples": 16384,
  "updates": 8,
  "games": 105,
  "roles": 1758,
  "buckets": {
    "ANCHOR_HISTORICAL": 3544,
    "STRATEGIC_DUAL": 1993,
    "MIXED_STRATEGIC_EXPERT": 4516,
    "EXPERT_CONTROL": 2224,
    "CONVERSION_CHALLENGE": 1917,
    "FROZEN_POOL": 2190
  },
  "checkpoint_sha256": "405C72E8559FB554EE2FA5E069D261562FBCB543187FBD0A1476F219A8D28769",
  "rollout_seconds": 162.8757317000418,
  "ppo_seconds": 14.256032100063749,
  "worker_active_seconds": null,
  "reference_forward_seconds": 0.8217646000557579,
  "objective": {
    "anchor_beta": 0.0,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.0,
    "anchor_loss": 0.0,
    "total_loss": -0.003543310856912285,
    "policy_loss": -0.0018756198114715517,
    "value_loss": 0.003033660803339444,
    "entropy": 0.318452101200819,
    "approx_kl": 0.0017691792172627174,
    "clip_fraction": 0.0086669921875,
    "grad_norm": 0.22782815247774124,
    "parent_kl_after": 0.007304500788450241
  },
  "full_curriculum_distribution": {
    "total_samples": 16384,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 34,
        "sample_count": 3544,
        "percentage_training": 0.21630859375,
        "learner_seats": {
          "0": 9,
          "1": 8,
          "2": 8,
          "3": 9
        },
        "composition_counts": {
          "D0+A+B": 5,
          "D0+A+C": 5,
          "D0+B+C": 5,
          "A+B+C": 5,
          "D0+D0+A": 5,
          "D0+D0+B": 5,
          "D0+D0+C": 4
        }
      },
      "STRATEGIC_DUAL": {
        "episode_count": 12,
        "sample_count": 1993,
        "percentage_training": 0.12164306640625,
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
        "episode_count": 25,
        "sample_count": 4516,
        "percentage_training": 0.275634765625,
        "learner_seats": {
          "0": 7,
          "1": 7,
          "2": 6,
          "3": 5
        },
        "composition_counts": {
          "S_OLD+SLD_v3+QB_v3": 5,
          "S_NEW+SLD_v3+QB_v3": 3,
          "S_OLD+QB_v3+HHE_v3": 3,
          "S_NEW+QB_v3+HHE_v3": 6,
          "S_OLD+SLD_v3+HHE_v3": 5,
          "S_NEW+SLD_v3+HHE_v3": 3
        }
      },
      "EXPERT_CONTROL": {
        "episode_count": 13,
        "sample_count": 2224,
        "percentage_training": 0.1357421875,
        "learner_seats": {
          "0": 3,
          "1": 3,
          "2": 3,
          "3": 4
        },
        "composition_counts": {
          "SLD_v3+QB_v3+HHE_v3": 4,
          "SLD_v3+QB_v3+D0": 3,
          "SLD_v3+HHE_v3+D0": 3,
          "QB_v3+HHE_v3+D0": 3
        }
      },
      "CONVERSION_CHALLENGE": {
        "episode_count": 12,
        "sample_count": 1917,
        "percentage_training": 0.11700439453125,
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
        "sample_count": 2190,
        "percentage_training": 0.1336669921875,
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
  "other_decision_samples": 14626,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 0.7869427000987343,
  "timed_rollout_ppo_checkpoint_seconds": 177.91870650020428
}
```

#### PILOT s0K

```json
{
  "kind": "PILOT",
  "run": "s0K",
  "samples": 16384,
  "updates": 8,
  "games": 103,
  "roles": 1730,
  "buckets": {
    "ANCHOR_HISTORICAL": 3470,
    "STRATEGIC_DUAL": 1947,
    "MIXED_STRATEGIC_EXPERT": 4518,
    "EXPERT_CONTROL": 2146,
    "CONVERSION_CHALLENGE": 2097,
    "FROZEN_POOL": 2206
  },
  "checkpoint_sha256": "07FD57CBB28FE6FCE607F6E6AA15477803F88B60A1EDD65E89F7072C1ADA311C",
  "rollout_seconds": 163.87849420006387,
  "ppo_seconds": 20.70645900000818,
  "worker_active_seconds": null,
  "reference_forward_seconds": 0.8421381999505684,
  "objective": {
    "anchor_beta": 0.1,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.0066967000311706215,
    "anchor_loss": 0.0006696700183965731,
    "total_loss": -0.0021029980707680807,
    "policy_loss": -0.0015135958674363792,
    "value_loss": 0.0033567713981028646,
    "entropy": 0.2937457989901304,
    "approx_kl": 0.0006439220742322505,
    "clip_fraction": 0.0008544921875,
    "grad_norm": 0.21323098335415125,
    "parent_kl_after": 0.007287045940756798
  },
  "full_curriculum_distribution": {
    "total_samples": 16384,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 32,
        "sample_count": 3470,
        "percentage_training": 0.2117919921875,
        "learner_seats": {
          "0": 8,
          "1": 8,
          "2": 8,
          "3": 8
        },
        "composition_counts": {
          "D0+A+B": 5,
          "D0+A+C": 5,
          "D0+B+C": 5,
          "A+B+C": 5,
          "D0+D0+A": 4,
          "D0+D0+B": 4,
          "D0+D0+C": 4
        }
      },
      "STRATEGIC_DUAL": {
        "episode_count": 12,
        "sample_count": 1947,
        "percentage_training": 0.11883544921875,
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
        "episode_count": 26,
        "sample_count": 4518,
        "percentage_training": 0.2757568359375,
        "learner_seats": {
          "0": 7,
          "1": 7,
          "2": 6,
          "3": 6
        },
        "composition_counts": {
          "S_OLD+SLD_v3+QB_v3": 5,
          "S_NEW+SLD_v3+QB_v3": 3,
          "S_OLD+QB_v3+HHE_v3": 3,
          "S_NEW+QB_v3+HHE_v3": 6,
          "S_OLD+SLD_v3+HHE_v3": 6,
          "S_NEW+SLD_v3+HHE_v3": 3
        }
      },
      "EXPERT_CONTROL": {
        "episode_count": 12,
        "sample_count": 2146,
        "percentage_training": 0.1309814453125,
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
        "sample_count": 2097,
        "percentage_training": 0.12799072265625,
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
        "sample_count": 2206,
        "percentage_training": 0.1346435546875,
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
  "other_decision_samples": 14654,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 0.7329437999869697,
  "timed_rollout_ppo_checkpoint_seconds": 185.31789700005902
}
```

#### PILOT s1C

```json
{
  "kind": "PILOT",
  "run": "s1C",
  "samples": 16384,
  "updates": 8,
  "games": 103,
  "roles": 1737,
  "buckets": {
    "ANCHOR_HISTORICAL": 3836,
    "STRATEGIC_DUAL": 2158,
    "MIXED_STRATEGIC_EXPERT": 4519,
    "EXPERT_CONTROL": 1913,
    "CONVERSION_CHALLENGE": 1940,
    "FROZEN_POOL": 2018
  },
  "checkpoint_sha256": "7AA2B2C2CBAB116217B0F787F41153EF4D67591993B15F7859E374A8D4557C8E",
  "rollout_seconds": 162.45010289998027,
  "ppo_seconds": 14.455339699983597,
  "worker_active_seconds": null,
  "reference_forward_seconds": 0.8165024000336416,
  "objective": {
    "anchor_beta": 0.0,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.0,
    "anchor_loss": 0.0,
    "total_loss": -0.002811855520121753,
    "policy_loss": -0.001717300503514707,
    "value_loss": 0.0038962413236731663,
    "entropy": 0.3042675778269768,
    "approx_kl": 0.000703445128237945,
    "clip_fraction": 0.006103515625,
    "grad_norm": 0.22369057033210993,
    "parent_kl_after": 0.01743960101157427
  },
  "full_curriculum_distribution": {
    "total_samples": 16384,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 35,
        "sample_count": 3836,
        "percentage_training": 0.234130859375,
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
        "episode_count": 14,
        "sample_count": 2158,
        "percentage_training": 0.1317138671875,
        "learner_seats": {
          "0": 3,
          "1": 3,
          "2": 4,
          "3": 4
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
        "episode_count": 24,
        "sample_count": 4519,
        "percentage_training": 0.27581787109375,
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
        "sample_count": 1913,
        "percentage_training": 0.11676025390625,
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
        "episode_count": 10,
        "sample_count": 1940,
        "percentage_training": 0.118408203125,
        "learner_seats": {
          "0": 3,
          "1": 3,
          "2": 2,
          "3": 2
        },
        "composition_counts": {
          "S_NEW+D0+A": 4,
          "S_OLD+D0+B": 3,
          "S_NEW+D0+C": 3
        }
      },
      "FROZEN_POOL": {
        "episode_count": 13,
        "sample_count": 2018,
        "percentage_training": 0.1231689453125,
        "learner_seats": {
          "0": 3,
          "1": 4,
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
  "other_decision_samples": 14647,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 0.7815627000527456,
  "timed_rollout_ppo_checkpoint_seconds": 177.6870053000166
}
```

#### PILOT s1K

```json
{
  "kind": "PILOT",
  "run": "s1K",
  "samples": 16384,
  "updates": 8,
  "games": 100,
  "roles": 1706,
  "buckets": {
    "ANCHOR_HISTORICAL": 3737,
    "STRATEGIC_DUAL": 1942,
    "MIXED_STRATEGIC_EXPERT": 4413,
    "EXPERT_CONTROL": 2169,
    "CONVERSION_CHALLENGE": 2049,
    "FROZEN_POOL": 2074
  },
  "checkpoint_sha256": "9AB298C79386F56D484BDDFF628446D2014073E690DA1C2470350C82F1142584",
  "rollout_seconds": 162.69989270006772,
  "ppo_seconds": 20.508148099994287,
  "worker_active_seconds": null,
  "reference_forward_seconds": 0.8060394000494853,
  "objective": {
    "anchor_beta": 0.1,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.008026249153772369,
    "anchor_loss": 0.0008026249270187691,
    "total_loss": -0.0019554256432456896,
    "policy_loss": -0.0015289167640730739,
    "value_loss": 0.003357486566528678,
    "entropy": 0.29078772105276585,
    "approx_kl": 0.000750965090446698,
    "clip_fraction": 0.0064697265625,
    "grad_norm": 0.21594219375401735,
    "parent_kl_after": 0.006373540731146932
  },
  "full_curriculum_distribution": {
    "total_samples": 16384,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 33,
        "sample_count": 3737,
        "percentage_training": 0.22808837890625,
        "learner_seats": {
          "0": 9,
          "1": 8,
          "2": 8,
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
        "sample_count": 1942,
        "percentage_training": 0.1185302734375,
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
        "episode_count": 23,
        "sample_count": 4413,
        "percentage_training": 0.26934814453125,
        "learner_seats": {
          "0": 5,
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
          "S_NEW+SLD_v3+HHE_v3": 2
        }
      },
      "EXPERT_CONTROL": {
        "episode_count": 12,
        "sample_count": 2169,
        "percentage_training": 0.13238525390625,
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
        "sample_count": 2049,
        "percentage_training": 0.12506103515625,
        "learner_seats": {
          "0": 3,
          "1": 2,
          "2": 3,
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
        "sample_count": 2074,
        "percentage_training": 0.1265869140625,
        "learner_seats": {
          "0": 3,
          "1": 4,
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
  "other_decision_samples": 14678,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 0.7646592999226414,
  "timed_rollout_ppo_checkpoint_seconds": 183.97270009998465
}
```

#### PILOT s2C

```json
{
  "kind": "PILOT",
  "run": "s2C",
  "samples": 16384,
  "updates": 8,
  "games": 98,
  "roles": 1631,
  "buckets": {
    "ANCHOR_HISTORICAL": 2251,
    "STRATEGIC_DUAL": 2094,
    "MIXED_STRATEGIC_EXPERT": 4261,
    "EXPERT_CONTROL": 2077,
    "CONVERSION_CHALLENGE": 2035,
    "FROZEN_POOL": 3666
  },
  "checkpoint_sha256": "C7E01A3EBF245E8EFD26AB693F93ABE767F29524CFDF6FD83A576E3AB3BA860E",
  "rollout_seconds": 164.39785749994917,
  "ppo_seconds": 14.149577899894211,
  "worker_active_seconds": null,
  "reference_forward_seconds": 0.8017478999681771,
  "objective": {
    "anchor_beta": 0.0,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.0,
    "anchor_loss": 0.0,
    "total_loss": -0.0014307072560768574,
    "policy_loss": -0.0008766017854213715,
    "value_loss": 0.0037561094213742763,
    "entropy": 0.2432160247117281,
    "approx_kl": 0.0004397371503728209,
    "clip_fraction": 0.0006103515625,
    "grad_norm": 0.1587696229107678,
    "parent_kl_after": 0.02457176335155964
  },
  "full_curriculum_distribution": {
    "total_samples": 16384,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 19,
        "sample_count": 2251,
        "percentage_training": 0.13739013671875,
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
        "episode_count": 12,
        "sample_count": 2094,
        "percentage_training": 0.1278076171875,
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
        "episode_count": 23,
        "sample_count": 4261,
        "percentage_training": 0.26007080078125,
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
        "sample_count": 2077,
        "percentage_training": 0.12677001953125,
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
        "percentage_training": 0.12420654296875,
        "learner_seats": {
          "0": 3,
          "1": 3,
          "2": 3,
          "3": 2
        },
        "composition_counts": {
          "S_NEW+D0+A": 4,
          "S_OLD+D0+B": 4,
          "S_NEW+D0+C": 3
        }
      },
      "FROZEN_POOL": {
        "episode_count": 25,
        "sample_count": 3666,
        "percentage_training": 0.2237548828125,
        "learner_seats": {
          "0": 6,
          "1": 6,
          "2": 6,
          "3": 7
        },
        "composition_counts": {
          "P0+P0+P0": 7,
          "P1+P1+P1": 6,
          "P2+P2+P2": 6,
          "P0+P1+P2": 6
        }
      }
    }
  },
  "other_decision_samples": 14753,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 0.74634699994931,
  "timed_rollout_ppo_checkpoint_seconds": 179.2937823997927
}
```

#### PILOT s2K

```json
{
  "kind": "PILOT",
  "run": "s2K",
  "samples": 16384,
  "updates": 8,
  "games": 101,
  "roles": 1691,
  "buckets": {
    "ANCHOR_HISTORICAL": 3858,
    "STRATEGIC_DUAL": 2097,
    "MIXED_STRATEGIC_EXPERT": 4430,
    "EXPERT_CONTROL": 2197,
    "CONVERSION_CHALLENGE": 1602,
    "FROZEN_POOL": 2200
  },
  "checkpoint_sha256": "373667D5214B15D8A783DD08E22BF23F635F8467A64D221BCD61D9488156588D",
  "rollout_seconds": 158.7077606000239,
  "ppo_seconds": 19.22786849993281,
  "worker_active_seconds": null,
  "reference_forward_seconds": 0.7285629999823868,
  "objective": {
    "anchor_beta": 0.1,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.0060624829202424735,
    "anchor_loss": 0.0006062483080313541,
    "total_loss": -0.00039438874227926135,
    "policy_loss": -0.0011659477604553103,
    "value_loss": 0.0061355254729278386,
    "entropy": 0.29024522192776203,
    "approx_kl": -1.321649324381724e-05,
    "clip_fraction": 0.0003662109375,
    "grad_norm": 0.19372351001948118,
    "parent_kl_after": 0.006105704349465668
  },
  "full_curriculum_distribution": {
    "total_samples": 16384,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 35,
        "sample_count": 3858,
        "percentage_training": 0.2354736328125,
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
        "episode_count": 12,
        "sample_count": 2097,
        "percentage_training": 0.12799072265625,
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
        "sample_count": 4430,
        "percentage_training": 0.2703857421875,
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
        "episode_count": 12,
        "sample_count": 2197,
        "percentage_training": 0.13409423828125,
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
        "episode_count": 8,
        "sample_count": 1602,
        "percentage_training": 0.0977783203125,
        "learner_seats": {
          "0": 2,
          "1": 2,
          "2": 2,
          "3": 2
        },
        "composition_counts": {
          "S_NEW+D0+A": 3,
          "S_OLD+D0+B": 3,
          "S_NEW+D0+C": 2
        }
      },
      "FROZEN_POOL": {
        "episode_count": 14,
        "sample_count": 2200,
        "percentage_training": 0.13427734375,
        "learner_seats": {
          "0": 4,
          "1": 3,
          "2": 3,
          "3": 4
        },
        "composition_counts": {
          "P0+P0+P0": 4,
          "P1+P1+P1": 4,
          "P2+P2+P2": 3,
          "P0+P1+P2": 3
        }
      }
    }
  },
  "other_decision_samples": 14693,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 0.7613992999540642,
  "timed_rollout_ppo_checkpoint_seconds": 178.69702839991078
}
```

#### FORMAL s0C

```json
{
  "kind": "FORMAL",
  "run": "s0C",
  "samples": 131072,
  "updates": 64,
  "games": 812,
  "roles": 13188,
  "buckets": {
    "ANCHOR_HISTORICAL": 26357,
    "STRATEGIC_DUAL": 20729,
    "MIXED_STRATEGIC_EXPERT": 36594,
    "EXPERT_CONTROL": 10270,
    "CONVERSION_CHALLENGE": 10938,
    "FROZEN_POOL": 26184
  },
  "checkpoint_sha256": "DA1D39CC20B08A46AE6A83699C2F024994F931C1D6B88716D3CFE1F3DA4E72E9",
  "rollout_seconds": 1335.4855557998526,
  "ppo_seconds": 117.6985976001015,
  "worker_active_seconds": null,
  "reference_forward_seconds": 6.5029265999328345,
  "objective": {
    "anchor_beta": 0.0,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.0,
    "anchor_loss": 0.0,
    "total_loss": -0.0020582711877068505,
    "policy_loss": -0.0011174106039106846,
    "value_loss": 0.002910139359300956,
    "entropy": 0.2395930401980877,
    "approx_kl": 0.0004870934808423044,
    "clip_fraction": 0.0013427734375,
    "grad_norm": 0.17846092022955418,
    "parent_kl_after": 0.04646031931042671
  },
  "full_curriculum_distribution": {
    "total_samples": 131072,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 223,
        "sample_count": 26357,
        "percentage_training": 0.20108795166015625,
        "learner_seats": {
          "0": 54,
          "1": 58,
          "2": 55,
          "3": 56
        },
        "composition_counts": {
          "D0+A+B": 32,
          "D0+A+C": 32,
          "D0+B+C": 32,
          "A+B+C": 32,
          "D0+D0+A": 32,
          "D0+D0+B": 32,
          "D0+D0+C": 31
        }
      },
      "STRATEGIC_DUAL": {
        "episode_count": 117,
        "sample_count": 20729,
        "percentage_training": 0.15814971923828125,
        "learner_seats": {
          "0": 27,
          "1": 29,
          "2": 31,
          "3": 30
        },
        "composition_counts": {
          "S_OLD+S_OLD+S_OLD": 20,
          "S_NEW+S_NEW+S_NEW": 20,
          "S_OLD+S_NEW+D0": 20,
          "S_OLD+S_NEW+A": 19,
          "S_OLD+S_NEW+B": 19,
          "S_OLD+S_NEW+C": 19
        }
      },
      "MIXED_STRATEGIC_EXPERT": {
        "episode_count": 197,
        "sample_count": 36594,
        "percentage_training": 0.2791900634765625,
        "learner_seats": {
          "0": 52,
          "1": 48,
          "2": 49,
          "3": 48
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
        "episode_count": 58,
        "sample_count": 10270,
        "percentage_training": 0.0783538818359375,
        "learner_seats": {
          "0": 14,
          "1": 15,
          "2": 14,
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
        "episode_count": 60,
        "sample_count": 10938,
        "percentage_training": 0.0834503173828125,
        "learner_seats": {
          "0": 15,
          "1": 16,
          "2": 14,
          "3": 15
        },
        "composition_counts": {
          "S_NEW+D0+A": 20,
          "S_OLD+D0+B": 20,
          "S_NEW+D0+C": 20
        }
      },
      "FROZEN_POOL": {
        "episode_count": 161,
        "sample_count": 26184,
        "percentage_training": 0.19976806640625,
        "learner_seats": {
          "0": 42,
          "1": 38,
          "2": 41,
          "3": 40
        },
        "composition_counts": {
          "P0+P0+P0": 41,
          "P1+P1+P1": 40,
          "P2+P2+P2": 40,
          "P0+P1+P2": 40
        }
      }
    }
  },
  "other_decision_samples": 117884,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 6.834284099983051,
  "timed_rollout_ppo_checkpoint_seconds": 1460.0184374999371
}
```

#### FORMAL s0K

```json
{
  "kind": "FORMAL",
  "run": "s0K",
  "samples": 131072,
  "updates": 64,
  "games": 816,
  "roles": 13344,
  "buckets": {
    "ANCHOR_HISTORICAL": 25433,
    "STRATEGIC_DUAL": 21019,
    "MIXED_STRATEGIC_EXPERT": 36485,
    "EXPERT_CONTROL": 10303,
    "CONVERSION_CHALLENGE": 11332,
    "FROZEN_POOL": 26500
  },
  "checkpoint_sha256": "930AD8ECDE775CDDDB340B4FAF6DF003CD3DE4C3BE600010FB8BC6113C7CB769",
  "rollout_seconds": 1334.8539046998485,
  "ppo_seconds": 166.73438790033106,
  "worker_active_seconds": null,
  "reference_forward_seconds": 6.525261699978728,
  "objective": {
    "anchor_beta": 0.1,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.021886526374146342,
    "anchor_loss": 0.0021886526665184647,
    "total_loss": 0.0016004372882889584,
    "policy_loss": -0.001353604398900643,
    "value_loss": 0.006047069429769181,
    "entropy": 0.22581451013684273,
    "approx_kl": 0.0007813624615664594,
    "clip_fraction": 0.0030517578125,
    "grad_norm": 0.1736492682248354,
    "parent_kl_after": 0.022576960269361734
  },
  "full_curriculum_distribution": {
    "total_samples": 131072,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 211,
        "sample_count": 25433,
        "percentage_training": 0.19403839111328125,
        "learner_seats": {
          "0": 51,
          "1": 54,
          "2": 52,
          "3": 54
        },
        "composition_counts": {
          "D0+A+B": 31,
          "D0+A+C": 30,
          "D0+B+C": 30,
          "A+B+C": 30,
          "D0+D0+A": 30,
          "D0+D0+B": 30,
          "D0+D0+C": 30
        }
      },
      "STRATEGIC_DUAL": {
        "episode_count": 123,
        "sample_count": 21019,
        "percentage_training": 0.16036224365234375,
        "learner_seats": {
          "0": 31,
          "1": 30,
          "2": 32,
          "3": 30
        },
        "composition_counts": {
          "S_OLD+S_OLD+S_OLD": 21,
          "S_NEW+S_NEW+S_NEW": 21,
          "S_OLD+S_NEW+D0": 21,
          "S_OLD+S_NEW+A": 20,
          "S_OLD+S_NEW+B": 20,
          "S_OLD+S_NEW+C": 20
        }
      },
      "MIXED_STRATEGIC_EXPERT": {
        "episode_count": 200,
        "sample_count": 36485,
        "percentage_training": 0.27835845947265625,
        "learner_seats": {
          "0": 51,
          "1": 48,
          "2": 50,
          "3": 51
        },
        "composition_counts": {
          "S_OLD+SLD_v3+QB_v3": 45,
          "S_NEW+SLD_v3+QB_v3": 23,
          "S_OLD+QB_v3+HHE_v3": 22,
          "S_NEW+QB_v3+HHE_v3": 44,
          "S_OLD+SLD_v3+HHE_v3": 44,
          "S_NEW+SLD_v3+HHE_v3": 22
        }
      },
      "EXPERT_CONTROL": {
        "episode_count": 59,
        "sample_count": 10303,
        "percentage_training": 0.07860565185546875,
        "learner_seats": {
          "0": 15,
          "1": 15,
          "2": 14,
          "3": 15
        },
        "composition_counts": {
          "SLD_v3+QB_v3+HHE_v3": 15,
          "SLD_v3+QB_v3+D0": 15,
          "SLD_v3+HHE_v3+D0": 15,
          "QB_v3+HHE_v3+D0": 14
        }
      },
      "CONVERSION_CHALLENGE": {
        "episode_count": 65,
        "sample_count": 11332,
        "percentage_training": 0.086456298828125,
        "learner_seats": {
          "0": 17,
          "1": 14,
          "2": 17,
          "3": 17
        },
        "composition_counts": {
          "S_NEW+D0+A": 22,
          "S_OLD+D0+B": 22,
          "S_NEW+D0+C": 21
        }
      },
      "FROZEN_POOL": {
        "episode_count": 162,
        "sample_count": 26500,
        "percentage_training": 0.202178955078125,
        "learner_seats": {
          "0": 40,
          "1": 44,
          "2": 40,
          "3": 38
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
  "other_decision_samples": 117728,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 6.6818555999198,
  "timed_rollout_ppo_checkpoint_seconds": 1508.2701482000994
}
```

#### FORMAL s1C

```json
{
  "kind": "FORMAL",
  "run": "s1C",
  "samples": 131072,
  "updates": 64,
  "games": 810,
  "roles": 13184,
  "buckets": {
    "ANCHOR_HISTORICAL": 26699,
    "STRATEGIC_DUAL": 20955,
    "MIXED_STRATEGIC_EXPERT": 35557,
    "EXPERT_CONTROL": 9925,
    "CONVERSION_CHALLENGE": 11022,
    "FROZEN_POOL": 26914
  },
  "checkpoint_sha256": "49E5EDC97A59762623BF100D7F3CFC3FE061531250712342BDB0BBDBBB9C140D",
  "rollout_seconds": 1335.1533212998766,
  "ppo_seconds": 116.1120650001103,
  "worker_active_seconds": null,
  "reference_forward_seconds": 6.4826878002495505,
  "objective": {
    "anchor_beta": 0.0,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.0,
    "anchor_loss": 0.0,
    "total_loss": -0.0035719019069802016,
    "policy_loss": -0.0015429719060193747,
    "value_loss": 0.0029606085154227912,
    "entropy": 0.35092340782284737,
    "approx_kl": 0.0006546866343342117,
    "clip_fraction": 0.002197265625,
    "grad_norm": 0.236205467954278,
    "parent_kl_after": 0.033931401558220387
  },
  "full_curriculum_distribution": {
    "total_samples": 131072,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 223,
        "sample_count": 26699,
        "percentage_training": 0.20369720458984375,
        "learner_seats": {
          "0": 56,
          "1": 57,
          "2": 55,
          "3": 55
        },
        "composition_counts": {
          "D0+A+B": 32,
          "D0+A+C": 32,
          "D0+B+C": 32,
          "A+B+C": 32,
          "D0+D0+A": 32,
          "D0+D0+B": 32,
          "D0+D0+C": 31
        }
      },
      "STRATEGIC_DUAL": {
        "episode_count": 121,
        "sample_count": 20955,
        "percentage_training": 0.15987396240234375,
        "learner_seats": {
          "0": 29,
          "1": 31,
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
        "episode_count": 190,
        "sample_count": 35557,
        "percentage_training": 0.27127838134765625,
        "learner_seats": {
          "0": 48,
          "1": 46,
          "2": 48,
          "3": 48
        },
        "composition_counts": {
          "S_OLD+SLD_v3+QB_v3": 43,
          "S_NEW+SLD_v3+QB_v3": 21,
          "S_OLD+QB_v3+HHE_v3": 21,
          "S_NEW+QB_v3+HHE_v3": 42,
          "S_OLD+SLD_v3+HHE_v3": 42,
          "S_NEW+SLD_v3+HHE_v3": 21
        }
      },
      "EXPERT_CONTROL": {
        "episode_count": 58,
        "sample_count": 9925,
        "percentage_training": 0.07572174072265625,
        "learner_seats": {
          "0": 15,
          "1": 14,
          "2": 14,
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
        "episode_count": 60,
        "sample_count": 11022,
        "percentage_training": 0.0840911865234375,
        "learner_seats": {
          "0": 15,
          "1": 15,
          "2": 15,
          "3": 15
        },
        "composition_counts": {
          "S_NEW+D0+A": 20,
          "S_OLD+D0+B": 20,
          "S_NEW+D0+C": 20
        }
      },
      "FROZEN_POOL": {
        "episode_count": 162,
        "sample_count": 26914,
        "percentage_training": 0.2053375244140625,
        "learner_seats": {
          "0": 41,
          "1": 41,
          "2": 40,
          "3": 40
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
  "other_decision_samples": 117888,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 6.766394799924456,
  "timed_rollout_ppo_checkpoint_seconds": 1458.0317810999113
}
```

#### FORMAL s1K

```json
{
  "kind": "FORMAL",
  "run": "s1K",
  "samples": 131072,
  "updates": 64,
  "games": 819,
  "roles": 13302,
  "buckets": {
    "ANCHOR_HISTORICAL": 26107,
    "STRATEGIC_DUAL": 21789,
    "MIXED_STRATEGIC_EXPERT": 36361,
    "EXPERT_CONTROL": 9920,
    "CONVERSION_CHALLENGE": 10181,
    "FROZEN_POOL": 26714
  },
  "checkpoint_sha256": "AA8A550463C1C197E8C7D84B9CE23668349E9DFE4AEE8D697A205B180D8804A8",
  "rollout_seconds": 1334.102398699848,
  "ppo_seconds": 165.9930654002237,
  "worker_active_seconds": null,
  "reference_forward_seconds": 6.400820099981502,
  "objective": {
    "anchor_beta": 0.1,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.00599377354956232,
    "anchor_loss": 0.0005993773629597854,
    "total_loss": 0.001126070914324373,
    "policy_loss": -0.0009728802251629531,
    "value_loss": 0.0070741304371040314,
    "entropy": 0.20374906063079834,
    "approx_kl": -6.0286474763415754e-05,
    "clip_fraction": 0.0003662109375,
    "grad_norm": 0.19321830663830042,
    "parent_kl_after": 0.00608505099080503
  },
  "full_curriculum_distribution": {
    "total_samples": 131072,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 218,
        "sample_count": 26107,
        "percentage_training": 0.19918060302734375,
        "learner_seats": {
          "0": 53,
          "1": 55,
          "2": 55,
          "3": 55
        },
        "composition_counts": {
          "D0+A+B": 32,
          "D0+A+C": 31,
          "D0+B+C": 31,
          "A+B+C": 31,
          "D0+D0+A": 31,
          "D0+D0+B": 31,
          "D0+D0+C": 31
        }
      },
      "STRATEGIC_DUAL": {
        "episode_count": 131,
        "sample_count": 21789,
        "percentage_training": 0.16623687744140625,
        "learner_seats": {
          "0": 34,
          "1": 33,
          "2": 34,
          "3": 30
        },
        "composition_counts": {
          "S_OLD+S_OLD+S_OLD": 22,
          "S_NEW+S_NEW+S_NEW": 22,
          "S_OLD+S_NEW+D0": 22,
          "S_OLD+S_NEW+A": 22,
          "S_OLD+S_NEW+B": 22,
          "S_OLD+S_NEW+C": 21
        }
      },
      "MIXED_STRATEGIC_EXPERT": {
        "episode_count": 198,
        "sample_count": 36361,
        "percentage_training": 0.27741241455078125,
        "learner_seats": {
          "0": 50,
          "1": 50,
          "2": 48,
          "3": 50
        },
        "composition_counts": {
          "S_OLD+SLD_v3+QB_v3": 44,
          "S_NEW+SLD_v3+QB_v3": 22,
          "S_OLD+QB_v3+HHE_v3": 22,
          "S_NEW+QB_v3+HHE_v3": 44,
          "S_OLD+SLD_v3+HHE_v3": 44,
          "S_NEW+SLD_v3+HHE_v3": 22
        }
      },
      "EXPERT_CONTROL": {
        "episode_count": 57,
        "sample_count": 9920,
        "percentage_training": 0.07568359375,
        "learner_seats": {
          "0": 15,
          "1": 13,
          "2": 14,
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
        "episode_count": 57,
        "sample_count": 10181,
        "percentage_training": 0.07767486572265625,
        "learner_seats": {
          "0": 14,
          "1": 15,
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
        "sample_count": 26714,
        "percentage_training": 0.2038116455078125,
        "learner_seats": {
          "0": 40,
          "1": 40,
          "2": 41,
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
  "other_decision_samples": 117770,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 6.703978200035635,
  "timed_rollout_ppo_checkpoint_seconds": 1506.7994423001073
}
```

#### FORMAL s2C

```json
{
  "kind": "FORMAL",
  "run": "s2C",
  "samples": 131072,
  "updates": 64,
  "games": 825,
  "roles": 13248,
  "buckets": {
    "ANCHOR_HISTORICAL": 26216,
    "STRATEGIC_DUAL": 21211,
    "MIXED_STRATEGIC_EXPERT": 36783,
    "EXPERT_CONTROL": 10259,
    "CONVERSION_CHALLENGE": 9929,
    "FROZEN_POOL": 26674
  },
  "checkpoint_sha256": "AFEECA79F11431AB674765A44BDB1CBC627C1A9276417DAC5B9A624D483D0F9A",
  "rollout_seconds": 1274.8971182000241,
  "ppo_seconds": 108.8651359002688,
  "worker_active_seconds": null,
  "reference_forward_seconds": 5.952435099927243,
  "objective": {
    "anchor_beta": 0.0,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.0,
    "anchor_loss": 0.0,
    "total_loss": -0.001923009054735303,
    "policy_loss": -0.0010428828245494515,
    "value_loss": 0.0044633965590037405,
    "entropy": 0.311182489618659,
    "approx_kl": 0.00041473033888905775,
    "clip_fraction": 0.00146484375,
    "grad_norm": 0.177371671423316,
    "parent_kl_after": 0.07018085941672325
  },
  "full_curriculum_distribution": {
    "total_samples": 131072,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 220,
        "sample_count": 26216,
        "percentage_training": 0.20001220703125,
        "learner_seats": {
          "0": 56,
          "1": 57,
          "2": 52,
          "3": 55
        },
        "composition_counts": {
          "D0+A+B": 32,
          "D0+A+C": 32,
          "D0+B+C": 32,
          "A+B+C": 31,
          "D0+D0+A": 31,
          "D0+D0+B": 31,
          "D0+D0+C": 31
        }
      },
      "STRATEGIC_DUAL": {
        "episode_count": 125,
        "sample_count": 21211,
        "percentage_training": 0.16182708740234375,
        "learner_seats": {
          "0": 32,
          "1": 30,
          "2": 30,
          "3": 33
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
        "episode_count": 203,
        "sample_count": 36783,
        "percentage_training": 0.28063201904296875,
        "learner_seats": {
          "0": 51,
          "1": 51,
          "2": 52,
          "3": 49
        },
        "composition_counts": {
          "S_OLD+SLD_v3+QB_v3": 45,
          "S_NEW+SLD_v3+QB_v3": 23,
          "S_OLD+QB_v3+HHE_v3": 23,
          "S_NEW+QB_v3+HHE_v3": 45,
          "S_OLD+SLD_v3+HHE_v3": 45,
          "S_NEW+SLD_v3+HHE_v3": 22
        }
      },
      "EXPERT_CONTROL": {
        "episode_count": 60,
        "sample_count": 10259,
        "percentage_training": 0.07826995849609375,
        "learner_seats": {
          "0": 15,
          "1": 15,
          "2": 15,
          "3": 15
        },
        "composition_counts": {
          "SLD_v3+QB_v3+HHE_v3": 15,
          "SLD_v3+QB_v3+D0": 15,
          "SLD_v3+HHE_v3+D0": 15,
          "QB_v3+HHE_v3+D0": 15
        }
      },
      "CONVERSION_CHALLENGE": {
        "episode_count": 55,
        "sample_count": 9929,
        "percentage_training": 0.07575225830078125,
        "learner_seats": {
          "0": 14,
          "1": 14,
          "2": 14,
          "3": 13
        },
        "composition_counts": {
          "S_NEW+D0+A": 19,
          "S_OLD+D0+B": 18,
          "S_NEW+D0+C": 18
        }
      },
      "FROZEN_POOL": {
        "episode_count": 166,
        "sample_count": 26674,
        "percentage_training": 0.2035064697265625,
        "learner_seats": {
          "0": 40,
          "1": 40,
          "2": 44,
          "3": 42
        },
        "composition_counts": {
          "P0+P0+P0": 42,
          "P1+P1+P1": 42,
          "P2+P2+P2": 41,
          "P0+P1+P2": 41
        }
      }
    }
  },
  "other_decision_samples": 117824,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 6.4203719001379795,
  "timed_rollout_ppo_checkpoint_seconds": 1390.182626000431
}
```

#### FORMAL s2K

```json
{
  "kind": "FORMAL",
  "run": "s2K",
  "samples": 131072,
  "updates": 64,
  "games": 819,
  "roles": 13301,
  "buckets": {
    "ANCHOR_HISTORICAL": 26811,
    "STRATEGIC_DUAL": 21005,
    "MIXED_STRATEGIC_EXPERT": 37233,
    "EXPERT_CONTROL": 10275,
    "CONVERSION_CHALLENGE": 10280,
    "FROZEN_POOL": 25468
  },
  "checkpoint_sha256": "3AB165735544F0EDF2CAAAB811DD3371FE6E5490C265C6BA3D5D18D1DDF7EDEA",
  "rollout_seconds": 1254.5730489999405,
  "ppo_seconds": 155.05020410008729,
  "worker_active_seconds": null,
  "reference_forward_seconds": 6.006859600485768,
  "objective": {
    "anchor_beta": 0.1,
    "anchor_direction": "PARENT_TO_LEARNER",
    "anchor_temperature": 1.0,
    "anchor_scope": "ALL_LEARNER_ROLLOUT_SAMPLES",
    "reference_checkpoint_sha256": "580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349",
    "reference_config": "configs/ppo_stage_c.json"
  },
  "last_update": {
    "anchor_kl_minibatch": 0.009279338584747165,
    "anchor_loss": 0.0009279338701162487,
    "total_loss": -0.0002567291558079887,
    "policy_loss": -0.000827128766104579,
    "value_loss": 0.004136236078920774,
    "entropy": 0.242565231397748,
    "approx_kl": -0.00011738065563804412,
    "clip_fraction": 0.0001220703125,
    "grad_norm": 0.14134918805211782,
    "parent_kl_after": 0.0088641457259655
  },
  "full_curriculum_distribution": {
    "total_samples": 131072,
    "buckets": {
      "ANCHOR_HISTORICAL": {
        "episode_count": 223,
        "sample_count": 26811,
        "percentage_training": 0.20455169677734375,
        "learner_seats": {
          "0": 56,
          "1": 55,
          "2": 57,
          "3": 55
        },
        "composition_counts": {
          "D0+A+B": 32,
          "D0+A+C": 32,
          "D0+B+C": 32,
          "A+B+C": 32,
          "D0+D0+A": 32,
          "D0+D0+B": 32,
          "D0+D0+C": 31
        }
      },
      "STRATEGIC_DUAL": {
        "episode_count": 119,
        "sample_count": 21005,
        "percentage_training": 0.16025543212890625,
        "learner_seats": {
          "0": 31,
          "1": 31,
          "2": 29,
          "3": 28
        },
        "composition_counts": {
          "S_OLD+S_OLD+S_OLD": 20,
          "S_NEW+S_NEW+S_NEW": 20,
          "S_OLD+S_NEW+D0": 20,
          "S_OLD+S_NEW+A": 20,
          "S_OLD+S_NEW+B": 20,
          "S_OLD+S_NEW+C": 19
        }
      },
      "MIXED_STRATEGIC_EXPERT": {
        "episode_count": 210,
        "sample_count": 37233,
        "percentage_training": 0.28406524658203125,
        "learner_seats": {
          "0": 53,
          "1": 52,
          "2": 52,
          "3": 53
        },
        "composition_counts": {
          "S_OLD+SLD_v3+QB_v3": 47,
          "S_NEW+SLD_v3+QB_v3": 24,
          "S_OLD+QB_v3+HHE_v3": 24,
          "S_NEW+QB_v3+HHE_v3": 46,
          "S_OLD+SLD_v3+HHE_v3": 46,
          "S_NEW+SLD_v3+HHE_v3": 23
        }
      },
      "EXPERT_CONTROL": {
        "episode_count": 59,
        "sample_count": 10275,
        "percentage_training": 0.07839202880859375,
        "learner_seats": {
          "0": 14,
          "1": 15,
          "2": 15,
          "3": 15
        },
        "composition_counts": {
          "SLD_v3+QB_v3+HHE_v3": 15,
          "SLD_v3+QB_v3+D0": 15,
          "SLD_v3+HHE_v3+D0": 15,
          "QB_v3+HHE_v3+D0": 14
        }
      },
      "CONVERSION_CHALLENGE": {
        "episode_count": 56,
        "sample_count": 10280,
        "percentage_training": 0.07843017578125,
        "learner_seats": {
          "0": 14,
          "1": 14,
          "2": 14,
          "3": 14
        },
        "composition_counts": {
          "S_NEW+D0+A": 19,
          "S_OLD+D0+B": 19,
          "S_NEW+D0+C": 18
        }
      },
      "FROZEN_POOL": {
        "episode_count": 156,
        "sample_count": 25468,
        "percentage_training": 0.194305419921875,
        "learner_seats": {
          "0": 38,
          "1": 39,
          "2": 39,
          "3": 40
        },
        "composition_counts": {
          "P0+P0+P0": 39,
          "P1+P1+P1": 39,
          "P2+P2+P2": 39,
          "P0+P1+P2": 39
        }
      }
    }
  },
  "other_decision_samples": 117771,
  "role_distribution_definition": "role selection versus all other learner decisions",
  "checkpoint_seconds": 6.3739268002682365,
  "timed_rollout_ppo_checkpoint_seconds": 1415.997179900296
}
```

## 阶段时间、预算与冻结凭证

### pilot_summary.json

```json
{
  "calibration": {
    "complete": 504,
    "shutdown_seconds": 0.9580283164978027,
    "status": "PASS",
    "total": 504,
    "unknown_timing": false,
    "wall_seconds": 1035.828292131424
  },
  "evaluation_estimates": [
    9667.730726559957,
    10585.527074319834,
    14896.900481
  ],
  "pilot_cycle_seconds": 410.9800952252699,
  "seed_hash": "9A204A0450601164F119DB6770FF029B9F95525A95EECD28845D8F8946AFE02E",
  "source_hash": "DCF2933BE9FEA018D64CC8473213EB76D0BD6AB21E9E23E140CC011C558BD4D2",
  "status": "PASS",
  "waves": [
    {
      "activity_intervals": [
        {
          "ended_at": 1791400730.582842,
          "started_at": 1791400537.6619298
        }
      ],
      "cursors": {
        "s0C": 16384,
        "s0K": 16384,
        "s1C": 16384,
        "s1K": 16384
      },
      "ended_at": 1791400730.6046357,
      "load_seconds": 15.19396720000077,
      "run_ids": [
        "s0C",
        "s0K",
        "s1C",
        "s1K"
      ],
      "started_at": 1791400537.6619291,
      "status": "PASS",
      "unknown_activity_seconds": false,
      "unknown_checkpoint_seconds": false,
      "until_samples": 16384,
      "wall_seconds": 192.9209122657776
    },
    {
      "activity_intervals": [
        {
          "ended_at": 1791400919.3123567,
          "started_at": 1791400733.260989
        }
      ],
      "cursors": {
        "s2C": 16384,
        "s2K": 16384
      },
      "ended_at": 1791400919.3305368,
      "load_seconds": 6.878022799966857,
      "run_ids": [
        "s2C",
        "s2K"
      ],
      "started_at": 1791400733.2609885,
      "status": "PASS",
      "unknown_activity_seconds": false,
      "unknown_checkpoint_seconds": false,
      "until_samples": 16384,
      "wall_seconds": 186.0513677597046
    }
  ]
}
```

### budget.json

```json
{
  "decided_at": 1791401958.513257,
  "decision": {
    "estimated_evaluation_seconds": 14896.900481,
    "estimated_train_seconds": 4445.598022,
    "safety_factor": 1.25,
    "scope": "COMPLETE_EXPERIMENT_NO_WINDOW_FEASIBILITY_GATE",
    "target_samples": 131072
  },
  "pilot_summary_sha256": "17EAD57EF81643A21466AEC7F5A1367FEBACA8AE605AF832E038984FEDC9FC4E",
  "protocol": "stage_f28_parent_policy_anchor_v1",
  "status": "PASS"
}
```

### windows/0002/phase_schedule.json

```json
{
  "evaluation_dispatch_stop_at": 1791425960.6594386,
  "evaluation_finish_at": 1791426860.6594386,
  "g5_reserve_seconds": 4239.340561330318,
  "manifest_hash": "804B090D37A29CC0264E9BF12427E2FB8B5FFA4096D12D4B9402FC39D58043F7",
  "validation_finish_at": 1791431100.0,
  "validation_g1_sha256": "90FDC7B10DEC8267EC409D89B546547249E6892BE820D8A527EF2E67B61D070E",
  "window_hash": "703FF2C81E25B25479668A74900444BBD6562543F21865A25C8BB87FA91E3419",
  "window_id": "0002"
}
```

### calibration_status.json

```json
{
  "complete": 504,
  "shutdown_seconds": 0.9580283164978027,
  "status": "PASS",
  "total": 504,
  "unknown_timing": false,
  "wall_seconds": 1035.828292131424
}
```

### evaluation_status.json

```json
{
  "complete": 4704,
  "shutdown_seconds": 1.2349827289581299,
  "status": "PASS",
  "total": 4704,
  "unknown_timing": false,
  "wall_seconds": 9815.294870615005
}
```

### missing.json

```json
{
  "evaluation": true,
  "g5": true,
  "pilot": true,
  "training": true
}
```

### formal/wave_000065536_s0C_s0K_s1C_s1K.json

```json
{
  "activity_intervals": [
    {
      "ended_at": 1791402753.4884193,
      "started_at": 1791401975.25688
    }
  ],
  "cursors": {
    "s0C": 65536,
    "s0K": 65536,
    "s1C": 65536,
    "s1K": 65536
  },
  "ended_at": 1791402753.5315373,
  "load_seconds": 20.677441200008616,
  "run_ids": [
    "s0C",
    "s0K",
    "s1C",
    "s1K"
  ],
  "started_at": 1791401975.2568796,
  "status": "PASS",
  "unknown_activity_seconds": false,
  "unknown_checkpoint_seconds": false,
  "until_samples": 65536,
  "wall_seconds": 778.2315392494202
}
```

### formal/wave_000065536_s2C_s2K.json

```json
{
  "activity_intervals": [
    {
      "ended_at": 1791403476.528805,
      "started_at": 1791402757.0786488
    }
  ],
  "cursors": {
    "s2C": 65536,
    "s2K": 65536
  },
  "ended_at": 1791403476.556923,
  "load_seconds": 9.10305309999967,
  "run_ids": [
    "s2C",
    "s2K"
  ],
  "started_at": 1791402757.0786483,
  "status": "PASS",
  "unknown_activity_seconds": false,
  "unknown_checkpoint_seconds": false,
  "until_samples": 65536,
  "wall_seconds": 719.450156211853
}
```

### formal/wave_000131072_s0C_s0K_s1C_s1K.json

```json
{
  "activity_intervals": [
    {
      "ended_at": 1791404251.7343907,
      "started_at": 1791403481.9669843
    }
  ],
  "cursors": {
    "s0C": 131072,
    "s0K": 131072,
    "s1C": 131072,
    "s1K": 131072
  },
  "ended_at": 1791404251.7784715,
  "load_seconds": 20.85314419999486,
  "run_ids": [
    "s0C",
    "s0K",
    "s1C",
    "s1K"
  ],
  "started_at": 1791403481.9669828,
  "status": "PASS",
  "unknown_activity_seconds": false,
  "unknown_checkpoint_seconds": false,
  "until_samples": 131072,
  "wall_seconds": 769.767406463623
}
```

### formal/wave_000131072_s2C_s2K.json

```json
{
  "activity_intervals": [
    {
      "ended_at": 1791404977.8685641,
      "started_at": 1791404255.3925388
    }
  ],
  "cursors": {
    "s2C": 131072,
    "s2K": 131072
  },
  "ended_at": 1791404977.8975189,
  "load_seconds": 9.190607300028205,
  "run_ids": [
    "s2C",
    "s2K"
  ],
  "started_at": 1791404255.392538,
  "status": "PASS",
  "unknown_activity_seconds": false,
  "unknown_checkpoint_seconds": false,
  "until_samples": 131072,
  "wall_seconds": 722.4760253429413
}
```

## G1/G5工程证据

### G1

状态：PASS；验收文件SHA：90FDC7B10DEC8267EC409D89B546547249E6892BE820D8A527EF2E67B61D070E。

| 命令 | 退出码 | 实测秒 | 日志SHA |
|---|---:|---:|---|
| C:\Python\Python314\python.exe -m pytest --maxfail=1 -p tests.training.f25_legacy_compat -p tests.training.f27_legacy_web_compat -q --basetemp runs/f27_f28_g1_pytest_tmp -o cache_dir=runs/f28_g1_pytest_cache | 0 | 3332.369781 | 2958F34E2BB8611EB098CD346FF662DD57BEDAE43F99F2ACD9704CA2F17AE9D6 |
| C:\Python\Python314\python.exe -m ruff check src tests scripts validation | 0 | 0.821446 | 82B3E6A6C090A57601D22943BD23FCA9218D1031DBE5A7B754092F9A156B4F18 |
| C:\Python\Python314\python.exe -m ruff format --check scripts/stage_f28.py scripts/train_stage_f28.py scripts/evaluate_stage_f28.py tests/training/test_stage_f28_training.py tests/training/test_stage_f28_evaluation.py tests/training/f25_legacy_compat.py tests/training/f27_legacy_web_compat.py | 0 | 0.303582 | 0321FFFCB91606A42C0A19D8C1121D5C544379D663821FCE616C71A7BB62F6B5 |
| C:\Python\Python314\python.exe -m mypy src --cache-dir runs/f28_g1_mypy_cache | 0 | 37.823764 | EBC452C04843A6E276FCBCB457BB24C28FD326FFD6DBABB8C368B2549602046E |
| C:\Python\Python314\python.exe -m mypy scripts/stage_f28.py scripts/train_stage_f28.py scripts/evaluate_stage_f28.py --follow-imports=silent --cache-dir runs/f28_g1_mypy_cache | 0 | 17.951538 | 281A094C39385B4D7B53E5DB635F52158036861433C2A4975B9039E77A627A24 |
| C:\Python\Python314\python.exe -m compileall -q src scripts tests validation | 0 | 0.290344 | E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855 |
| C:\Python\Python314\python.exe scripts/play_random_games.py --games 10 --seed 0 | 0 | 0.543833 | 98B289718609A1ED2619AA30F2E7A48BBEEB09469B8C163028060B9CF328A9EF |
| C:\Python\Python314\python.exe scripts/validate_cross_process_replay.py --games 2 --seed 0 | 0 | 1.368162 | C6237684F7B6C20F8D470A59DB72531F2977578577FFE1704959255D8EE509ED |

完整pytest输出末尾：

```text
........................................................................ [ 11%]
........................................................................ [ 23%]
........................................................................ [ 35%]
........................................................................ [ 47%]
........................................................................ [ 59%]
........................................................................ [ 71%]
........................................................................ [ 83%]
........................................................................ [ 95%]
..............................                                           [100%]
606 passed in 3330.35s (0:55:30)

```

### G5

状态：PASS；验收文件SHA：9A5144106AC75CA3FABA9DDFED68CF94BF384FC47421852BAB15B66AC7CB7235。

| 命令 | 退出码 | 实测秒 | 日志SHA |
|---|---:|---:|---|
| C:\Python\Python314\python.exe -m pytest --maxfail=1 -p tests.training.f25_legacy_compat -p tests.training.f27_legacy_web_compat -q --basetemp runs/f27_f28_g5_pytest_tmp -o cache_dir=runs/f28_g5_pytest_cache | 0 | 2659.804528 | D4AEDD447872AD7A8114210C24A945D5876B5885D3864E39A0A227322A96E260 |
| C:\Python\Python314\python.exe -m ruff check src tests scripts validation | 0 | 0.297704 | 82B3E6A6C090A57601D22943BD23FCA9218D1031DBE5A7B754092F9A156B4F18 |
| C:\Python\Python314\python.exe -m ruff format --check scripts/stage_f28.py scripts/train_stage_f28.py scripts/evaluate_stage_f28.py tests/training/test_stage_f28_training.py tests/training/test_stage_f28_evaluation.py tests/training/f25_legacy_compat.py tests/training/f27_legacy_web_compat.py | 0 | 0.292482 | 0321FFFCB91606A42C0A19D8C1121D5C544379D663821FCE616C71A7BB62F6B5 |
| C:\Python\Python314\python.exe -m mypy src --cache-dir runs/f28_g5_mypy_cache | 0 | 16.626070 | EBC452C04843A6E276FCBCB457BB24C28FD326FFD6DBABB8C368B2549602046E |
| C:\Python\Python314\python.exe -m mypy scripts/stage_f28.py scripts/train_stage_f28.py scripts/evaluate_stage_f28.py --follow-imports=silent --cache-dir runs/f28_g5_mypy_cache | 0 | 13.967329 | 281A094C39385B4D7B53E5DB635F52158036861433C2A4975B9039E77A627A24 |
| C:\Python\Python314\python.exe -m compileall -q src scripts tests validation | 0 | 0.291164 | E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855 |
| C:\Python\Python314\python.exe scripts/play_random_games.py --games 10 --seed 0 | 0 | 0.565399 | 98B289718609A1ED2619AA30F2E7A48BBEEB09469B8C163028060B9CF328A9EF |
| C:\Python\Python314\python.exe scripts/validate_cross_process_replay.py --games 2 --seed 0 | 0 | 1.150379 | C6237684F7B6C20F8D470A59DB72531F2977578577FFE1704959255D8EE509ED |

完整pytest输出末尾：

```text
........................................................................ [ 11%]
........................................................................ [ 23%]
........................................................................ [ 35%]
........................................................................ [ 47%]
........................................................................ [ 59%]
........................................................................ [ 71%]
........................................................................ [ 83%]
........................................................................ [ 95%]
..............................                                           [100%]
606 passed in 2658.21s (0:44:18)

```

### 保留的工程尝试

早期错误/取消不会计为生产update，失败日志和源码身份不删除。历史兼容插件的用例及鉴真范围没有扩大。

本窗口源码普通推送实际成功；备份辅助程序及其监督器因嵌套进程登记归属冲突退出，
原错误、推送日志与真实退出凭证保留。随后一次限时只读ls-remote核验确认远程完整commit，
补充所有相关维护进程已退出的清理凭证，remote_backup_source为SYNCED。
忽略目录维护程序改用一致监督者归属与独立维护watchdog，普通、嵌套及交付监督probe通过；
已冻结的训练/评测代码与科学身份保持原验收哈希，该维护异常不计生产update。

- checkpoint_static_1.json：exit_code=0，seconds=32.33587980270386，log_sha256=C85C1B5309FE2D721C7EB7C249916D25D3C164B6FF1E1030320004E16448430B。
- targeted_fast_1.json：exit_code=1，seconds=2.2035865783691406，log_sha256=039C3656304AF7CA2578CDB65D400924E21D70FC45B3CD15C7FB4F342B759856。
- targeted_fast_2.json：exit_code=1，seconds=7.9583740234375，log_sha256=26FB30B1FD8CE9EE9ADC46A48C09F85293E67104BF2FA3EEF2CBF8D5046CBB08。
- targeted_fast_3.json：exit_code=0，seconds=54.86780834197998，log_sha256=18531035912D018E7F15158711B27C0D10A58315E84D8AC5B9BF1672732B8EBB。
- targeted_full_1.json：exit_code=0，seconds=618.6216928958893，log_sha256=DD5A4DCB02BB3D72EB89E404DBFBCD608A97B463C5A0C8902F86DDB2D292243A。
- types_1.json：exit_code=1，seconds=16.515188694000244，log_sha256=A868501325B0B50884E2AE5C758E32F5DA48590DB75694B2C0358E4D7C077FCC。
- types_2.json：exit_code=0，seconds=1.1589245796203613，log_sha256=281A094C39385B4D7B53E5DB635F52158036861433C2A4975B9039E77A627A24。
- window2_maintenance_guard_probe.json：exit_code=0，seconds=0.329439640045166，log_sha256=2A0FD48F72909B211026C71DCC0FB9B5344B40509E3865809C7E4624CB5732D9。
- window2_maintenance_owner_probe.json：exit_code=0，seconds=3.8300278186798096，log_sha256=A50BFA4E77BAACC02C79300F4FCD7E651B10A0FDB3383026E288AD45D2A1A6B4。
- window2_source_backup.json：exit_code=1，seconds=2.952254056930542，log_sha256=F1FAC56B7E2A86CB9A7060786906047E798638CC5CDF94511DF3576C8B4FEE6B。
- window2_source_remote_verify.json：exit_code=0，seconds=1.6014118194580078，log_sha256=70097115FF0535016C96BC59A93C96A86F95F445EE04D1EE970257C0B3D193AF。
- window2_temp_regression.json：exit_code=0，seconds=4.222172737121582，log_sha256=669DF6A71B021991C1FF175B4F214D914D2DC1B37A278F9BF80BCE85E7F22921。

## 完整统计与门槛

三训练重复×24新seed交叉bootstrap10,000次，seed28028；四座位先配对平均，桌型等权。
父模型的三次引用不增加独立训练重复；以下为边际95%区间，不是同时95%置信带。

### C_minus_PARENT

- 22桌保留排名：-0.059028 [-0.108432, -0.017203]
- 六POOL桌排名：+0.821181 [+0.572902, +1.019097]
- 28桌宏平均排名：+0.129588 [+0.086682, +0.175595]
- 逐重复保留：[-0.02462121212121212, -0.09659090909090909, -0.05587121212121212]
- 逐重复POOL：[0.5434027777777778, 0.9340277777777778, 0.9861111111111112]

| 桌型 | 排名改善及95%区间 | 第一组比例差及95%区间 |
|---|---|---|
| D01 | +0.284722 [+0.104167, +0.427083] | +0.295139 [+0.163194, +0.409722] |
| D02 | +0.878472 [+0.659722, +1.086892] | +0.524306 [+0.406250, +0.642448] |
| D03 | +1.270833 [+1.083333, +1.413194] | +0.607639 [+0.527778, +0.677083] |
| H01 | +0.375000 [+0.093750, +0.677083] | +0.163194 [+0.031250, +0.302083] |
| H02 | +1.090278 [+0.673611, +1.448003] | +0.506944 [+0.336806, +0.656250] |
| H03 | +1.027778 [+0.406163, +1.538194] | +0.395833 [+0.145833, +0.593750] |
| M10_S_NEW_QB_HHE | +0.013889 [-0.204948, +0.211806] | +0.006944 [-0.111111, +0.114583] |
| M11_S_OLD_SLD_HHE | +0.013889 [-0.170139, +0.177083] | +0.013889 [-0.111111, +0.135417] |
| M12_S_NEW_SLD_HHE | -0.065972 [-0.315972, +0.180556] | -0.003472 [-0.177083, +0.156250] |
| M13_EXPERT_TRIPLE | -0.104167 [-0.270833, +0.034809] | -0.086806 [-0.208333, +0.017361] |
| M1_RRR | +0.006944 [-0.013889, +0.031250] | +0.006944 [-0.013889, +0.031250] |
| M2_SSS | -0.135417 [-0.395833, +0.135417] | -0.020833 [-0.159722, +0.125000] |
| M3_D0_3 | -0.017361 [-0.111111, +0.069444] | -0.013889 [-0.097222, +0.069444] |
| M4_ABC | -0.017361 [-0.062500, +0.000000] | -0.013889 [-0.048611, +0.000000] |
| M5_S_OLD_D0_A | +0.010417 [-0.104167, +0.135417] | +0.041667 [-0.041667, +0.125000] |
| M6_S_NEW_D0_A | +0.017361 [-0.156250, +0.180556] | +0.024306 [-0.076389, +0.125000] |
| M7_S_OLD_SLD_QB | -0.017361 [-0.187587, +0.159722] | -0.006944 [-0.104167, +0.093750] |
| M8_S_NEW_SLD_QB | -0.041667 [-0.211806, +0.135417] | +0.010417 [-0.111111, +0.135417] |
| M9_S_OLD_QB_HHE | +0.013889 [-0.177083, +0.222222] | -0.010417 [-0.114583, +0.104167] |
| X01 | -0.416667 [-0.677083, -0.166667] | -0.225694 [-0.375000, -0.083333] |
| X02 | -0.034722 [-0.184028, +0.111111] | -0.017361 [-0.118056, +0.076389] |
| X03 | +0.072917 [-0.135417, +0.239583] | +0.034722 [-0.086806, +0.145833] |
| X04 | -0.149306 [-0.295139, -0.010417] | -0.104167 [-0.208333, +0.000000] |
| X05 | -0.197917 [-0.423611, -0.006944] | -0.121528 [-0.281250, +0.024306] |
| X06 | -0.069444 [-0.270833, +0.118056] | -0.079861 [-0.204948, +0.041667] |
| X07 | -0.020833 [-0.138889, +0.093750] | -0.010417 [-0.100694, +0.072917] |
| X08 | -0.107639 [-0.218837, +0.017361] | -0.065972 [-0.156250, +0.031250] |
| X09 | -0.052083 [-0.180556, +0.069444] | -0.045139 [-0.138889, +0.038194] |
### K_minus_C

- 22桌保留排名：+0.037405 [-0.044038, +0.115061]
- 六POOL桌排名：-0.034722 [-0.154514, +0.076389]
- 28桌宏平均排名：+0.021949 [-0.030881, +0.079365]
- 逐重复保留：[-0.05113636363636364, 0.10984848484848485, 0.05350378787878788]
- 逐重复POOL：[0.0625, -0.034722222222222224, -0.13194444444444445]

| 桌型 | 排名改善及95%区间 | 第一组比例差及95%区间 |
|---|---|---|
| D01 | -0.107639 [-0.288194, +0.052083] | -0.086806 [-0.222222, +0.048611] |
| D02 | +0.034722 [-0.062500, +0.128472] | +0.024306 [-0.048611, +0.097222] |
| D03 | -0.003472 [-0.138889, +0.128472] | +0.003472 [-0.111111, +0.104167] |
| H01 | +0.059028 [-0.190972, +0.312500] | -0.006944 [-0.138889, +0.118056] |
| H02 | -0.184028 [-0.475694, +0.114583] | -0.034722 [-0.173698, +0.114583] |
| H03 | -0.006944 [-0.260417, +0.291667] | -0.006944 [-0.111111, +0.107639] |
| M10_S_NEW_QB_HHE | +0.034722 [-0.166667, +0.260417] | +0.017361 [-0.118056, +0.156250] |
| M11_S_OLD_SLD_HHE | -0.010417 [-0.184028, +0.170139] | -0.003472 [-0.114583, +0.104167] |
| M12_S_NEW_SLD_HHE | +0.034722 [-0.166667, +0.239583] | +0.024306 [-0.114583, +0.156250] |
| M13_EXPERT_TRIPLE | +0.052083 [-0.149306, +0.232639] | +0.024306 [-0.100694, +0.145833] |
| M1_RRR | +0.003472 [+0.000000, +0.020833] | +0.003472 [+0.000000, +0.020833] |
| M2_SSS | -0.059028 [-0.378472, +0.263976] | -0.010417 [-0.170139, +0.156250] |
| M3_D0_3 | -0.031250 [-0.152778, +0.083333] | -0.024306 [-0.135417, +0.076389] |
| M4_ABC | +0.013889 [-0.013889, +0.062500] | +0.010417 [-0.013889, +0.045139] |
| M5_S_OLD_D0_A | -0.031250 [-0.149306, +0.093750] | -0.031250 [-0.114583, +0.048611] |
| M6_S_NEW_D0_A | +0.017361 [-0.131944, +0.152778] | +0.027778 [-0.062500, +0.114583] |
| M7_S_OLD_SLD_QB | -0.003472 [-0.204861, +0.204861] | +0.000000 [-0.125000, +0.125000] |
| M8_S_NEW_SLD_QB | +0.052083 [-0.100694, +0.204861] | +0.020833 [-0.083333, +0.125000] |
| M9_S_OLD_QB_HHE | +0.131944 [-0.083333, +0.329861] | +0.093750 [-0.031250, +0.218750] |
| X01 | +0.201389 [-0.135417, +0.531250] | +0.107639 [-0.093750, +0.288194] |
| X02 | -0.059028 [-0.250000, +0.107639] | -0.038194 [-0.145833, +0.065972] |
| X03 | +0.048611 [-0.086892, +0.225694] | +0.006944 [-0.083333, +0.111111] |
| X04 | +0.118056 [+0.010417, +0.246528] | +0.065972 [-0.020833, +0.156250] |
| X05 | +0.177083 [-0.010417, +0.388889] | +0.114583 [-0.017361, +0.263889] |
| X06 | +0.069444 [-0.180556, +0.302083] | +0.059028 [-0.062500, +0.177083] |
| X07 | +0.027778 [-0.083333, +0.135417] | +0.017361 [-0.062500, +0.097222] |
| X08 | +0.024306 [-0.135417, +0.166667] | +0.020833 [-0.090278, +0.125000] |
| X09 | +0.010417 [-0.163194, +0.201389] | +0.027778 [-0.097222, +0.166667] |
### K_minus_PARENT

- 22桌保留排名：-0.021622 [-0.072917, +0.023990]
- 六POOL桌排名：+0.786458 [+0.621528, +0.940394]
- 28桌宏平均排名：+0.151538 [+0.079613, +0.212798]
- 逐重复保留：[-0.07575757575757576, 0.013257575757575758, -0.0023674242424242425]
- 逐重复POOL：[0.6059027777777778, 0.8993055555555556, 0.8541666666666666]

| 桌型 | 排名改善及95%区间 | 第一组比例差及95%区间 |
|---|---|---|
| D01 | +0.177083 [+0.013889, +0.354167] | +0.208333 [+0.090278, +0.343750] |
| D02 | +0.913194 [+0.687500, +1.131944] | +0.548611 [+0.409722, +0.680556] |
| D03 | +1.267361 [+1.093663, +1.413194] | +0.611111 [+0.479167, +0.704861] |
| H01 | +0.434028 [+0.204861, +0.684028] | +0.156250 [+0.059028, +0.260417] |
| H02 | +0.906250 [+0.555469, +1.274306] | +0.472222 [+0.302083, +0.628472] |
| H03 | +1.020833 [+0.572917, +1.399306] | +0.388889 [+0.194444, +0.545139] |
| M10_S_NEW_QB_HHE | +0.048611 [-0.097309, +0.180556] | +0.024306 [-0.076389, +0.111111] |
| M11_S_OLD_SLD_HHE | +0.003472 [-0.156250, +0.156250] | +0.010417 [-0.083333, +0.104167] |
| M12_S_NEW_SLD_HHE | -0.031250 [-0.229167, +0.170139] | +0.020833 [-0.100694, +0.145833] |
| M13_EXPERT_TRIPLE | -0.052083 [-0.194444, +0.093750] | -0.062500 [-0.166667, +0.041667] |
| M1_RRR | +0.010417 [+0.000000, +0.031250] | +0.010417 [+0.000000, +0.031250] |
| M2_SSS | -0.194444 [-0.451389, +0.031250] | -0.031250 [-0.149306, +0.079861] |
| M3_D0_3 | -0.048611 [-0.142361, +0.041667] | -0.038194 [-0.125087, +0.048611] |
| M4_ABC | -0.003472 [-0.020833, +0.000000] | -0.003472 [-0.020833, +0.000000] |
| M5_S_OLD_D0_A | -0.020833 [-0.131944, +0.104167] | +0.010417 [-0.062500, +0.086806] |
| M6_S_NEW_D0_A | +0.034722 [-0.104167, +0.173611] | +0.052083 [-0.045139, +0.145833] |
| M7_S_OLD_SLD_QB | -0.020833 [-0.187500, +0.145833] | -0.006944 [-0.111111, +0.107639] |
| M8_S_NEW_SLD_QB | +0.010417 [-0.197917, +0.208333] | +0.031250 [-0.114583, +0.163194] |
| M9_S_OLD_QB_HHE | +0.145833 [-0.003472, +0.309028] | +0.083333 [-0.003472, +0.180556] |
| X01 | -0.215278 [-0.395833, -0.041667] | -0.118056 [-0.250000, +0.013889] |
| X02 | -0.093750 [-0.253472, +0.045139] | -0.055556 [-0.152778, +0.034722] |
| X03 | +0.121528 [+0.006944, +0.229167] | +0.041667 [-0.041667, +0.118056] |
| X04 | -0.031250 [-0.118142, +0.055556] | -0.038194 [-0.107639, +0.034722] |
| X05 | -0.020833 [-0.173611, +0.128472] | -0.006944 [-0.111111, +0.100694] |
| X06 | +0.000000 [-0.177083, +0.177083] | -0.020833 [-0.114583, +0.076389] |
| X07 | +0.006944 [-0.072917, +0.083333] | +0.006944 [-0.055556, +0.069444] |
| X08 | -0.083333 [-0.218750, +0.041667] | -0.045139 [-0.145833, +0.052083] |
| X09 | -0.041667 [-0.190972, +0.104167] | -0.017361 [-0.114583, +0.083333] |

### 固定门槛

- 22桌主改善>=0.10且下界>0：FAIL。
- 至少两重复正且全>=-0.10：PASS。
- K-PARENT六POOL收益：PASS。
- K-C六POOL下界>=-0.10：FAIL。
- 六保护桌逐桌双指标：FAIL。
- 全部28桌排名点>=-0.10：FAIL。
- 宏平均排名下界>=0：PASS。

M2单列：K−PARENT排名 -0.194444 [-0.451389, +0.031250]；第一组差 -0.031250 [-0.149306, +0.079861]。

### 七模型全部28桌绝对表现

| 模型 | 桌型 | 平均排名 | 第一组比例 | 平均终局分数 | 平均分差 | seeds / games |
|---|---|---:|---:|---:|---:|---|
| PARENT | D01 | 1.510417 | 0.510417 | 14.145833 | -1.572917 | 24 / 96 |
| PARENT | D02 | 2.083333 | 0.333333 | 17.208333 | -3.656250 | 24 / 96 |
| PARENT | D03 | 2.500000 | 0.250000 | 15.843750 | -4.864583 | 24 / 96 |
| PARENT | H01 | 2.416667 | 0.177083 | 12.802083 | -6.520833 | 24 / 96 |
| PARENT | H02 | 2.770833 | 0.125000 | 10.354167 | -4.229167 | 24 / 96 |
| PARENT | H03 | 2.739583 | 0.239583 | 10.333333 | -3.885417 | 24 / 96 |
| PARENT | M10_S_NEW_QB_HHE | 1.552083 | 0.572917 | 41.145833 | -2.781250 | 24 / 96 |
| PARENT | M11_S_OLD_SLD_HHE | 1.635417 | 0.562500 | 44.218750 | -3.072917 | 24 / 96 |
| PARENT | M12_S_NEW_SLD_HHE | 1.645833 | 0.520833 | 43.968750 | -2.468750 | 24 / 96 |
| PARENT | M13_EXPERT_TRIPLE | 1.270833 | 0.802083 | 45.427083 | -1.312500 | 24 / 96 |
| PARENT | M1_RRR | 1.010417 | 0.989583 | 41.750000 | -0.010417 | 24 / 96 |
| PARENT | M2_SSS | 2.010417 | 0.385417 | 39.531250 | -5.343750 | 24 / 96 |
| PARENT | M3_D0_3 | 1.093750 | 0.906250 | 12.125000 | -0.156250 | 24 / 96 |
| PARENT | M4_ABC | 1.000000 | 1.000000 | 21.979167 | 0.000000 | 24 / 96 |
| PARENT | M5_S_OLD_D0_A | 1.895833 | 0.208333 | 39.656250 | -8.375000 | 24 / 96 |
| PARENT | M6_S_NEW_D0_A | 1.937500 | 0.187500 | 39.677083 | -9.000000 | 24 / 96 |
| PARENT | M7_S_OLD_SLD_QB | 1.645833 | 0.583333 | 45.562500 | -3.395833 | 24 / 96 |
| PARENT | M8_S_NEW_SLD_QB | 1.593750 | 0.562500 | 45.125000 | -2.468750 | 24 / 96 |
| PARENT | M9_S_OLD_QB_HHE | 1.552083 | 0.604167 | 40.468750 | -2.791667 | 24 / 96 |
| PARENT | X01 | 1.270833 | 0.812500 | 47.416667 | -1.104167 | 24 / 96 |
| PARENT | X02 | 1.270833 | 0.812500 | 47.802083 | -0.708333 | 24 / 96 |
| PARENT | X03 | 1.437500 | 0.687500 | 40.593750 | -1.645833 | 24 / 96 |
| PARENT | X04 | 1.187500 | 0.843750 | 51.312500 | -0.864583 | 24 / 96 |
| PARENT | X05 | 1.364583 | 0.718750 | 45.104167 | -1.791667 | 24 / 96 |
| PARENT | X06 | 1.395833 | 0.739583 | 47.229167 | -2.750000 | 24 / 96 |
| PARENT | X07 | 1.187500 | 0.843750 | 45.187500 | -0.697917 | 24 / 96 |
| PARENT | X08 | 1.322917 | 0.739583 | 43.604167 | -1.843750 | 24 / 96 |
| PARENT | X09 | 1.197917 | 0.843750 | 41.770833 | -0.562500 | 24 / 96 |
| s0C | D01 | 1.364583 | 0.708333 | 15.937500 | -0.989583 | 24 / 96 |
| s0C | D02 | 1.333333 | 0.802083 | 24.093750 | -1.208333 | 24 / 96 |
| s0C | D03 | 1.406250 | 0.802083 | 25.437500 | -1.447917 | 24 / 96 |
| s0C | H01 | 2.218750 | 0.239583 | 13.354167 | -6.645833 | 24 / 96 |
| s0C | H02 | 2.072917 | 0.500000 | 15.458333 | -3.031250 | 24 / 96 |
| s0C | H03 | 2.364583 | 0.375000 | 14.333333 | -3.197917 | 24 / 96 |
| s0C | M10_S_NEW_QB_HHE | 1.468750 | 0.625000 | 43.104167 | -2.947917 | 24 / 96 |
| s0C | M11_S_OLD_SLD_HHE | 1.677083 | 0.531250 | 42.822917 | -2.885417 | 24 / 96 |
| s0C | M12_S_NEW_SLD_HHE | 1.822917 | 0.458333 | 43.427083 | -3.822917 | 24 / 96 |
| s0C | M13_EXPERT_TRIPLE | 1.291667 | 0.750000 | 46.583333 | -1.531250 | 24 / 96 |
| s0C | M1_RRR | 1.000000 | 1.000000 | 47.750000 | 0.000000 | 24 / 96 |
| s0C | M2_SSS | 2.104167 | 0.395833 | 38.489583 | -6.125000 | 24 / 96 |
| s0C | M3_D0_3 | 1.166667 | 0.843750 | 12.520833 | -0.177083 | 24 / 96 |
| s0C | M4_ABC | 1.000000 | 1.000000 | 23.135417 | 0.000000 | 24 / 96 |
| s0C | M5_S_OLD_D0_A | 1.875000 | 0.281250 | 42.895833 | -8.343750 | 24 / 96 |
| s0C | M6_S_NEW_D0_A | 1.916667 | 0.197917 | 45.625000 | -9.156250 | 24 / 96 |
| s0C | M7_S_OLD_SLD_QB | 1.677083 | 0.583333 | 45.177083 | -3.427083 | 24 / 96 |
| s0C | M8_S_NEW_SLD_QB | 1.677083 | 0.552083 | 45.354167 | -3.395833 | 24 / 96 |
| s0C | M9_S_OLD_QB_HHE | 1.468750 | 0.645833 | 41.333333 | -2.541667 | 24 / 96 |
| s0C | X01 | 1.468750 | 0.687500 | 46.406250 | -1.895833 | 24 / 96 |
| s0C | X02 | 1.229167 | 0.833333 | 49.635417 | -0.812500 | 24 / 96 |
| s0C | X03 | 1.322917 | 0.750000 | 40.635417 | -1.312500 | 24 / 96 |
| s0C | X04 | 1.270833 | 0.770833 | 50.343750 | -1.500000 | 24 / 96 |
| s0C | X05 | 1.489583 | 0.604167 | 45.906250 | -2.291667 | 24 / 96 |
| s0C | X06 | 1.333333 | 0.718750 | 49.020833 | -1.958333 | 24 / 96 |
| s0C | X07 | 1.177083 | 0.864583 | 47.229167 | -0.479167 | 24 / 96 |
| s0C | X08 | 1.385417 | 0.718750 | 44.312500 | -2.145833 | 24 / 96 |
| s0C | X09 | 1.197917 | 0.843750 | 44.354167 | -0.760417 | 24 / 96 |
| s0K | D01 | 1.406250 | 0.656250 | 15.343750 | -1.041667 | 24 / 96 |
| s0K | D02 | 1.312500 | 0.791667 | 23.635417 | -1.333333 | 24 / 96 |
| s0K | D03 | 1.395833 | 0.729167 | 22.291667 | -1.333333 | 24 / 96 |
| s0K | H01 | 1.947917 | 0.343750 | 12.770833 | -4.041667 | 24 / 96 |
| s0K | H02 | 2.177083 | 0.427083 | 13.208333 | -3.197917 | 24 / 96 |
| s0K | H03 | 2.145833 | 0.427083 | 13.145833 | -2.822917 | 24 / 96 |
| s0K | M10_S_NEW_QB_HHE | 1.552083 | 0.572917 | 42.666667 | -2.677083 | 24 / 96 |
| s0K | M11_S_OLD_SLD_HHE | 1.708333 | 0.552083 | 43.489583 | -3.229167 | 24 / 96 |
| s0K | M12_S_NEW_SLD_HHE | 1.760417 | 0.500000 | 42.802083 | -3.562500 | 24 / 96 |
| s0K | M13_EXPERT_TRIPLE | 1.447917 | 0.656250 | 44.781250 | -2.302083 | 24 / 96 |
| s0K | M1_RRR | 1.000000 | 1.000000 | 44.177083 | 0.000000 | 24 / 96 |
| s0K | M2_SSS | 2.260417 | 0.354167 | 38.333333 | -6.135417 | 24 / 96 |
| s0K | M3_D0_3 | 1.093750 | 0.916667 | 14.125000 | -0.104167 | 24 / 96 |
| s0K | M4_ABC | 1.000000 | 1.000000 | 21.364583 | 0.000000 | 24 / 96 |
| s0K | M5_S_OLD_D0_A | 1.854167 | 0.218750 | 41.135417 | -9.250000 | 24 / 96 |
| s0K | M6_S_NEW_D0_A | 1.864583 | 0.218750 | 43.697917 | -9.010417 | 24 / 96 |
| s0K | M7_S_OLD_SLD_QB | 1.802083 | 0.500000 | 44.770833 | -3.916667 | 24 / 96 |
| s0K | M8_S_NEW_SLD_QB | 1.687500 | 0.500000 | 44.489583 | -3.041667 | 24 / 96 |
| s0K | M9_S_OLD_QB_HHE | 1.500000 | 0.656250 | 42.927083 | -2.385417 | 24 / 96 |
| s0K | X01 | 1.635417 | 0.572917 | 43.822917 | -2.052083 | 24 / 96 |
| s0K | X02 | 1.458333 | 0.708333 | 47.354167 | -1.843750 | 24 / 96 |
| s0K | X03 | 1.322917 | 0.718750 | 39.656250 | -1.520833 | 24 / 96 |
| s0K | X04 | 1.208333 | 0.812500 | 50.656250 | -0.781250 | 24 / 96 |
| s0K | X05 | 1.427083 | 0.687500 | 46.239583 | -2.687500 | 24 / 96 |
| s0K | X06 | 1.541667 | 0.656250 | 46.364583 | -3.041667 | 24 / 96 |
| s0K | X07 | 1.187500 | 0.843750 | 44.083333 | -1.000000 | 24 / 96 |
| s0K | X08 | 1.489583 | 0.656250 | 44.531250 | -2.572917 | 24 / 96 |
| s0K | X09 | 1.343750 | 0.750000 | 42.312500 | -1.322917 | 24 / 96 |
| s1C | D01 | 1.187500 | 0.812500 | 17.031250 | -0.468750 | 24 / 96 |
| s1C | D02 | 1.125000 | 0.895833 | 25.052083 | -0.468750 | 24 / 96 |
| s1C | D03 | 1.104167 | 0.916667 | 25.875000 | -0.406250 | 24 / 96 |
| s1C | H01 | 2.072917 | 0.322917 | 14.760417 | -5.427083 | 24 / 96 |
| s1C | H02 | 1.541667 | 0.625000 | 16.375000 | -1.239583 | 24 / 96 |
| s1C | H03 | 1.385417 | 0.760417 | 18.854167 | -0.822917 | 24 / 96 |
| s1C | M10_S_NEW_QB_HHE | 1.687500 | 0.500000 | 41.468750 | -3.697917 | 24 / 96 |
| s1C | M11_S_OLD_SLD_HHE | 1.625000 | 0.593750 | 43.354167 | -3.041667 | 24 / 96 |
| s1C | M12_S_NEW_SLD_HHE | 1.760417 | 0.447917 | 41.927083 | -3.302083 | 24 / 96 |
| s1C | M13_EXPERT_TRIPLE | 1.458333 | 0.645833 | 44.572917 | -2.125000 | 24 / 96 |
| s1C | M1_RRR | 1.000000 | 1.000000 | 39.843750 | 0.000000 | 24 / 96 |
| s1C | M2_SSS | 2.354167 | 0.250000 | 38.520833 | -6.250000 | 24 / 96 |
| s1C | M3_D0_3 | 1.104167 | 0.895833 | 12.145833 | -0.114583 | 24 / 96 |
| s1C | M4_ABC | 1.010417 | 0.989583 | 21.989583 | -0.010417 | 24 / 96 |
| s1C | M5_S_OLD_D0_A | 1.864583 | 0.250000 | 39.062500 | -6.166667 | 24 / 96 |
| s1C | M6_S_NEW_D0_A | 1.843750 | 0.260417 | 39.031250 | -6.229167 | 24 / 96 |
| s1C | M7_S_OLD_SLD_QB | 1.708333 | 0.552083 | 45.000000 | -3.208333 | 24 / 96 |
| s1C | M8_S_NEW_SLD_QB | 1.625000 | 0.562500 | 44.802083 | -3.197917 | 24 / 96 |
| s1C | M9_S_OLD_QB_HHE | 1.635417 | 0.531250 | 41.937500 | -3.166667 | 24 / 96 |
| s1C | X01 | 1.677083 | 0.614583 | 44.604167 | -2.479167 | 24 / 96 |
| s1C | X02 | 1.333333 | 0.791667 | 46.979167 | -1.208333 | 24 / 96 |
| s1C | X03 | 1.510417 | 0.635417 | 41.250000 | -2.583333 | 24 / 96 |
| s1C | X04 | 1.385417 | 0.708333 | 48.385417 | -1.958333 | 24 / 96 |
| s1C | X05 | 1.447917 | 0.708333 | 45.750000 | -2.270833 | 24 / 96 |
| s1C | X06 | 1.583333 | 0.593750 | 45.572917 | -2.520833 | 24 / 96 |
| s1C | X07 | 1.250000 | 0.802083 | 44.166667 | -0.885417 | 24 / 96 |
| s1C | X08 | 1.416667 | 0.666667 | 43.260417 | -1.520833 | 24 / 96 |
| s1C | X09 | 1.322917 | 0.750000 | 41.968750 | -1.562500 | 24 / 96 |
| s1K | D01 | 1.177083 | 0.833333 | 18.708333 | -0.468750 | 24 / 96 |
| s1K | D02 | 1.104167 | 0.916667 | 26.812500 | -0.354167 | 24 / 96 |
| s1K | D03 | 1.177083 | 0.916667 | 26.625000 | -0.666667 | 24 / 96 |
| s1K | H01 | 2.093750 | 0.291667 | 14.697917 | -4.614583 | 24 / 96 |
| s1K | H02 | 1.552083 | 0.729167 | 20.375000 | -1.520833 | 24 / 96 |
| s1K | H03 | 1.520833 | 0.729167 | 19.708333 | -1.156250 | 24 / 96 |
| s1K | M10_S_NEW_QB_HHE | 1.447917 | 0.635417 | 42.750000 | -2.333333 | 24 / 96 |
| s1K | M11_S_OLD_SLD_HHE | 1.562500 | 0.604167 | 44.270833 | -2.479167 | 24 / 96 |
| s1K | M12_S_NEW_SLD_HHE | 1.635417 | 0.562500 | 44.458333 | -2.427083 | 24 / 96 |
| s1K | M13_EXPERT_TRIPLE | 1.291667 | 0.750000 | 45.375000 | -1.260417 | 24 / 96 |
| s1K | M1_RRR | 1.000000 | 1.000000 | 43.479167 | 0.000000 | 24 / 96 |
| s1K | M2_SSS | 2.072917 | 0.406250 | 39.000000 | -5.541667 | 24 / 96 |
| s1K | M3_D0_3 | 1.166667 | 0.843750 | 12.645833 | -0.270833 | 24 / 96 |
| s1K | M4_ABC | 1.010417 | 0.989583 | 22.656250 | 0.000000 | 24 / 96 |
| s1K | M5_S_OLD_D0_A | 1.968750 | 0.218750 | 41.947917 | -8.375000 | 24 / 96 |
| s1K | M6_S_NEW_D0_A | 1.906250 | 0.270833 | 42.739583 | -8.895833 | 24 / 96 |
| s1K | M7_S_OLD_SLD_QB | 1.541667 | 0.666667 | 46.302083 | -2.468750 | 24 / 96 |
| s1K | M8_S_NEW_SLD_QB | 1.500000 | 0.645833 | 46.354167 | -2.364583 | 24 / 96 |
| s1K | M9_S_OLD_QB_HHE | 1.395833 | 0.687500 | 41.760417 | -1.666667 | 24 / 96 |
| s1K | X01 | 1.406250 | 0.781250 | 46.802083 | -1.614583 | 24 / 96 |
| s1K | X02 | 1.333333 | 0.781250 | 47.260417 | -1.333333 | 24 / 96 |
| s1K | X03 | 1.343750 | 0.718750 | 41.916667 | -1.364583 | 24 / 96 |
| s1K | X04 | 1.208333 | 0.812500 | 51.072917 | -1.197917 | 24 / 96 |
| s1K | X05 | 1.343750 | 0.729167 | 46.510417 | -1.510417 | 24 / 96 |
| s1K | X06 | 1.364583 | 0.718750 | 46.906250 | -2.343750 | 24 / 96 |
| s1K | X07 | 1.166667 | 0.864583 | 45.000000 | -0.395833 | 24 / 96 |
| s1K | X08 | 1.354167 | 0.718750 | 43.520833 | -1.864583 | 24 / 96 |
| s1K | X09 | 1.166667 | 0.885417 | 42.385417 | -0.541667 | 24 / 96 |
| s2C | D01 | 1.125000 | 0.895833 | 18.062500 | -0.239583 | 24 / 96 |
| s2C | D02 | 1.156250 | 0.875000 | 22.187500 | -0.604167 | 24 / 96 |
| s2C | D03 | 1.177083 | 0.854167 | 23.104167 | -0.625000 | 24 / 96 |
| s2C | H01 | 1.833333 | 0.458333 | 15.968750 | -3.687500 | 24 / 96 |
| s2C | H02 | 1.427083 | 0.770833 | 14.739583 | -0.718750 | 24 / 96 |
| s2C | H03 | 1.385417 | 0.770833 | 17.010417 | -0.989583 | 24 / 96 |
| s2C | M10_S_NEW_QB_HHE | 1.458333 | 0.614583 | 43.239583 | -2.114583 | 24 / 96 |
| s2C | M11_S_OLD_SLD_HHE | 1.562500 | 0.604167 | 44.541667 | -2.520833 | 24 / 96 |
| s2C | M12_S_NEW_SLD_HHE | 1.552083 | 0.645833 | 43.864583 | -2.125000 | 24 / 96 |
| s2C | M13_EXPERT_TRIPLE | 1.375000 | 0.750000 | 45.520833 | -1.885417 | 24 / 96 |
| s2C | M1_RRR | 1.010417 | 0.989583 | 41.500000 | 0.000000 | 24 / 96 |
| s2C | M2_SSS | 1.979167 | 0.447917 | 38.875000 | -5.489583 | 24 / 96 |
| s2C | M3_D0_3 | 1.062500 | 0.937500 | 15.416667 | -0.072917 | 24 / 96 |
| s2C | M4_ABC | 1.041667 | 0.968750 | 22.093750 | -0.062500 | 24 / 96 |
| s2C | M5_S_OLD_D0_A | 1.916667 | 0.218750 | 40.354167 | -8.989583 | 24 / 96 |
| s2C | M6_S_NEW_D0_A | 2.000000 | 0.177083 | 42.000000 | -9.541667 | 24 / 96 |
| s2C | M7_S_OLD_SLD_QB | 1.604167 | 0.593750 | 45.145833 | -2.552083 | 24 / 96 |
| s2C | M8_S_NEW_SLD_QB | 1.604167 | 0.604167 | 46.375000 | -2.510417 | 24 / 96 |
| s2C | M9_S_OLD_QB_HHE | 1.510417 | 0.604167 | 42.083333 | -1.781250 | 24 / 96 |
| s2C | X01 | 1.916667 | 0.458333 | 41.812500 | -4.854167 | 24 / 96 |
| s2C | X02 | 1.354167 | 0.760417 | 45.947917 | -1.239583 | 24 / 96 |
| s2C | X03 | 1.260417 | 0.781250 | 42.250000 | -0.968750 | 24 / 96 |
| s2C | X04 | 1.354167 | 0.739583 | 48.385417 | -1.364583 | 24 / 96 |
| s2C | X05 | 1.750000 | 0.479167 | 42.187500 | -4.177083 | 24 / 96 |
| s2C | X06 | 1.479167 | 0.666667 | 47.625000 | -2.958333 | 24 / 96 |
| s2C | X07 | 1.197917 | 0.833333 | 44.572917 | -1.072917 | 24 / 96 |
| s2C | X08 | 1.489583 | 0.635417 | 43.177083 | -2.083333 | 24 / 96 |
| s2C | X09 | 1.229167 | 0.802083 | 41.041667 | -0.875000 | 24 / 96 |
| s2K | D01 | 1.416667 | 0.666667 | 17.041667 | -1.104167 | 24 / 96 |
| s2K | D02 | 1.093750 | 0.937500 | 27.979167 | -0.541667 | 24 / 96 |
| s2K | D03 | 1.125000 | 0.937500 | 27.260417 | -0.281250 | 24 / 96 |
| s2K | H01 | 1.906250 | 0.364583 | 15.645833 | -4.687500 | 24 / 96 |
| s2K | H02 | 1.864583 | 0.635417 | 17.989583 | -2.302083 | 24 / 96 |
| s2K | H03 | 1.489583 | 0.729167 | 18.843750 | -1.197917 | 24 / 96 |
| s2K | M10_S_NEW_QB_HHE | 1.510417 | 0.583333 | 42.864583 | -2.572917 | 24 / 96 |
| s2K | M11_S_OLD_SLD_HHE | 1.625000 | 0.562500 | 43.697917 | -2.625000 | 24 / 96 |
| s2K | M12_S_NEW_SLD_HHE | 1.635417 | 0.562500 | 42.750000 | -2.958333 | 24 / 96 |
| s2K | M13_EXPERT_TRIPLE | 1.229167 | 0.812500 | 46.677083 | -1.541667 | 24 / 96 |
| s2K | M1_RRR | 1.000000 | 1.000000 | 43.927083 | 0.000000 | 24 / 96 |
| s2K | M2_SSS | 2.281250 | 0.302083 | 38.083333 | -6.500000 | 24 / 96 |
| s2K | M3_D0_3 | 1.166667 | 0.843750 | 12.385417 | -0.218750 | 24 / 96 |
| s2K | M4_ABC | 1.000000 | 1.000000 | 22.468750 | 0.000000 | 24 / 96 |
| s2K | M5_S_OLD_D0_A | 1.927083 | 0.218750 | 41.197917 | -8.416667 | 24 / 96 |
| s2K | M6_S_NEW_D0_A | 1.937500 | 0.229167 | 42.177083 | -9.010417 | 24 / 96 |
| s2K | M7_S_OLD_SLD_QB | 1.656250 | 0.562500 | 45.822917 | -3.052083 | 24 / 96 |
| s2K | M8_S_NEW_SLD_QB | 1.562500 | 0.635417 | 47.260417 | -2.562500 | 24 / 96 |
| s2K | M9_S_OLD_QB_HHE | 1.322917 | 0.718750 | 42.927083 | -1.708333 | 24 / 96 |
| s2K | X01 | 1.416667 | 0.729167 | 46.291667 | -1.635417 | 24 / 96 |
| s2K | X02 | 1.302083 | 0.781250 | 47.291667 | -1.177083 | 24 / 96 |
| s2K | X03 | 1.281250 | 0.750000 | 40.364583 | -1.197917 | 24 / 96 |
| s2K | X04 | 1.239583 | 0.791667 | 51.177083 | -1.281250 | 24 / 96 |
| s2K | X05 | 1.385417 | 0.718750 | 46.697917 | -1.875000 | 24 / 96 |
| s2K | X06 | 1.281250 | 0.781250 | 48.291667 | -1.625000 | 24 / 96 |
| s2K | X07 | 1.187500 | 0.843750 | 45.489583 | -0.656250 | 24 / 96 |
| s2K | X08 | 1.375000 | 0.708333 | 43.312500 | -1.791667 | 24 / 96 |
| s2K | X09 | 1.208333 | 0.843750 | 42.875000 | -0.958333 | 24 / 96 |

结论只适用于本轮固定0.10系数与三个冻结终点；未通过不等于证明所有KL约束无效。
KL、clip、entropy及角色/收益诊断只作描述，不用于临时调参或晋级。完整诊断保留在summary.json。

## 身份哈希与Git

```json
{
  "PREPARATION_READY.json": "ECD9D2EA8A969EA350709145EFD1AC8B9195FEE767020981161143ADA45BABCE",
  "READY_FOR_FORMAL.json": "A323CEB8D2B2FC9FCDEB7013995D8218ECD2ECBC46BA923AA9D1BBF8C8C2A770",
  "budget.json": "B9641E6C98321979F81346993474C174C22EA92DFB7900C4ABCF132D258F029F",
  "calibration_task_manifest.json": "CB3AC8ACE418C9026970306EC0095B2AA43C04916DE8C3F3FBCAC5487BF72C18",
  "endpoint_models.json": "75E3623BC4127D36A0AC5EECABAFAA47D60F5199D387C9A4781E37C61D574945",
  "engineering_checkpoint.json": "914F1CCBE216E151765EB3DF4077BC1754475B8ABBD68165D5660C15F980781E",
  "engineering_inputs.json": "CAC83D3C11D33A26381A8AC4E4BCAACC8330FEA8A8EC8F0837412A4298E40D06",
  "engineering_test_source.json": "1E349CDF9CD3EC1E7813F20AC5383CEF2A6EE2F0A9F847E5A2F2D0CFD6135355",
  "evaluation_task_manifest.json": "813CEA033EA1CA7808068FBC142D0D4FF0146B3EEDF62894A218A549228510F3",
  "final.json": "F6EE1708814A6B740871924FFFF7661699C36BCC09F8547DF8E31B4FFF39156A",
  "frozen_plan.json": "9DC33D699EC8F9CBD0DA7D9B4A8CD053A540C9D422EF8E0AF68B49F39BBA424C",
  "input_manifest.json": "CAC83D3C11D33A26381A8AC4E4BCAACC8330FEA8A8EC8F0837412A4298E40D06",
  "local_backup.json": "AFB3BF3A97B70502D51DC48B92E4C0AB5763B14A54383D6DB8372EB9F4DCADAF",
  "manifest.json": "804B090D37A29CC0264E9BF12427E2FB8B5FFA4096D12D4B9402FC39D58043F7",
  "pilot_spec.json": "B69AEE0F66DF10C0F06E862F6AB0BB9EB0192B590B245E1243F9FE1A0206CB9E",
  "pilot_summary.json": "17EAD57EF81643A21466AEC7F5A1367FEBACA8AE605AF832E038984FEDC9FC4E",
  "protected_inventory.json": "BEB1B33594FBA85B2B079487765F1C5126014737424A022312BD253E390965DA",
  "seed_manifest.json": "9A204A0450601164F119DB6770FF029B9F95525A95EECD28845D8F8946AFE02E",
  "source_manifest.json": "DCF2933BE9FEA018D64CC8473213EB76D0BD6AB21E9E23E140CC011C558BD4D2",
  "summary.json": "49745874B1826D921FB855089AF1C538AAE7FC9FD1D4B0C155930E4F0B513EF6",
  "validation_g1.json": "90FDC7B10DEC8267EC409D89B546547249E6892BE820D8A527EF2E67B61D070E",
  "validation_g5.json": "9A5144106AC75CA3FABA9DDFED68CF94BF384FC47421852BAB15B66AC7CB7235",
  "windows/0001/user_requested_early_stop.json": "07B97872374FEA91C062E02C6C82273821E5EAA10EC6962EED6A0047F6CA9D25"
}
```

- 父及参考SHA：580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349
- 分支：codex/stage-f28-parent-policy-anchor。
- 本地源码备份：{"execution_file_count": 203, "local_commit": "cfe7a3708bdf01aadda7af6669fe6826937c0e18", "source_manifest_sha256": "DCF2933BE9FEA018D64CC8473213EB76D0BD6AB21E9E23E140CC011C558BD4D2", "status": "VERIFIED"}
- 源码远程备份：SYNCED。
- 源备份完整核验与维护异常证据：{"additional_pushes": 0, "backup_status": "SYNCED", "branch": "codex/stage-f28-parent-policy-anchor", "local_backup_status": "VERIFIED", "local_commit": "cfe7a3708bdf01aadda7af6669fe6826937c0e18", "maintenance_failure_sha256": "61DF507A408D75E09254249F457C1D926A91FCC46B63FDB2CFB1AC4ABC550364", "push_attempts": 1, "push_log_sha256": "A14B4631470ACDF442281614337C950D58E0F04DF35D10C80AB95A131BCE545C", "recorded_at": 1791400527.9792697, "remote_verification_sha256": "F8D20CA55447F40EBD84AD4122EF3AC7E56170CF568B092245B493CFF5702F1A", "remote_verified_commit": "cfe7a3708bdf01aadda7af6669fe6826937c0e18", "verification_method": "bounded successful ls-remote and completed ordinary push log; backup helper registration error separately preserved"}。
- 本报告commit、实际文件SHA、Git blob SHA和推送结果在本窗口delivery_receipt.json中独立记录。
- 33历史未跟踪Prompt保留；只提交本轮相关文件；模型及运行数据不由Git备份。
- 未改main，未创建/修改Tag，D0不晋级，H1模型不变。

## 接续

本实验已完成，不自动追加训练或下一轮。

使用Prompt：prompts/67_STAGE_F28_WINDOW2_NOON_RESUME_PROMPT.md（并沿用Prompt66科学设置）。
报告：reports/71_STAGE_F28_PARENT_POLICY_ANCHOR_WINDOW2_REPORT.md。
