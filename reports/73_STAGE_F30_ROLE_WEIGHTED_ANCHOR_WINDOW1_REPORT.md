# F30：角色加权父策略约束长程对照——第一执行窗口报告

**本窗口提前停止交接。** G1通过后核验发现一个早于F30起点的进程被登记为本轮子进程，
仅PID与自身创建时间匹配不足以证明父子归属；需要沿祖先链核对创建时间并拒绝旧父PID复用的假关联。
该登记已原样隔离；发现时该PID已不存活，无法确定其可执行文件、先前退出时间或退出原因，不能宣称已证明误杀。
安全暂停由工程检查自动发起，user_requested=False。在途更新排空后，finish_pause读取历史Git对象返回3221225794，
异常从暂停处理分支逃逸，未发布正常pause_result。watchdog据无有效正常退出凭证标NEEDS_HANDOFF并回收/关闭。
进程归属问题与Git异常的因果关系未知。本轮冻结执行源码保持不变；不修补后自动继续同一实验。
已提交pilot更新保留，正式训练和评测没有开始。后续需要修复归属保护及暂停收尾异常处理、重新完整验收并明确授权执行版本。

执行状态 **NEEDS_HANDOFF**；证据标签 **NOT_ASSESSED**；promotion_status=NOT_AUTHORIZED。
U为全决策等权0.10父策略KL，W角色选择原始权重4、其他1，完整rollout均值归一化1。
两臂20%冻结池、lr0.000075，各从原F21 r0A及完整Adam初始化，正式524288样本。
平均权重相同不保证实际KL损失/梯度相同；W减弱其他决策相对约束，父模型不是正确答案。

## 时间、安全与数量

- 首次实施UTC / 北京时间：2026-10-08T11:45:33.738+00:00 / 2026-10-08T19:45:33.738+08:00
- 窗口开始：2026-10-08T11:45:33.738+00:00 / 2026-10-08T19:45:33.738+08:00；绝对截止：2026-10-09T05:00:00.000+00:00 / 2026-10-09T13:00:00.000+08:00
- 计算关闭：2026-10-08T14:17:19.219+00:00 / 2026-10-08T22:17:19.219+08:00；报告生成：2026-10-08T14:38:39.164+00:00 / 2026-10-08T22:38:39.164+08:00
- 总墙钟：9105.480662秒；暂停间隔0，本窗口独立。
- worker完整累计活动秒数未独立量测，null；可计量rollout/PPO/checkpoint秒数分别列出。
- 正式控制器、worker、验证进程及watchdog已核验退出，锁已释放；交付维护进程最后另行复核。

|集合|样本|update|分片|局数|
|---|---:|---:|---:|---:|
|PILOT|155648|76|—|968训练对局|
|FORMAL|0|0|—|0训练对局|
|calibration|—|—|0/504|0|
|evaluation|—|—|0/4704|0|

## 六运行、课程与完整update曲线

|运行|样本|update|角色样本|池比例|rollout秒|PPO及诊断秒|保存秒|
|---|---:|---:|---:|---:|---:|---:|---:|
|s0U|0|0|0|None|0|0|0|
|s0W|0|0|0|None|0|0|0|
|s1U|0|0|0|None|0|0|0|
|s1W|0|0|0|None|0|0|0|
|s2U|0|0|0|None|0|0|0|
|s2W|0|0|0|None|0|0|0|

[
  {
    "kind": "PILOT",
    "run": "s0U",
    "samples": 32768,
    "updates": 16,
    "role_samples": 3377,
    "buckets": {
      "ANCHOR_HISTORICAL": 5797,
      "STRATEGIC_DUAL": 6062,
      "MIXED_STRATEGIC_EXPERT": 8869,
      "EXPERT_CONTROL": 2131,
      "CONVERSION_CHALLENGE": 3800,
      "FROZEN_POOL": 6109
    },
    "telemetry": [
      {
        "update": 1,
        "metrics": {
          "anchor_kl_minibatch": 0.00010863244658665394,
          "anchor_loss": 1.0863244826797569e-05,
          "approx_kl": -0.00030586670709453756,
          "clip_fraction": 0.0006103515625,
          "entropy": 0.23588598519563675,
          "grad_norm": 0.1810714341700077,
          "other_samples": 1880,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.000509674871864263,
          "parent_kl_after_other": 0.00018810118490364403,
          "parent_kl_after_role": 0.0041082375682890415,
          "parent_kl_before": 0.0,
          "parent_kl_before_other": 0.0,
          "parent_kl_before_role": 0.0,
          "policy_loss": -0.0012354337377473712,
          "role_samples": 168,
          "role_weight_effective": 1.0,
          "total_loss": -0.0018961523019243032,
          "value_loss": 0.0033745545661076903,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0005096748354844749,
          "weighted_parent_kl_before": 0.0
        }
      },
      {
        "update": 2,
        "metrics": {
          "anchor_kl_minibatch": 0.0011102140961156692,
          "anchor_loss": 0.00011102141297669732,
          "approx_kl": -0.000306594192807097,
          "clip_fraction": 0.000244140625,
          "entropy": 0.31864431500434875,
          "grad_norm": 0.21428170334547758,
          "other_samples": 1724,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0015895114047452807,
          "parent_kl_after_other": 0.00046996260061860085,
          "parent_kl_after_role": 0.007546616718173027,
          "parent_kl_before": 0.0005844662082381546,
          "parent_kl_before_other": 0.00015701810480095446,
          "parent_kl_before_role": 0.0028589125722646713,
          "policy_loss": -0.0014217462594388053,
          "role_samples": 324,
          "role_weight_effective": 1.0,
          "total_loss": -0.0025313048099633306,
          "value_loss": 0.003931726416340098,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.001589511288329959,
          "weighted_parent_kl_before": 0.0005844662082381546
        }
      },
      {
        "update": 3,
        "metrics": {
          "anchor_kl_minibatch": 0.0022282360441749915,
          "anchor_loss": 0.00022282360896497266,
          "approx_kl": 6.019428474246524e-05,
          "clip_fraction": 0.00048828125,
          "entropy": 0.33289870247244835,
          "grad_norm": 0.20730044692754745,
          "other_samples": 1833,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0028926985687576234,
          "parent_kl_after_other": 0.00103359529748559,
          "parent_kl_after_role": 0.018742635846138,
          "parent_kl_before": 0.0017941357800737023,
          "parent_kl_before_other": 0.0007392066181637347,
          "parent_kl_before_role": 0.010788020677864552,
          "policy_loss": -0.0020384449744597077,
          "role_samples": 215,
          "role_weight_effective": 1.0,
          "total_loss": -0.0026093985070474446,
          "value_loss": 0.005070419021649286,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0028926983941346407,
          "weighted_parent_kl_before": 0.0017941357800737023
        }
      },
      {
        "update": 4,
        "metrics": {
          "anchor_kl_minibatch": 0.002138433243089821,
          "anchor_loss": 0.0002138433274012641,
          "approx_kl": 0.0005086869750812184,
          "clip_fraction": 0.0025634765625,
          "entropy": 0.2283036671578884,
          "grad_norm": 0.19018201529979706,
          "other_samples": 1868,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0023752980050630867,
          "parent_kl_after_other": 0.0008095460361801088,
          "parent_kl_after_role": 0.018624322488904,
          "parent_kl_before": 0.001668970682658255,
          "parent_kl_before_other": 0.0006251134327612817,
          "parent_kl_before_role": 0.01250188983976841,
          "policy_loss": -0.0006126812077127397,
          "role_samples": 180,
          "role_weight_effective": 1.0,
          "total_loss": 0.0007072093721944839,
          "value_loss": 0.006778167327865958,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0023752981796860695,
          "weighted_parent_kl_before": 0.001668970682658255
        }
      },
      {
        "update": 5,
        "metrics": {
          "anchor_kl_minibatch": 0.002548359421780333,
          "anchor_loss": 0.0002548359470893047,
          "approx_kl": 0.0005826751694257837,
          "clip_fraction": 0.0006103515625,
          "entropy": 0.21503746323287487,
          "grad_norm": 0.2025561798363924,
          "other_samples": 1853,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0028035466675646603,
          "parent_kl_after_other": 0.0009681540541350842,
          "parent_kl_after_role": 0.020244482904672623,
          "parent_kl_before": 0.0024701287038624287,
          "parent_kl_before_other": 0.0007401751936413348,
          "parent_kl_before_role": 0.018909122794866562,
          "policy_loss": -0.0012308587320148945,
          "role_samples": 195,
          "role_weight_effective": 1.0,
          "total_loss": -0.00019589762086980045,
          "value_loss": 0.005860999081050977,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0028035466093569994,
          "weighted_parent_kl_before": 0.0024701287038624287
        }
      },
      {
        "update": 6,
        "metrics": {
          "anchor_kl_minibatch": 0.003378565132152289,
          "anchor_loss": 0.00033785651976359077,
          "approx_kl": -0.00014773975271964446,
          "clip_fraction": 0.0001220703125,
          "entropy": 0.2455495223402977,
          "grad_norm": 0.17104237619787455,
          "other_samples": 1851,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.003017681126948446,
          "parent_kl_after_other": 0.0012851604260504246,
          "parent_kl_after_role": 0.01929634064435959,
          "parent_kl_before": 0.0034293034113943577,
          "parent_kl_before_other": 0.0011591751826927066,
          "parent_kl_before_role": 0.024759290739893913,
          "policy_loss": -0.0006729814340360463,
          "role_samples": 197,
          "role_weight_effective": 1.0,
          "total_loss": -0.00031122812652029097,
          "value_loss": 0.004958783072652295,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.003017681185156107,
          "weighted_parent_kl_before": 0.0034293034113943577
        }
      },
      {
        "update": 7,
        "metrics": {
          "anchor_kl_minibatch": 0.0028113739390391856,
          "anchor_loss": 0.00028113739972468466,
          "approx_kl": 0.0002803572215270833,
          "clip_fraction": 0.0001220703125,
          "entropy": 0.21560061629861593,
          "grad_norm": 0.21186724305152893,
          "other_samples": 1874,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0035864178207702935,
          "parent_kl_after_other": 0.0015038549900054932,
          "parent_kl_after_role": 0.026015862822532654,
          "parent_kl_before": 0.0025238285306841135,
          "parent_kl_before_other": 0.001300910720601678,
          "parent_kl_before_role": 0.015694791451096535,
          "policy_loss": -0.0008909495663829148,
          "role_samples": 174,
          "role_weight_effective": 1.0,
          "total_loss": 0.001001321907097008,
          "value_loss": 0.007534280593972653,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0035864177625626326,
          "weighted_parent_kl_before": 0.0025238285306841135
        }
      },
      {
        "update": 8,
        "metrics": {
          "anchor_kl_minibatch": 0.0068216113722883165,
          "anchor_loss": 0.0006821611495979596,
          "approx_kl": 6.959908205317333e-05,
          "clip_fraction": 0.0,
          "entropy": 0.30908161774277687,
          "grad_norm": 0.2313956320285797,
          "other_samples": 1758,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.006594734848476946,
          "parent_kl_after_other": 0.0028509232215583324,
          "parent_kl_after_role": 0.029289981350302696,
          "parent_kl_before": 0.006402664817869663,
          "parent_kl_before_other": 0.0024619963951408863,
          "parent_kl_before_role": 0.03029126487672329,
          "policy_loss": -0.0011265921930316836,
          "role_samples": 290,
          "role_weight_effective": 1.0,
          "total_loss": -0.002211609506048262,
          "value_loss": 0.002647275148774497,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.006594735663384199,
          "weighted_parent_kl_before": 0.006402664817869663
        }
      },
      {
        "update": 9,
        "metrics": {
          "anchor_kl_minibatch": 0.006570903351530433,
          "anchor_loss": 0.0006570903497049585,
          "approx_kl": 0.00048478279677510727,
          "clip_fraction": 0.000244140625,
          "entropy": 0.33127971179783344,
          "grad_norm": 0.1742681311443448,
          "other_samples": 1829,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.006556801963597536,
          "parent_kl_after_other": 0.004000899847596884,
          "parent_kl_after_role": 0.027902670204639435,
          "parent_kl_before": 0.006621978245675564,
          "parent_kl_before_other": 0.0030865322332829237,
          "parent_kl_before_role": 0.03614860028028488,
          "policy_loss": -0.0008038938394747674,
          "role_samples": 219,
          "role_weight_effective": 1.0,
          "total_loss": 0.00048604217590764165,
          "value_loss": 0.007891286368248984,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.006556801497936249,
          "weighted_parent_kl_before": 0.006621978245675564
        }
      },
      {
        "update": 10,
        "metrics": {
          "anchor_kl_minibatch": 0.004730744083644822,
          "anchor_loss": 0.0004730744167318335,
          "approx_kl": 0.0003515857333695749,
          "clip_fraction": 0.0,
          "entropy": 0.2425025776028633,
          "grad_norm": 0.1747465804219246,
          "other_samples": 1867,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.004990433517377824,
          "parent_kl_after_other": 0.0033493780065327883,
          "parent_kl_after_role": 0.021917784586548805,
          "parent_kl_before": 0.004515048582106829,
          "parent_kl_before_other": 0.002789334859699011,
          "parent_kl_before_role": 0.02231564186513424,
          "policy_loss": -0.0008757646137382835,
          "role_samples": 181,
          "role_weight_effective": 1.0,
          "total_loss": 0.00015701825759606436,
          "value_loss": 0.005969470221316442,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.004990433342754841,
          "weighted_parent_kl_before": 0.004515048582106829
        }
      },
      {
        "update": 11,
        "metrics": {
          "anchor_kl_minibatch": 0.0040566922252764925,
          "anchor_loss": 0.0004056692268932238,
          "approx_kl": -0.0001225365667778533,
          "clip_fraction": 0.0010986328125,
          "entropy": 0.2088822927325964,
          "grad_norm": 0.21222737804055214,
          "other_samples": 1874,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.004410743364132941,
          "parent_kl_after_other": 0.003204836742952466,
          "parent_kl_after_role": 0.017398500815033913,
          "parent_kl_before": 0.0037488522939383984,
          "parent_kl_before_other": 0.0025020332541316748,
          "parent_kl_before_role": 0.01717723347246647,
          "policy_loss": -0.001637627399759367,
          "role_samples": 174,
          "role_weight_effective": 1.0,
          "total_loss": -0.0008311694109579548,
          "value_loss": 0.00497922275098972,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.004410743247717619,
          "weighted_parent_kl_before": 0.0037488522939383984
        }
      },
      {
        "update": 12,
        "metrics": {
          "anchor_kl_minibatch": 0.006036813661921769,
          "anchor_loss": 0.0006036813774699112,
          "approx_kl": 0.0015036423374112928,
          "clip_fraction": 0.0030517578125,
          "entropy": 0.3092917576432228,
          "grad_norm": 0.19063167553395033,
          "other_samples": 1764,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.005154388723894954,
          "parent_kl_after_other": 0.0043176328763365746,
          "parent_kl_after_role": 0.010351705364882946,
          "parent_kl_before": 0.006925629451870918,
          "parent_kl_before_other": 0.004940336104482412,
          "parent_kl_before_role": 0.019256815314292908,
          "policy_loss": -0.0012326760333962739,
          "role_samples": 284,
          "role_weight_effective": 1.0,
          "total_loss": -0.00082792789908126,
          "value_loss": 0.0057879680243786424,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.005154388956725597,
          "weighted_parent_kl_before": 0.006925629451870918
        }
      },
      {
        "update": 13,
        "metrics": {
          "anchor_kl_minibatch": 0.00694702792679891,
          "anchor_loss": 0.0006947028014110401,
          "approx_kl": 0.00037745386816823157,
          "clip_fraction": 0.000732421875,
          "entropy": 0.32164590060710907,
          "grad_norm": 0.1573975831270218,
          "other_samples": 1822,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.008137381169945002,
          "parent_kl_after_other": 0.0057858312502503395,
          "parent_kl_after_role": 0.027095455676317215,
          "parent_kl_before": 0.0066443984396755695,
          "parent_kl_before_other": 0.005229581147432327,
          "parent_kl_before_role": 0.018050579354166985,
          "policy_loss": -0.0008847230637911707,
          "role_samples": 226,
          "role_weight_effective": 1.0,
          "total_loss": 0.0012590737314894795,
          "value_loss": 0.00933110638288781,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.008137381635606289,
          "weighted_parent_kl_before": 0.0066443984396755695
        }
      },
      {
        "update": 14,
        "metrics": {
          "anchor_kl_minibatch": 0.0048834108747541904,
          "anchor_loss": 0.000488341087475419,
          "approx_kl": 9.629846317693591e-05,
          "clip_fraction": 0.004150390625,
          "entropy": 0.21267844457179308,
          "grad_norm": 0.15667103184387088,
          "other_samples": 1881,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.006672798655927181,
          "parent_kl_after_other": 0.0037615227047353983,
          "parent_kl_after_role": 0.03946387767791748,
          "parent_kl_before": 0.003713351907208562,
          "parent_kl_before_other": 0.002867140807211399,
          "parent_kl_before_role": 0.013244626112282276,
          "policy_loss": -0.0013866070366930217,
          "role_samples": 167,
          "role_weight_effective": 1.0,
          "total_loss": 0.0012367314047878608,
          "value_loss": 0.008523563854396343,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0066727991215884686,
          "weighted_parent_kl_before": 0.003713351907208562
        }
      },
      {
        "update": 15,
        "metrics": {
          "anchor_kl_minibatch": 0.007842724298825487,
          "anchor_loss": 0.0007842724407964852,
          "approx_kl": 0.00034555563070171047,
          "clip_fraction": 0.005126953125,
          "entropy": 0.2345275217667222,
          "grad_norm": 0.19245883356779814,
          "other_samples": 1851,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.008460562559776008,
          "parent_kl_after_other": 0.0046194433234632015,
          "parent_kl_after_role": 0.04455148056149483,
          "parent_kl_before": 0.007086439058184624,
          "parent_kl_before_other": 0.004313919693231583,
          "parent_kl_before_role": 0.033136866986751556,
          "policy_loss": -0.0018086234340444207,
          "role_samples": 197,
          "role_weight_effective": 1.0,
          "total_loss": -0.001550352288177237,
          "value_loss": 0.0036385474813869223,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.00846056267619133,
          "weighted_parent_kl_before": 0.007086439058184624
        }
      },
      {
        "update": 16,
        "metrics": {
          "anchor_kl_minibatch": 0.005967419856460765,
          "anchor_loss": 0.0005967419983790023,
          "approx_kl": 0.00038942545324971434,
          "clip_fraction": 0.0023193359375,
          "entropy": 0.19873675424605608,
          "grad_norm": 0.1674607372842729,
          "other_samples": 1862,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.005164437112398446,
          "parent_kl_after_other": 0.0029608726035803556,
          "parent_kl_after_role": 0.027223773300647736,
          "parent_kl_before": 0.007235302124172449,
          "parent_kl_before_other": 0.003520479891449213,
          "parent_kl_before_role": 0.04442347213625908,
          "policy_loss": -0.0008825017721392214,
          "role_samples": 186,
          "role_weight_effective": 1.0,
          "total_loss": 0.00018414808437228203,
          "value_loss": 0.004914550605462864,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.005164436995983124,
          "weighted_parent_kl_before": 0.007235302124172449
        }
      }
    ],
    "worker_active_seconds": null,
    "rollout_seconds": 497.5143997000414,
    "ppo_seconds": 72.68427470006282,
    "checkpoint_seconds": 2.2667092999909073,
    "checkpoint_sha256": "CDD05DD133F99020F3CD4DD6640FB11922D37C88A348DD928B0A2E49C8CADA34",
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
    "reference_forward_seconds": 2.645930500002578,
    "completed_games": 203,
    "full_curriculum_distribution": {
      "total_samples": 32768,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 50,
          "sample_count": 5797,
          "percentage_training": 0.176910400390625,
          "learner_seats": {
            "0": 13,
            "1": 13,
            "2": 13,
            "3": 11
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
          "episode_count": 37,
          "sample_count": 6062,
          "percentage_training": 0.18499755859375,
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
          "episode_count": 48,
          "sample_count": 8869,
          "percentage_training": 0.270660400390625,
          "learner_seats": {
            "0": 12,
            "1": 12,
            "2": 12,
            "3": 12
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 11,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 6,
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 13,
          "sample_count": 2131,
          "percentage_training": 0.065032958984375,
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
          "episode_count": 22,
          "sample_count": 3800,
          "percentage_training": 0.115966796875,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 6,
            "3": 4
          },
          "composition_counts": {
            "S_NEW+D0+A": 8,
            "S_OLD+D0+B": 7,
            "S_NEW+D0+C": 7
          }
        },
        "FROZEN_POOL": {
          "episode_count": 37,
          "sample_count": 6109,
          "percentage_training": 0.186431884765625,
          "learner_seats": {
            "0": 9,
            "1": 9,
            "2": 9,
            "3": 10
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
    "timed_rollout_ppo_checkpoint_seconds": 572.4653837000951
  },
  {
    "kind": "PILOT",
    "run": "s0W",
    "samples": 32768,
    "updates": 16,
    "role_samples": 3386,
    "buckets": {
      "ANCHOR_HISTORICAL": 5822,
      "STRATEGIC_DUAL": 6174,
      "MIXED_STRATEGIC_EXPERT": 8400,
      "EXPERT_CONTROL": 3809,
      "CONVERSION_CHALLENGE": 2047,
      "FROZEN_POOL": 6516
    },
    "telemetry": [
      {
        "update": 1,
        "metrics": {
          "anchor_kl_minibatch": 0.0002364387022666392,
          "anchor_loss": 2.364387053788164e-05,
          "approx_kl": -0.0003072439540119376,
          "clip_fraction": 0.00048828125,
          "entropy": 0.23589119594544172,
          "grad_norm": 0.18069094326347113,
          "other_samples": 1880,
          "other_weight_effective": 0.8025078177452087,
          "parent_kl_after": 0.0004891810458502732,
          "parent_kl_after_other": 0.00018671101133804768,
          "parent_kl_after_role": 0.003873964538797736,
          "parent_kl_before": 0.0,
          "parent_kl_before_other": 0.0,
          "parent_kl_before_role": 0.0,
          "policy_loss": -0.0012326435535214841,
          "role_samples": 168,
          "role_weight_effective": 3.210031270980835,
          "total_loss": -0.0018806587613653392,
          "value_loss": 0.0033745052060112357,
          "weight_normalizer": 1.24609375,
          "weight_sum": 2047.99951171875,
          "weighted_parent_kl_after": 0.001157649327069521,
          "weighted_parent_kl_before": 0.0
        }
      },
      {
        "update": 2,
        "metrics": {
          "anchor_kl_minibatch": 0.0021481295480043627,
          "anchor_loss": 0.00021481295971170766,
          "approx_kl": -0.00024797516107355477,
          "clip_fraction": 0.0,
          "entropy": 0.3186525870114565,
          "grad_norm": 0.21467099711298943,
          "other_samples": 1724,
          "other_weight_effective": 0.678145706653595,
          "parent_kl_after": 0.001284794881939888,
          "parent_kl_after_other": 0.0004597221268340945,
          "parent_kl_after_role": 0.005674997344613075,
          "parent_kl_before": 0.0005601815064437687,
          "parent_kl_before_other": 0.0001549785811221227,
          "parent_kl_before_role": 0.0027162611950188875,
          "policy_loss": -0.0014229076768970117,
          "role_samples": 324,
          "role_weight_effective": 2.71258282661438,
          "total_loss": -0.0024313880130648613,
          "value_loss": 0.003926464632968418,
          "weight_normalizer": 1.474609375,
          "weight_sum": 2047.9998779296875,
          "weighted_parent_kl_after": 0.002697800751775503,
          "weighted_parent_kl_before": 0.0012541250325739384
        }
      },
      {
        "update": 3,
        "metrics": {
          "anchor_kl_minibatch": 0.0032338108139811084,
          "anchor_loss": 0.0003233810894016642,
          "approx_kl": 0.00014187174747348763,
          "clip_fraction": 0.0003662109375,
          "entropy": 0.32568477280437946,
          "grad_norm": 0.183985382784158,
          "other_samples": 1834,
          "other_weight_effective": 0.7613382935523987,
          "parent_kl_after": 0.001726531976601109,
          "parent_kl_after_other": 0.0010486544342711568,
          "parent_kl_after_role": 0.007536005694419146,
          "parent_kl_before": 0.0014824287500232458,
          "parent_kl_before_other": 0.0007160818204283714,
          "parent_kl_before_role": 0.008050093427300453,
          "policy_loss": -0.001476706238463521,
          "role_samples": 214,
          "role_weight_effective": 3.0453531742095947,
          "total_loss": -0.0015452581719728187,
          "value_loss": 0.005729828932089731,
          "weight_normalizer": 1.3134765625,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0031130309216678143,
          "weighted_parent_kl_before": 0.0030498786363750696
        }
      },
      {
        "update": 4,
        "metrics": {
          "anchor_kl_minibatch": 0.0019236387088312767,
          "anchor_loss": 0.00019236387561250012,
          "approx_kl": 0.0009392733918502927,
          "clip_fraction": 0.010498046875,
          "entropy": 0.2203388148918748,
          "grad_norm": 0.24928708747029305,
          "other_samples": 1867,
          "other_weight_effective": 0.7904284000396729,
          "parent_kl_after": 0.0012783619022229686,
          "parent_kl_after_other": 0.000869406561832875,
          "parent_kl_after_role": 0.005496702156960964,
          "parent_kl_before": 0.0014824527315795422,
          "parent_kl_before_other": 0.0007227622554637492,
          "parent_kl_before_role": 0.009318595752120018,
          "policy_loss": -0.002149663574527949,
          "role_samples": 181,
          "role_weight_effective": 3.1617136001586914,
          "total_loss": 0.0019382318278076127,
          "value_loss": 0.01219783944543451,
          "weight_normalizer": 1.26513671875,
          "weight_sum": 2047.9998779296875,
          "weighted_parent_kl_after": 0.0021624062210321426,
          "weighted_parent_kl_before": 0.0031246854923665524
        }
      },
      {
        "update": 5,
        "metrics": {
          "anchor_kl_minibatch": 0.004016529448563233,
          "anchor_loss": 0.00040165294922189787,
          "approx_kl": 5.610745483863866e-05,
          "clip_fraction": 0.00048828125,
          "entropy": 0.2298307130113244,
          "grad_norm": 0.19114072527736425,
          "other_samples": 1842,
          "other_weight_effective": 0.7681920528411865,
          "parent_kl_after": 0.0026922860415652394,
          "parent_kl_after_other": 0.001500994898378849,
          "parent_kl_after_role": 0.013344510458409786,
          "parent_kl_before": 0.001564346021041274,
          "parent_kl_before_other": 0.0009499036823399365,
          "parent_kl_before_role": 0.007058535236865282,
          "policy_loss": -0.0013267513131722808,
          "role_samples": 206,
          "role_weight_effective": 3.072768211364746,
          "total_loss": 0.00042114569805562496,
          "value_loss": 0.007289103203220293,
          "weight_normalizer": 1.3017578125,
          "weight_sum": 2048.000244140625,
          "weighted_parent_kl_after": 0.0051615554839372635,
          "weighted_parent_kl_before": 0.0028379426803439856
        }
      },
      {
        "update": 6,
        "metrics": {
          "anchor_kl_minibatch": 0.005685602576704696,
          "anchor_loss": 0.0005685602645826293,
          "approx_kl": -4.44731408606458e-05,
          "clip_fraction": 0.0009765625,
          "entropy": 0.2216249331831932,
          "grad_norm": 0.17408875562250614,
          "other_samples": 1855,
          "other_weight_effective": 0.7795965075492859,
          "parent_kl_after": 0.0033371610334143043,
          "parent_kl_after_other": 0.0019524181261658669,
          "parent_kl_after_role": 0.016646480187773705,
          "parent_kl_before": 0.0024194261059165,
          "parent_kl_before_other": 0.0013985657133162022,
          "parent_kl_before_role": 0.012231322936713696,
          "policy_loss": -0.0018454113160260022,
          "role_samples": 193,
          "role_weight_effective": 3.1183860301971436,
          "total_loss": -0.0007238936159410514,
          "value_loss": 0.005538413650356233,
          "weight_normalizer": 1.28271484375,
          "weight_sum": 2047.999755859375,
          "weighted_parent_kl_after": 0.006270581856369972,
          "weighted_parent_kl_before": 0.00458200229331851
        }
      },
      {
        "update": 7,
        "metrics": {
          "anchor_kl_minibatch": 0.0033807175932452083,
          "anchor_loss": 0.00033807176259870175,
          "approx_kl": 0.0004477972888707882,
          "clip_fraction": 0.0009765625,
          "entropy": 0.18191335164010525,
          "grad_norm": 0.1405020346865058,
          "other_samples": 1890,
          "other_weight_effective": 0.812053918838501,
          "parent_kl_after": 0.0017364348896080628,
          "parent_kl_after_other": 0.001408957177773118,
          "parent_kl_after_role": 0.005653732921928167,
          "parent_kl_before": 0.002501636277884245,
          "parent_kl_before_other": 0.001695426064543426,
          "parent_kl_before_role": 0.012145543470978737,
          "policy_loss": -0.0007961889496073127,
          "role_samples": 158,
          "role_weight_effective": 3.248215675354004,
          "total_loss": 0.0002103323204210028,
          "value_loss": 0.004975165764335543,
          "weight_normalizer": 1.2314453125,
          "weight_sum": 2047.9996337890625,
          "weighted_parent_kl_after": 0.0024726756382733583,
          "weighted_parent_kl_before": 0.0043141706846654415
        }
      },
      {
        "update": 8,
        "metrics": {
          "anchor_kl_minibatch": 0.0062059063639026135,
          "anchor_loss": 0.000620590655671549,
          "approx_kl": 0.0007287172102223849,
          "clip_fraction": 0.001220703125,
          "entropy": 0.29530409909784794,
          "grad_norm": 0.16798067558556795,
          "other_samples": 1836,
          "other_weight_effective": 0.7630402445793152,
          "parent_kl_after": 0.004548094002529979,
          "parent_kl_after_other": 0.0028531767893582582,
          "parent_kl_after_role": 0.019226716831326485,
          "parent_kl_before": 0.0031966797541826963,
          "parent_kl_before_other": 0.0023065528366714716,
          "parent_kl_before_role": 0.010905515402555466,
          "policy_loss": -0.00122726836707443,
          "role_samples": 212,
          "role_weight_effective": 3.0521609783172607,
          "total_loss": 0.00017835957987699658,
          "value_loss": 0.0074761568394023925,
          "weight_normalizer": 1.310546875,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.008026337251067162,
          "weighted_parent_kl_before": 0.0050233639776706696
        }
      },
      {
        "update": 9,
        "metrics": {
          "anchor_kl_minibatch": 0.008299953653477132,
          "anchor_loss": 0.0008299953806272242,
          "approx_kl": 0.0010373074610470212,
          "clip_fraction": 0.0029296875,
          "entropy": 0.3209166508167982,
          "grad_norm": 0.18723694421350956,
          "other_samples": 1737,
          "other_weight_effective": 0.6870177984237671,
          "parent_kl_after": 0.003531906579155475,
          "parent_kl_after_other": 0.0025211116299033165,
          "parent_kl_after_role": 0.009177406318485737,
          "parent_kl_before": 0.0052930451929569244,
          "parent_kl_before_other": 0.002665455685928464,
          "parent_kl_before_role": 0.019968682900071144,
          "policy_loss": -0.001120685483328998,
          "role_samples": 311,
          "role_weight_effective": 2.7480711936950684,
          "total_loss": 0.0016974366153590381,
          "value_loss": 0.010394585406174883,
          "weight_normalizer": 1.45556640625,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.005298847798258066,
          "weighted_parent_kl_before": 0.009886258281767368
        }
      },
      {
        "update": 10,
        "metrics": {
          "anchor_kl_minibatch": 0.002994461392518133,
          "anchor_loss": 0.0002994461437992868,
          "approx_kl": 0.0009752954656505608,
          "clip_fraction": 0.009033203125,
          "entropy": 0.21895215567201376,
          "grad_norm": 0.16163434041664004,
          "other_samples": 1854,
          "other_weight_effective": 0.7787072062492371,
          "parent_kl_after": 0.0026441005466040224,
          "parent_kl_after_other": 0.0022143034730106592,
          "parent_kl_after_role": 0.006751542445272207,
          "parent_kl_before": 0.002489969599992037,
          "parent_kl_before_other": 0.0017433197936043143,
          "parent_kl_before_role": 0.009625479578971863,
          "policy_loss": -0.0020555673690978438,
          "role_samples": 194,
          "role_weight_effective": 3.1148288249969482,
          "total_loss": -0.0007190562610048801,
          "value_loss": 0.006453173526097089,
          "weight_normalizer": 1.2841796875,
          "weight_sum": 2048.000244140625,
          "weighted_parent_kl_after": 0.0035530475433915854,
          "weighted_parent_kl_before": 0.004069006070494652
        }
      },
      {
        "update": 11,
        "metrics": {
          "anchor_kl_minibatch": 0.0036582122556865215,
          "anchor_loss": 0.00036582123357220553,
          "approx_kl": 0.00023288545344257727,
          "clip_fraction": 0.0001220703125,
          "entropy": 0.1987921828404069,
          "grad_norm": 0.15558563033118844,
          "other_samples": 1875,
          "other_weight_effective": 0.7978184819221497,
          "parent_kl_after": 0.0024355730856768787,
          "parent_kl_after_other": 0.0021842194255441427,
          "parent_kl_after_role": 0.005159782711416483,
          "parent_kl_before": 0.002683075377717614,
          "parent_kl_before_other": 0.0021759343799203634,
          "parent_kl_before_role": 0.00817954447120428,
          "policy_loss": -0.0007229566690512002,
          "role_samples": 173,
          "role_weight_effective": 3.1912739276885986,
          "total_loss": -0.0010107152011187281,
          "value_loss": 0.0026686846249504015,
          "weight_normalizer": 1.25341796875,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0029863580130040646,
          "weighted_parent_kl_before": 0.003794359741732478
        }
      },
      {
        "update": 12,
        "metrics": {
          "anchor_kl_minibatch": 0.0033795267663663253,
          "anchor_loss": 0.0003379526806384092,
          "approx_kl": 0.0006936760519238305,
          "clip_fraction": 0.0030517578125,
          "entropy": 0.3033664748072624,
          "grad_norm": 0.22718259878456593,
          "other_samples": 1764,
          "other_weight_effective": 0.7062069177627563,
          "parent_kl_after": 0.0030567485373467207,
          "parent_kl_after_other": 0.0024671286810189486,
          "parent_kl_after_role": 0.006719034165143967,
          "parent_kl_before": 0.003517285455018282,
          "parent_kl_before_other": 0.0034865522757172585,
          "parent_kl_before_role": 0.003708177013322711,
          "policy_loss": -0.0019218320667278022,
          "role_samples": 284,
          "role_weight_effective": 2.8248276710510254,
          "total_loss": -0.002999381104018539,
          "value_loss": 0.0032363241480197757,
          "weight_normalizer": 1.416015625,
          "weight_sum": 2048.000244140625,
          "weighted_parent_kl_after": 0.004132702946662903,
          "weighted_parent_kl_before": 0.003573368303477764
        }
      },
      {
        "update": 13,
        "metrics": {
          "anchor_kl_minibatch": 0.00505340431118384,
          "anchor_loss": 0.0005053404383943416,
          "approx_kl": 0.0003788078593061073,
          "clip_fraction": 0.0008544921875,
          "entropy": 0.31667909026145935,
          "grad_norm": 0.1574601656757295,
          "other_samples": 1815,
          "other_weight_effective": 0.7455406188964844,
          "parent_kl_after": 0.0032578131649643183,
          "parent_kl_after_other": 0.0017135600792244077,
          "parent_kl_after_role": 0.015287082642316818,
          "parent_kl_before": 0.0029954148922115564,
          "parent_kl_before_other": 0.002305121161043644,
          "parent_kl_before_role": 0.008372594602406025,
          "policy_loss": -0.0009184091759379953,
          "role_samples": 233,
          "role_weight_effective": 2.9821624755859375,
          "total_loss": 0.00422592120594345,
          "value_loss": 0.015611560607794672,
          "weight_normalizer": 1.34130859375,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.006318774074316025,
          "weighted_parent_kl_before": 0.0043636891059577465
        }
      },
      {
        "update": 14,
        "metrics": {
          "anchor_kl_minibatch": 0.005205160239711404,
          "anchor_loss": 0.0005205160323384916,
          "approx_kl": 0.00041901785789377755,
          "clip_fraction": 0.000244140625,
          "entropy": 0.22870932891964912,
          "grad_norm": 0.14905852638185024,
          "other_samples": 1875,
          "other_weight_effective": 0.7978184819221497,
          "parent_kl_after": 0.0027699803467839956,
          "parent_kl_after_other": 0.0018538645235821605,
          "parent_kl_after_role": 0.01269898097962141,
          "parent_kl_before": 0.002677744720131159,
          "parent_kl_before_other": 0.0014914341736584902,
          "parent_kl_before_role": 0.015535157173871994,
          "policy_loss": -0.0009714617626741529,
          "role_samples": 173,
          "role_weight_effective": 3.1912739276885986,
          "total_loss": 0.0035638500485219993,
          "value_loss": 0.012603777402546257,
          "weight_normalizer": 1.25341796875,
          "weight_sum": 2047.999755859375,
          "weighted_parent_kl_after": 0.004777441266924143,
          "weighted_parent_kl_before": 0.005277276039123535
        }
      },
      {
        "update": 15,
        "metrics": {
          "anchor_kl_minibatch": 0.004800337119377218,
          "anchor_loss": 0.00048003371739469003,
          "approx_kl": 0.000804996245278744,
          "clip_fraction": 0.0009765625,
          "entropy": 0.20218555442988873,
          "grad_norm": 0.16959313116967678,
          "other_samples": 1873,
          "other_weight_effective": 0.7959580421447754,
          "parent_kl_after": 0.0032880547223612666,
          "parent_kl_after_other": 0.0023677879944443703,
          "parent_kl_after_role": 0.013137537986040115,
          "parent_kl_before": 0.0026740040630102158,
          "parent_kl_before_other": 0.0016827741637825966,
          "parent_kl_before_role": 0.013282996602356434,
          "policy_loss": -0.0010850137332454324,
          "role_samples": 175,
          "role_weight_effective": 3.1838321685791016,
          "total_loss": 0.0006037850107531995,
          "value_loss": 0.006461241282522678,
          "weight_normalizer": 1.25634765625,
          "weight_sum": 2047.999755859375,
          "weighted_parent_kl_after": 0.0052977632731199265,
          "weighted_parent_kl_before": 0.004838683642446995
        }
      },
      {
        "update": 16,
        "metrics": {
          "anchor_kl_minibatch": 0.0054285338264890015,
          "anchor_loss": 0.0005428533950180281,
          "approx_kl": 0.000765888299611106,
          "clip_fraction": 0.001953125,
          "entropy": 0.2374650863930583,
          "grad_norm": 0.1810411810874939,
          "other_samples": 1861,
          "other_weight_effective": 0.7849751114845276,
          "parent_kl_after": 0.004172880668193102,
          "parent_kl_after_other": 0.0035259933210909367,
          "parent_kl_after_role": 0.010610619559884071,
          "parent_kl_before": 0.003853481262922287,
          "parent_kl_before_other": 0.0029874902684241533,
          "parent_kl_before_role": 0.01247171126306057,
          "policy_loss": -0.001616360357729718,
          "role_samples": 187,
          "role_weight_effective": 3.1399004459381104,
          "total_loss": -0.001334654152742587,
          "value_loss": 0.00422700667695608,
          "weight_normalizer": 1.27392578125,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0055571552366018295,
          "weighted_parent_kl_before": 0.005706614814698696
        }
      }
    ],
    "worker_active_seconds": null,
    "rollout_seconds": 502.3973857999663,
    "ppo_seconds": 69.89484520006226,
    "checkpoint_seconds": 2.367396999790799,
    "checkpoint_sha256": "1C24AB4ED84026A8E12C5A2209E3296765D0BAF99A45E7BC45DA9E56E1D4AAF3",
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
    "reference_forward_seconds": 2.3344229999929667,
    "completed_games": 204,
    "full_curriculum_distribution": {
      "total_samples": 32768,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 50,
          "sample_count": 5822,
          "percentage_training": 0.17767333984375,
          "learner_seats": {
            "0": 13,
            "1": 13,
            "2": 13,
            "3": 11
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
          "episode_count": 35,
          "sample_count": 6174,
          "percentage_training": 0.18841552734375,
          "learner_seats": {
            "0": 8,
            "1": 9,
            "2": 9,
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
          "sample_count": 8400,
          "percentage_training": 0.25634765625,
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
          "episode_count": 24,
          "sample_count": 3809,
          "percentage_training": 0.116241455078125,
          "learner_seats": {
            "0": 6,
            "1": 6,
            "2": 6,
            "3": 6
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 6,
            "SLD_v3+QB_v3+D0": 6,
            "SLD_v3+HHE_v3+D0": 6,
            "QB_v3+HHE_v3+D0": 6
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 12,
          "sample_count": 2047,
          "percentage_training": 0.062469482421875,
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
          "episode_count": 41,
          "sample_count": 6516,
          "percentage_training": 0.1988525390625,
          "learner_seats": {
            "0": 10,
            "1": 10,
            "2": 10,
            "3": 11
          },
          "composition_counts": {
            "P0+P0+P0": 11,
            "P1+P1+P1": 10,
            "P2+P2+P2": 10,
            "P0+P1+P2": 10
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 574.6596279998193
  },
  {
    "kind": "PILOT",
    "run": "s1U",
    "samples": 32768,
    "updates": 16,
    "role_samples": 3415,
    "buckets": {
      "ANCHOR_HISTORICAL": 5984,
      "STRATEGIC_DUAL": 5759,
      "MIXED_STRATEGIC_EXPERT": 8302,
      "EXPERT_CONTROL": 2254,
      "CONVERSION_CHALLENGE": 3929,
      "FROZEN_POOL": 6540
    },
    "telemetry": [
      {
        "update": 1,
        "metrics": {
          "anchor_kl_minibatch": 0.0001954285000849154,
          "anchor_loss": 1.9542850664855393e-05,
          "approx_kl": 0.0002881787822843762,
          "clip_fraction": 0.0023193359375,
          "entropy": 0.20322863664478064,
          "grad_norm": 0.15706267626956105,
          "other_samples": 1882,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0007516545010730624,
          "parent_kl_after_other": 0.0002053701173281297,
          "parent_kl_after_role": 0.006945071276277304,
          "parent_kl_before": 0.0,
          "parent_kl_before_other": 0.0,
          "parent_kl_before_role": 0.0,
          "policy_loss": -0.0014012939063832164,
          "role_samples": 166,
          "role_weight_effective": 1.0,
          "total_loss": -0.001659996050875634,
          "value_loss": 0.003508083478664048,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0007516545592807233,
          "weighted_parent_kl_before": 0.0
        }
      },
      {
        "update": 2,
        "metrics": {
          "anchor_kl_minibatch": 0.0011597076154430397,
          "anchor_loss": 0.00011597076354519231,
          "approx_kl": 0.00019371260896150488,
          "clip_fraction": 0.0009765625,
          "entropy": 0.3096730001270771,
          "grad_norm": 0.20396818034350872,
          "other_samples": 1737,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0013154482585377991,
          "parent_kl_after_other": 0.0003926301724277437,
          "parent_kl_after_role": 0.006469579413533211,
          "parent_kl_before": 0.0008877612999640405,
          "parent_kl_before_other": 0.0002738182374741882,
          "parent_kl_before_role": 0.004316762555390596,
          "policy_loss": -0.0010335721599403769,
          "role_samples": 311,
          "role_weight_effective": 1.0,
          "total_loss": -0.0017096460214816034,
          "value_loss": 0.0046093708369880915,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0013154482003301382,
          "weighted_parent_kl_before": 0.0008877612999640405
        }
      },
      {
        "update": 3,
        "metrics": {
          "anchor_kl_minibatch": 0.001628023397643119,
          "anchor_loss": 0.00016280234422083595,
          "approx_kl": 0.0003967414395447122,
          "clip_fraction": 0.0006103515625,
          "entropy": 0.3148642722517252,
          "grad_norm": 0.16980910766869783,
          "other_samples": 1826,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.002617273945361376,
          "parent_kl_after_other": 0.0014533262001350522,
          "parent_kl_after_role": 0.012191006913781166,
          "parent_kl_before": 0.0010985489934682846,
          "parent_kl_before_other": 0.0003880178846884519,
          "parent_kl_before_role": 0.00694282678887248,
          "policy_loss": -0.001054470776580274,
          "role_samples": 222,
          "role_weight_effective": 1.0,
          "total_loss": -0.0002231737444162718,
          "value_loss": 0.007634275505552068,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.002617273945361376,
          "weighted_parent_kl_before": 0.0010985489934682846
        }
      },
      {
        "update": 4,
        "metrics": {
          "anchor_kl_minibatch": 0.0019030458715860732,
          "anchor_loss": 0.00019030458952329354,
          "approx_kl": -0.0004669375998673786,
          "clip_fraction": 0.0003662109375,
          "entropy": 0.2311512315645814,
          "grad_norm": 0.2647478021681309,
          "other_samples": 1869,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.002126810315530747,
          "parent_kl_after_other": 0.001402995316311717,
          "parent_kl_after_role": 0.009684409946203232,
          "parent_kl_before": 0.0015840332489460707,
          "parent_kl_before_other": 0.0011595867108553648,
          "parent_kl_before_role": 0.00601582508534193,
          "policy_loss": -0.0008730237605050206,
          "role_samples": 179,
          "role_weight_effective": 1.0,
          "total_loss": 0.0010488663101568818,
          "value_loss": 0.008086195361102,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.002126810373738408,
          "weighted_parent_kl_before": 0.0015840332489460707
        }
      },
      {
        "update": 5,
        "metrics": {
          "anchor_kl_minibatch": 0.0020587958351825364,
          "anchor_loss": 0.00020587958533724304,
          "approx_kl": 0.00020906621375615941,
          "clip_fraction": 0.0040283203125,
          "entropy": 0.22809734754264355,
          "grad_norm": 0.21097730472683907,
          "other_samples": 1856,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.002123310841852799,
          "parent_kl_after_other": 0.0006576226442120969,
          "parent_kl_after_role": 0.016291631385684013,
          "parent_kl_before": 0.002299453131854534,
          "parent_kl_before_other": 0.0013270031195133924,
          "parent_kl_before_role": 0.011699803173542023,
          "policy_loss": -0.0011007031134795398,
          "role_samples": 192,
          "role_weight_effective": 1.0,
          "total_loss": -0.000321892905049026,
          "value_loss": 0.005707807751605287,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0021233109291642904,
          "weighted_parent_kl_before": 0.002299453131854534
        }
      },
      {
        "update": 6,
        "metrics": {
          "anchor_kl_minibatch": 0.0027753714530263096,
          "anchor_loss": 0.0002775371503958013,
          "approx_kl": 0.001213411792377883,
          "clip_fraction": 0.005859375,
          "entropy": 0.20930845383554697,
          "grad_norm": 0.1804218702018261,
          "other_samples": 1847,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.003520798869431019,
          "parent_kl_after_other": 0.0004907119437120855,
          "parent_kl_after_role": 0.031364429742097855,
          "parent_kl_before": 0.0022936530876904726,
          "parent_kl_before_other": 0.000568484072573483,
          "parent_kl_before_role": 0.018146324902772903,
          "policy_loss": -0.0016020259645301849,
          "role_samples": 201,
          "role_weight_effective": 1.0,
          "total_loss": -0.00029827184334862977,
          "value_loss": 0.00623860361520201,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.003520798869431019,
          "weighted_parent_kl_before": 0.0022936530876904726
        }
      },
      {
        "update": 7,
        "metrics": {
          "anchor_kl_minibatch": 0.0037074335268698633,
          "anchor_loss": 0.0003707433588715503,
          "approx_kl": 0.000740725747164106,
          "clip_fraction": 0.000732421875,
          "entropy": 0.21031295880675316,
          "grad_norm": 0.18988075712695718,
          "other_samples": 1877,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0031593815656378865,
          "parent_kl_after_other": 0.0008825592813082039,
          "parent_kl_after_role": 0.028151165693998337,
          "parent_kl_before": 0.0038849483244121075,
          "parent_kl_before_other": 0.0005238293088041246,
          "parent_kl_before_role": 0.04077863320708275,
          "policy_loss": -0.0017880643717944622,
          "role_samples": 171,
          "role_weight_effective": 1.0,
          "total_loss": -0.001917542853334453,
          "value_loss": 0.003205814806278795,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0031593814492225647,
          "weighted_parent_kl_before": 0.0038849483244121075
        }
      },
      {
        "update": 8,
        "metrics": {
          "anchor_kl_minibatch": 0.003999454362201504,
          "anchor_loss": 0.0003999454384029377,
          "approx_kl": 0.0005643530312227085,
          "clip_fraction": 0.0087890625,
          "entropy": 0.3049371503293514,
          "grad_norm": 0.28543957509100437,
          "other_samples": 1750,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.005282256985083222,
          "parent_kl_after_other": 0.0022526888642460108,
          "parent_kl_after_role": 0.02307334542274475,
          "parent_kl_before": 0.00346358516253531,
          "parent_kl_before_other": 0.001013388391584158,
          "parent_kl_before_role": 0.01785232126712799,
          "policy_loss": -0.0026241923915222287,
          "role_samples": 298,
          "role_weight_effective": 1.0,
          "total_loss": -0.0031929930119076744,
          "value_loss": 0.0041612511849962175,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.005282256752252579,
          "weighted_parent_kl_before": 0.00346358516253531
        }
      },
      {
        "update": 9,
        "metrics": {
          "anchor_kl_minibatch": 0.005670949118211865,
          "anchor_loss": 0.0005670949358318467,
          "approx_kl": 0.0013736765322391875,
          "clip_fraction": 0.0052490234375,
          "entropy": 0.32527231983840466,
          "grad_norm": 0.1782563477754593,
          "other_samples": 1823,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.006510109291411936,
          "parent_kl_after_other": 0.0038736900314688683,
          "parent_kl_after_role": 0.027870964258909225,
          "parent_kl_before": 0.005176669918000698,
          "parent_kl_before_other": 0.0023088224697858095,
          "parent_kl_before_role": 0.028412606567144394,
          "policy_loss": -0.0015455734683200717,
          "role_samples": 225,
          "role_weight_effective": 1.0,
          "total_loss": 0.0001785884815035388,
          "value_loss": 0.008819580922136083,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0065101091749966145,
          "weighted_parent_kl_before": 0.005176669918000698
        }
      },
      {
        "update": 10,
        "metrics": {
          "anchor_kl_minibatch": 0.0059994880866725,
          "anchor_loss": 0.000599948823946761,
          "approx_kl": 0.0003756048886316421,
          "clip_fraction": 0.001220703125,
          "entropy": 0.2240991210564971,
          "grad_norm": 0.17505286168307066,
          "other_samples": 1875,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.005566145991906524,
          "parent_kl_after_other": 0.004614150617271662,
          "parent_kl_after_role": 0.01588401570916176,
          "parent_kl_before": 0.006222838535904884,
          "parent_kl_before_other": 0.003345406148582697,
          "parent_kl_before_role": 0.03740888833999634,
          "policy_loss": -0.0011485234426800162,
          "role_samples": 173,
          "role_weight_effective": 1.0,
          "total_loss": -0.00028885963911307044,
          "value_loss": 0.005001412384444848,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.005566146224737167,
          "weighted_parent_kl_before": 0.006222838535904884
        }
      },
      {
        "update": 11,
        "metrics": {
          "anchor_kl_minibatch": 0.0037267860607244074,
          "anchor_loss": 0.0003726786126208026,
          "approx_kl": 0.00045532540571002755,
          "clip_fraction": 0.0037841796875,
          "entropy": 0.19006115570664406,
          "grad_norm": 0.17689584707841277,
          "other_samples": 1865,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.003635912900790572,
          "parent_kl_after_other": 0.0034187629353255033,
          "parent_kl_after_role": 0.0058489469811320305,
          "parent_kl_before": 0.003997405059635639,
          "parent_kl_before_other": 0.0033879007678478956,
          "parent_kl_before_role": 0.010209023021161556,
          "policy_loss": -0.0009906194463837892,
          "role_samples": 183,
          "role_weight_effective": 1.0,
          "total_loss": -7.70808692323044e-05,
          "value_loss": 0.004882942535914481,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0036359126679599285,
          "weighted_parent_kl_before": 0.003997405059635639
        }
      },
      {
        "update": 12,
        "metrics": {
          "anchor_kl_minibatch": 0.005801331921247765,
          "anchor_loss": 0.0005801331990369363,
          "approx_kl": 0.0014397609811567236,
          "clip_fraction": 0.003662109375,
          "entropy": 0.305461635813117,
          "grad_norm": 0.19301600940525532,
          "other_samples": 1737,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.006480138399638236,
          "parent_kl_after_other": 0.00399166252464056,
          "parent_kl_after_role": 0.020378796383738518,
          "parent_kl_before": 0.005239139311015606,
          "parent_kl_before_other": 0.004588724114000797,
          "parent_kl_before_role": 0.00887184590101242,
          "policy_loss": -0.0016600360395386815,
          "role_samples": 311,
          "role_weight_effective": 1.0,
          "total_loss": -0.0015662594378227368,
          "value_loss": 0.00513652028166689,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.006480138283222914,
          "weighted_parent_kl_before": 0.005239139311015606
        }
      },
      {
        "update": 13,
        "metrics": {
          "anchor_kl_minibatch": 0.0062513743177987635,
          "anchor_loss": 0.0006251374434214085,
          "approx_kl": 2.616512938402593e-05,
          "clip_fraction": 0.002685546875,
          "entropy": 0.29972328059375286,
          "grad_norm": 0.2030337955802679,
          "other_samples": 1833,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.006382576422765851,
          "parent_kl_after_other": 0.004355636425316334,
          "parent_kl_after_role": 0.023663416504859924,
          "parent_kl_before": 0.006309967953711748,
          "parent_kl_before_other": 0.004584475886076689,
          "parent_kl_before_role": 0.021020792424678802,
          "policy_loss": -0.0015955467824824154,
          "role_samples": 215,
          "role_weight_effective": 1.0,
          "total_loss": -0.0018333194602746516,
          "value_loss": 0.004268644610419869,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.006382576189935207,
          "weighted_parent_kl_before": 0.006309967953711748
        }
      },
      {
        "update": 14,
        "metrics": {
          "anchor_kl_minibatch": 0.004641667954274453,
          "anchor_loss": 0.0004641668074327754,
          "approx_kl": 0.0005997148182359524,
          "clip_fraction": 0.0009765625,
          "entropy": 0.19473225995898247,
          "grad_norm": 0.15412522479891777,
          "other_samples": 1864,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.005258595279883593,
          "parent_kl_after_other": 0.0027041598223149776,
          "parent_kl_after_role": 0.03113614022731781,
          "parent_kl_before": 0.00430526677519083,
          "parent_kl_before_other": 0.002446591854095459,
          "parent_kl_before_role": 0.02313445508480072,
          "policy_loss": -0.0009941342286765575,
          "role_samples": 184,
          "role_weight_effective": 1.0,
          "total_loss": 0.0017461917595937848,
          "value_loss": 0.008446962630841881,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.005258595570921898,
          "weighted_parent_kl_before": 0.00430526677519083
        }
      },
      {
        "update": 15,
        "metrics": {
          "anchor_kl_minibatch": 0.0055202631338033825,
          "anchor_loss": 0.0005520263330254238,
          "approx_kl": -6.383682284649694e-05,
          "clip_fraction": 0.0001220703125,
          "entropy": 0.20667639188468456,
          "grad_norm": 0.21949156932532787,
          "other_samples": 1871,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.005387670360505581,
          "parent_kl_after_other": 0.003323945915326476,
          "parent_kl_after_role": 0.02720252051949501,
          "parent_kl_before": 0.005553664639592171,
          "parent_kl_before_other": 0.0034559268970042467,
          "parent_kl_before_role": 0.027728058397769928,
          "policy_loss": -0.0009643293742556125,
          "role_samples": 177,
          "role_weight_effective": 1.0,
          "total_loss": 0.0006555141444550827,
          "value_loss": 0.006269160396186635,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.005387670360505581,
          "weighted_parent_kl_before": 0.005553664639592171
        }
      },
      {
        "update": 16,
        "metrics": {
          "anchor_kl_minibatch": 0.005837628472363576,
          "anchor_loss": 0.0005837628668814432,
          "approx_kl": 0.0008813924268906703,
          "clip_fraction": 0.000732421875,
          "entropy": 0.23046147171407938,
          "grad_norm": 0.17508203210309148,
          "other_samples": 1841,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.006671470124274492,
          "parent_kl_after_other": 0.004190165549516678,
          "parent_kl_after_role": 0.02873949520289898,
          "parent_kl_before": 0.005553137976676226,
          "parent_kl_before_other": 0.0033245107624679804,
          "parent_kl_before_role": 0.025373928248882294,
          "policy_loss": -0.0008691723342053592,
          "role_samples": 207,
          "role_weight_effective": 1.0,
          "total_loss": 0.00014688342707813717,
          "value_loss": 0.005473814555443823,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.00667147058993578,
          "weighted_parent_kl_before": 0.005553137976676226
        }
      }
    ],
    "worker_active_seconds": null,
    "rollout_seconds": 494.9689018998761,
    "ppo_seconds": 71.6306022000499,
    "checkpoint_seconds": 2.3997963999863714,
    "checkpoint_sha256": "3EF94EB58841863D05AF1AEAB883D03B42D3BDB40CB2D23A85AF8A3E020F4618",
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
    "reference_forward_seconds": 2.3491965000284836,
    "completed_games": 205,
    "full_curriculum_distribution": {
      "total_samples": 32768,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 51,
          "sample_count": 5984,
          "percentage_training": 0.1826171875,
          "learner_seats": {
            "0": 13,
            "1": 13,
            "2": 12,
            "3": 13
          },
          "composition_counts": {
            "D0+A+B": 8,
            "D0+A+C": 8,
            "D0+B+C": 7,
            "A+B+C": 7,
            "D0+D0+A": 7,
            "D0+D0+B": 7,
            "D0+D0+C": 7
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 34,
          "sample_count": 5759,
          "percentage_training": 0.175750732421875,
          "learner_seats": {
            "0": 8,
            "1": 8,
            "2": 9,
            "3": 9
          },
          "composition_counts": {
            "S_OLD+S_OLD+S_OLD": 6,
            "S_NEW+S_NEW+S_NEW": 6,
            "S_OLD+S_NEW+D0": 6,
            "S_OLD+S_NEW+A": 6,
            "S_OLD+S_NEW+B": 5,
            "S_OLD+S_NEW+C": 5
          }
        },
        "MIXED_STRATEGIC_EXPERT": {
          "episode_count": 46,
          "sample_count": 8302,
          "percentage_training": 0.25335693359375,
          "learner_seats": {
            "0": 12,
            "1": 12,
            "2": 12,
            "3": 10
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
          "episode_count": 13,
          "sample_count": 2254,
          "percentage_training": 0.06878662109375,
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
          "episode_count": 24,
          "sample_count": 3929,
          "percentage_training": 0.119903564453125,
          "learner_seats": {
            "0": 7,
            "1": 6,
            "2": 6,
            "3": 5
          },
          "composition_counts": {
            "S_NEW+D0+A": 8,
            "S_OLD+D0+B": 8,
            "S_NEW+D0+C": 8
          }
        },
        "FROZEN_POOL": {
          "episode_count": 41,
          "sample_count": 6540,
          "percentage_training": 0.1995849609375,
          "learner_seats": {
            "0": 10,
            "1": 10,
            "2": 10,
            "3": 11
          },
          "composition_counts": {
            "P0+P0+P0": 11,
            "P1+P1+P1": 10,
            "P2+P2+P2": 10,
            "P0+P1+P2": 10
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 568.9993004999124
  },
  {
    "kind": "PILOT",
    "run": "s1W",
    "samples": 32768,
    "updates": 16,
    "role_samples": 3413,
    "buckets": {
      "ANCHOR_HISTORICAL": 5791,
      "STRATEGIC_DUAL": 5725,
      "MIXED_STRATEGIC_EXPERT": 8783,
      "EXPERT_CONTROL": 2175,
      "CONVERSION_CHALLENGE": 3804,
      "FROZEN_POOL": 6490
    },
    "telemetry": [
      {
        "update": 1,
        "metrics": {
          "anchor_kl_minibatch": 0.00047307336814128575,
          "anchor_loss": 4.730733773428142e-05,
          "approx_kl": 0.0002807577029670938,
          "clip_fraction": 0.001953125,
          "entropy": 0.2032496565952897,
          "grad_norm": 0.1565695023164153,
          "other_samples": 1882,
          "other_weight_effective": 0.8043990731239319,
          "parent_kl_after": 0.0006926245550857857,
          "parent_kl_after_other": 0.00019886449445039034,
          "parent_kl_after_role": 0.006290554068982601,
          "parent_kl_before": 0.0,
          "parent_kl_before_other": 0.0,
          "parent_kl_before_role": 0.0,
          "policy_loss": -0.0013978929491713643,
          "role_samples": 166,
          "role_weight_effective": 3.2175962924957275,
          "total_loss": -0.0016291666543111205,
          "value_loss": 0.003507829605950974,
          "weight_normalizer": 1.2431640625,
          "weight_sum": 2048.00048828125,
          "weighted_parent_kl_after": 0.0017875849734991789,
          "weighted_parent_kl_before": 0.0
        }
      },
      {
        "update": 2,
        "metrics": {
          "anchor_kl_minibatch": 0.002074650728900451,
          "anchor_loss": 0.00020746507652802393,
          "approx_kl": 0.00029168339733587345,
          "clip_fraction": 0.0010986328125,
          "entropy": 0.30942364782094955,
          "grad_norm": 0.20499595906585455,
          "other_samples": 1737,
          "other_weight_effective": 0.6870177984237671,
          "parent_kl_after": 0.0010000376350944862,
          "parent_kl_after_other": 0.0003575588343665004,
          "parent_kl_after_role": 0.004588416311889887,
          "parent_kl_before": 0.0008140358841046691,
          "parent_kl_before_other": 0.0002616282436065376,
          "parent_kl_before_role": 0.0038993482012301683,
          "policy_loss": -0.0010537334601394832,
          "role_samples": 311,
          "role_weight_effective": 2.7480711936950684,
          "total_loss": -0.001635899861867074,
          "value_loss": 0.004609208772308193,
          "weight_normalizer": 1.45556640625,
          "weight_sum": 2047.9998779296875,
          "weighted_parent_kl_after": 0.00212313630618155,
          "weighted_parent_kl_before": 0.0017796838656067848
        }
      },
      {
        "update": 3,
        "metrics": {
          "anchor_kl_minibatch": 0.0022828839137218893,
          "anchor_loss": 0.00022828839428257197,
          "approx_kl": 0.0001313729280809639,
          "clip_fraction": 0.001708984375,
          "entropy": 0.3196476586163044,
          "grad_norm": 0.21571775246411562,
          "other_samples": 1814,
          "other_weight_effective": 0.7447272539138794,
          "parent_kl_after": 0.0015314760094042867,
          "parent_kl_after_other": 0.0006908803479745984,
          "parent_kl_after_role": 0.008047888986766338,
          "parent_kl_before": 0.0008316959138028324,
          "parent_kl_before_other": 0.00032532945624552667,
          "parent_kl_before_role": 0.004757117945700884,
          "policy_loss": -0.0015483804745599627,
          "role_samples": 234,
          "role_weight_effective": 2.9789090156555176,
          "total_loss": 0.00012314208288444206,
          "value_loss": 0.009279422141844407,
          "weight_normalizer": 1.3427734375,
          "weight_sum": 2047.999755859375,
          "weighted_parent_kl_after": 0.003194938413798809,
          "weighted_parent_kl_before": 0.0018337491201236844
        }
      },
      {
        "update": 4,
        "metrics": {
          "anchor_kl_minibatch": 0.0020753202406922355,
          "anchor_loss": 0.00020753202625201084,
          "approx_kl": -5.5541962865390815e-05,
          "clip_fraction": 0.0,
          "entropy": 0.26297605223953724,
          "grad_norm": 0.23470021970570087,
          "other_samples": 1867,
          "other_weight_effective": 0.7904284000396729,
          "parent_kl_after": 0.001380326779326424,
          "parent_kl_after_other": 0.0009120762115344405,
          "parent_kl_after_role": 0.006210292689502239,
          "parent_kl_before": 0.0011819499777629972,
          "parent_kl_before_other": 0.0008039941312745214,
          "parent_kl_before_role": 0.005080534145236015,
          "policy_loss": -0.0009599384502507746,
          "role_samples": 181,
          "role_weight_effective": 3.1617136001586914,
          "total_loss": 0.0004425084189279005,
          "value_loss": 0.007649352221051231,
          "weight_normalizer": 1.26513671875,
          "weight_sum": 2047.9998779296875,
          "weighted_parent_kl_after": 0.0023925502318888903,
          "weighted_parent_kl_before": 0.001998982159420848
        }
      },
      {
        "update": 5,
        "metrics": {
          "anchor_kl_minibatch": 0.0030129954393487424,
          "anchor_loss": 0.00030129954848234775,
          "approx_kl": 4.691586127592018e-05,
          "clip_fraction": 0.002685546875,
          "entropy": 0.22787840478122234,
          "grad_norm": 0.1505229603499174,
          "other_samples": 1834,
          "other_weight_effective": 0.7613382935523987,
          "parent_kl_after": 0.001794531912310049,
          "parent_kl_after_other": 0.0008749350672587752,
          "parent_kl_after_role": 0.00967556331306696,
          "parent_kl_before": 0.0011193770915269852,
          "parent_kl_before_other": 0.0005809008725918829,
          "parent_kl_before_role": 0.005734168458729982,
          "policy_loss": -0.001399923232384026,
          "role_samples": 214,
          "role_weight_effective": 3.0453531742095947,
          "total_loss": -0.000112465801066719,
          "value_loss": 0.006529883481562138,
          "weight_normalizer": 1.3134765625,
          "weight_sum": 2048.000244140625,
          "weighted_parent_kl_after": 0.0036754319444298744,
          "weighted_parent_kl_before": 0.002220751252025366
        }
      },
      {
        "update": 6,
        "metrics": {
          "anchor_kl_minibatch": 0.0048829102161107585,
          "anchor_loss": 0.0004882910343440017,
          "approx_kl": 0.0007897944342403207,
          "clip_fraction": 0.0037841796875,
          "entropy": 0.21307810954749584,
          "grad_norm": 0.190771141089499,
          "other_samples": 1859,
          "other_weight_effective": 0.7831739783287048,
          "parent_kl_after": 0.00282983819488436,
          "parent_kl_after_other": 0.0012581876944750547,
          "parent_kl_after_role": 0.01828855834901333,
          "parent_kl_before": 0.0018842770950868726,
          "parent_kl_before_other": 0.0009099474991671741,
          "parent_kl_before_role": 0.011467763222754002,
          "policy_loss": -0.0012881954899057746,
          "role_samples": 189,
          "role_weight_effective": 3.1326959133148193,
          "total_loss": -0.000653508715913631,
          "value_loss": 0.004554353799903765,
          "weight_normalizer": 1.27685546875,
          "weight_sum": 2047.999755859375,
          "weighted_parent_kl_after": 0.006181690841913223,
          "weighted_parent_kl_before": 0.003962225746363401
        }
      },
      {
        "update": 7,
        "metrics": {
          "anchor_kl_minibatch": 0.006984539533732459,
          "anchor_loss": 0.0006984539741097251,
          "approx_kl": 0.00015104760495887604,
          "clip_fraction": 0.002197265625,
          "entropy": 0.20250039361417294,
          "grad_norm": 0.16728911269456148,
          "other_samples": 1878,
          "other_weight_effective": 0.8006255030632019,
          "parent_kl_after": 0.0036496882676146924,
          "parent_kl_after_other": 0.0013940634671598673,
          "parent_kl_after_role": 0.028567707166075706,
          "parent_kl_before": 0.00258118798956275,
          "parent_kl_before_other": 0.0011803036322817206,
          "parent_kl_before_role": 0.0180568378418684,
          "policy_loss": -0.0013382455217652023,
          "role_samples": 170,
          "role_weight_effective": 3.2025020122528076,
          "total_loss": 6.823899457231164e-05,
          "value_loss": 0.0054660676687490195,
          "weight_normalizer": 1.2490234375,
          "weight_sum": 2048.000244140625,
          "weighted_parent_kl_after": 0.008617705665528774,
          "weighted_parent_kl_before": 0.005666638258844614
        }
      },
      {
        "update": 8,
        "metrics": {
          "anchor_kl_minibatch": 0.007175463921157643,
          "anchor_loss": 0.0007175464015745092,
          "approx_kl": 0.0010904853497777367,
          "clip_fraction": 0.0057373046875,
          "entropy": 0.3103792332112789,
          "grad_norm": 0.21356424177065492,
          "other_samples": 1748,
          "other_weight_effective": 0.6947082877159119,
          "parent_kl_after": 0.0028989475686103106,
          "parent_kl_after_other": 0.0013278404949232936,
          "parent_kl_after_role": 0.012053265236318111,
          "parent_kl_before": 0.004373553674668074,
          "parent_kl_before_other": 0.0017856131307780743,
          "parent_kl_before_role": 0.019452620297670364,
          "policy_loss": -0.0022480829065898433,
          "role_samples": 300,
          "role_weight_effective": 2.7788331508636475,
          "total_loss": -0.0026245687331538647,
          "value_loss": 0.004019520085421391,
          "weight_normalizer": 1.439453125,
          "weight_sum": 2047.9996337890625,
          "weighted_parent_kl_after": 0.0056936852633953094,
          "weighted_parent_kl_before": 0.008977068588137627
        }
      },
      {
        "update": 9,
        "metrics": {
          "anchor_kl_minibatch": 0.006376278834068216,
          "anchor_loss": 0.0006376278925017687,
          "approx_kl": 0.00038381519698305055,
          "clip_fraction": 0.001953125,
          "entropy": 0.30719390511512756,
          "grad_norm": 0.1521130627952516,
          "other_samples": 1831,
          "other_weight_effective": 0.7587995529174805,
          "parent_kl_after": 0.0041900138021446764,
          "parent_kl_after_other": 0.0018845124868676066,
          "parent_kl_after_role": 0.02364334650337696,
          "parent_kl_before": 0.0023471470922231674,
          "parent_kl_before_other": 0.0013040496269240975,
          "parent_kl_before_role": 0.011148585006594658,
          "policy_loss": -0.0015268963179551065,
          "role_samples": 217,
          "role_weight_effective": 3.035198211669922,
          "total_loss": -0.00021534619736485183,
          "value_loss": 0.007491721597034484,
          "weight_normalizer": 1.31787109375,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.008882165886461735,
          "weighted_parent_kl_before": 0.004470057785511017
        }
      },
      {
        "update": 10,
        "metrics": {
          "anchor_kl_minibatch": 0.008010327263036743,
          "anchor_loss": 0.0008010327437659726,
          "approx_kl": -9.057135957846185e-05,
          "clip_fraction": 0.0,
          "entropy": 0.22446049377322197,
          "grad_norm": 0.17478748317807913,
          "other_samples": 1866,
          "other_weight_effective": 0.7895142436027527,
          "parent_kl_after": 0.003218751691747457,
          "parent_kl_after_other": 0.0011912166373804212,
          "parent_kl_after_role": 0.0240065585821867,
          "parent_kl_before": 0.0034086876548826694,
          "parent_kl_before_other": 0.0012638723710551858,
          "parent_kl_before_role": 0.02539893239736557,
          "policy_loss": -0.0006577000895049423,
          "role_samples": 182,
          "role_weight_effective": 3.1580569744110107,
          "total_loss": 0.0008779889103607275,
          "value_loss": 0.00595852400874719,
          "weight_normalizer": 1.2666015625,
          "weight_sum": 2048.000244140625,
          "weighted_parent_kl_after": 0.007594288792461157,
          "weighted_parent_kl_before": 0.008037320338189602
        }
      },
      {
        "update": 11,
        "metrics": {
          "anchor_kl_minibatch": 0.0065257789683528244,
          "anchor_loss": 0.0006525779099320062,
          "approx_kl": 0.0011252617928221298,
          "clip_fraction": 0.001220703125,
          "entropy": 0.22250183019787073,
          "grad_norm": 0.12892835726961493,
          "other_samples": 1877,
          "other_weight_effective": 0.7996876239776611,
          "parent_kl_after": 0.0028760392451658845,
          "parent_kl_after_other": 0.0011867869179695845,
          "parent_kl_after_role": 0.021418297663331032,
          "parent_kl_before": 0.0029845896642655134,
          "parent_kl_before_other": 0.001254485105164349,
          "parent_kl_before_role": 0.02197527140378952,
          "policy_loss": -0.0005391251179389656,
          "role_samples": 171,
          "role_weight_effective": 3.1987504959106445,
          "total_loss": 0.0015294058248400688,
          "value_loss": 0.007281942787813023,
          "weight_normalizer": 1.25048828125,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0065902830101549625,
          "weighted_parent_kl_before": 0.006788658443838358
        }
      },
      {
        "update": 12,
        "metrics": {
          "anchor_kl_minibatch": 0.004700845369370654,
          "anchor_loss": 0.00047008454566821456,
          "approx_kl": 0.0006168823274492752,
          "clip_fraction": 0.0050048828125,
          "entropy": 0.3013271726667881,
          "grad_norm": 0.20899518113583326,
          "other_samples": 1746,
          "other_weight_effective": 0.6932972073554993,
          "parent_kl_after": 0.0016901578637771308,
          "parent_kl_after_other": 0.0011059526586905122,
          "parent_kl_after_role": 0.0050677149556577206,
          "parent_kl_before": 0.0036791495513170958,
          "parent_kl_before_other": 0.0017046390566974878,
          "parent_kl_before_role": 0.015094698406755924,
          "policy_loss": -0.0017166880425065756,
          "role_samples": 302,
          "role_weight_effective": 2.773188829421997,
          "total_loss": -0.002826178890245501,
          "value_loss": 0.0028673925407929346,
          "weight_normalizer": 1.4423828125,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0027260640636086464,
          "weighted_parent_kl_before": 0.007180330343544483
        }
      },
      {
        "update": 13,
        "metrics": {
          "anchor_kl_minibatch": 0.004009356911410578,
          "anchor_loss": 0.0004009356998722069,
          "approx_kl": 0.0010437385326440562,
          "clip_fraction": 0.002685546875,
          "entropy": 0.31527904979884624,
          "grad_norm": 0.1562264454551041,
          "other_samples": 1829,
          "other_weight_effective": 0.757116436958313,
          "parent_kl_after": 0.00337117473827675,
          "parent_kl_after_other": 0.002245476469397545,
          "parent_kl_after_role": 0.012772554531693459,
          "parent_kl_before": 0.0020590622443705797,
          "parent_kl_before_other": 0.0013917553005740047,
          "parent_kl_before_role": 0.007632140070199966,
          "policy_loss": -0.0013977732160128653,
          "role_samples": 219,
          "role_weight_effective": 3.028465747833252,
          "total_loss": 0.0003119113389402628,
          "value_loss": 0.008923078625230119,
          "weight_normalizer": 1.32080078125,
          "weight_sum": 2047.999755859375,
          "weighted_parent_kl_after": 0.005654614418745041,
          "weighted_parent_kl_before": 0.0034126711543649435
        }
      },
      {
        "update": 14,
        "metrics": {
          "anchor_kl_minibatch": 0.007575256546260789,
          "anchor_loss": 0.0007575256677228026,
          "approx_kl": 0.0001986181378015317,
          "clip_fraction": 0.00244140625,
          "entropy": 0.20955070666968822,
          "grad_norm": 0.18041345849633217,
          "other_samples": 1865,
          "other_weight_effective": 0.7886022329330444,
          "parent_kl_after": 0.004203515127301216,
          "parent_kl_after_other": 0.001859750016592443,
          "parent_kl_after_role": 0.028089430183172226,
          "parent_kl_before": 0.0027723826933652163,
          "parent_kl_before_other": 0.0014010523445904255,
          "parent_kl_before_role": 0.016747960820794106,
          "policy_loss": -0.0023691828246228397,
          "role_samples": 183,
          "role_weight_effective": 3.1544089317321777,
          "total_loss": 0.0008734925941098481,
          "value_loss": 0.009161313384538516,
          "weight_normalizer": 1.26806640625,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.009252944029867649,
          "weighted_parent_kl_before": 0.005726788192987442
        }
      },
      {
        "update": 15,
        "metrics": {
          "anchor_kl_minibatch": 0.009791419870452955,
          "anchor_loss": 0.0009791420088731684,
          "approx_kl": 3.473388551356038e-05,
          "clip_fraction": 0.00048828125,
          "entropy": 0.21237412188202143,
          "grad_norm": 0.17096227267757058,
          "other_samples": 1872,
          "other_weight_effective": 0.7950310707092285,
          "parent_kl_after": 0.005325961043126881,
          "parent_kl_after_other": 0.0021448649931699038,
          "parent_kl_after_role": 0.039161257445812225,
          "parent_kl_before": 0.00406693248078227,
          "parent_kl_before_other": 0.0019454889697954059,
          "parent_kl_before_role": 0.026631377637386322,
          "policy_loss": -0.000993696681689471,
          "role_samples": 176,
          "role_weight_effective": 3.180124282836914,
          "total_loss": 0.0007061164069455117,
          "value_loss": 0.005688823701348156,
          "weight_normalizer": 1.2578125,
          "weight_sum": 2047.9996337890625,
          "weighted_parent_kl_after": 0.012261146679520607,
          "weighted_parent_kl_before": 0.008691942319273949
        }
      },
      {
        "update": 16,
        "metrics": {
          "anchor_kl_minibatch": 0.010729333094786853,
          "anchor_loss": 0.0010729333298513666,
          "approx_kl": 0.0002856143428289215,
          "clip_fraction": 0.000244140625,
          "entropy": 0.2098281104117632,
          "grad_norm": 0.16594838025048375,
          "other_samples": 1850,
          "other_weight_effective": 0.7751703262329102,
          "parent_kl_after": 0.004591405100654811,
          "parent_kl_after_other": 0.0025101169012486935,
          "parent_kl_after_role": 0.024037785828113556,
          "parent_kl_before": 0.0049811131320893764,
          "parent_kl_before_other": 0.002213460626080632,
          "parent_kl_before_role": 0.030840490013360977,
          "policy_loss": -0.0009166352683678269,
          "role_samples": 198,
          "role_weight_effective": 3.1006813049316406,
          "total_loss": 0.0004029719530080911,
          "value_loss": 0.004689909546868876,
          "weight_normalizer": 1.2900390625,
          "weight_sum": 2047.9998779296875,
          "weighted_parent_kl_after": 0.008963528089225292,
          "weighted_parent_kl_before": 0.010795068927109241
        }
      }
    ],
    "worker_active_seconds": null,
    "rollout_seconds": 495.80508010002086,
    "ppo_seconds": 71.06868109991774,
    "checkpoint_seconds": 2.455601300112903,
    "checkpoint_sha256": "4BAF265DDDAEACFD96EF7F0662ECEAA9D8FA6D4D6868B8D8F4D41A5A8C5FBB22",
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
    "reference_forward_seconds": 2.2879159000585787,
    "completed_games": 205,
    "full_curriculum_distribution": {
      "total_samples": 32768,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 50,
          "sample_count": 5791,
          "percentage_training": 0.176727294921875,
          "learner_seats": {
            "0": 13,
            "1": 13,
            "2": 12,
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
          "episode_count": 35,
          "sample_count": 5725,
          "percentage_training": 0.174713134765625,
          "learner_seats": {
            "0": 9,
            "1": 8,
            "2": 9,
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
          "episode_count": 48,
          "sample_count": 8783,
          "percentage_training": 0.268035888671875,
          "learner_seats": {
            "0": 12,
            "1": 12,
            "2": 12,
            "3": 12
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 11,
            "S_NEW+SLD_v3+QB_v3": 6,
            "S_OLD+QB_v3+HHE_v3": 6,
            "S_NEW+QB_v3+HHE_v3": 10,
            "S_OLD+SLD_v3+HHE_v3": 10,
            "S_NEW+SLD_v3+HHE_v3": 5
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 13,
          "sample_count": 2175,
          "percentage_training": 0.066375732421875,
          "learner_seats": {
            "0": 4,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "SLD_v3+QB_v3+HHE_v3": 4,
            "SLD_v3+QB_v3+D0": 3,
            "SLD_v3+HHE_v3+D0": 3,
            "QB_v3+HHE_v3+D0": 3
          }
        },
        "CONVERSION_CHALLENGE": {
          "episode_count": 23,
          "sample_count": 3804,
          "percentage_training": 0.1160888671875,
          "learner_seats": {
            "0": 6,
            "1": 5,
            "2": 6,
            "3": 6
          },
          "composition_counts": {
            "S_NEW+D0+A": 8,
            "S_OLD+D0+B": 8,
            "S_NEW+D0+C": 7
          }
        },
        "FROZEN_POOL": {
          "episode_count": 40,
          "sample_count": 6490,
          "percentage_training": 0.19805908203125,
          "learner_seats": {
            "0": 9,
            "1": 11,
            "2": 10,
            "3": 10
          },
          "composition_counts": {
            "P0+P0+P0": 10,
            "P1+P1+P1": 10,
            "P2+P2+P2": 10,
            "P0+P1+P2": 10
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 569.3293625000515
  },
  {
    "kind": "PILOT",
    "run": "s2U",
    "samples": 12288,
    "updates": 6,
    "role_samples": 1256,
    "buckets": {
      "ANCHOR_HISTORICAL": 1801,
      "STRATEGIC_DUAL": 1949,
      "MIXED_STRATEGIC_EXPERT": 2372,
      "EXPERT_CONTROL": 1677,
      "CONVERSION_CHALLENGE": 1978,
      "FROZEN_POOL": 2511
    },
    "telemetry": [
      {
        "update": 1,
        "metrics": {
          "anchor_kl_minibatch": 0.00018911687862299686,
          "anchor_loss": 1.891168797651943e-05,
          "approx_kl": 0.000477597206554492,
          "clip_fraction": 0.0008544921875,
          "entropy": 0.2130466066300869,
          "grad_norm": 0.16058128839358687,
          "other_samples": 1883,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0007036722381599247,
          "parent_kl_after_other": 0.0004106152046006173,
          "parent_kl_after_role": 0.004048074595630169,
          "parent_kl_before": 0.0,
          "parent_kl_before_other": 0.0,
          "parent_kl_before_role": 0.0,
          "policy_loss": -0.0010515714529901743,
          "role_samples": 165,
          "role_weight_effective": 1.0,
          "total_loss": -0.001866798265837133,
          "value_loss": 0.0025926553644239902,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0007036722381599247,
          "weighted_parent_kl_before": 0.0
        }
      },
      {
        "update": 2,
        "metrics": {
          "anchor_kl_minibatch": 0.0012722674655378796,
          "anchor_loss": 0.00012722674910037313,
          "approx_kl": 0.0005357984573493013,
          "clip_fraction": 0.000244140625,
          "entropy": 0.32351211085915565,
          "grad_norm": 0.19106228463351727,
          "other_samples": 1742,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0013046897947788239,
          "parent_kl_after_other": 0.00044030003482475877,
          "parent_kl_after_role": 0.006225496530532837,
          "parent_kl_before": 0.0009406309109181166,
          "parent_kl_before_other": 0.0004287929623387754,
          "parent_kl_before_role": 0.0038544274866580963,
          "policy_loss": -0.0007751533412374556,
          "role_samples": 306,
          "role_weight_effective": 1.0,
          "total_loss": -0.0017313994176220149,
          "value_loss": 0.004303296373109333,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0013046897947788239,
          "weighted_parent_kl_before": 0.0009406309109181166
        }
      },
      {
        "update": 3,
        "metrics": {
          "anchor_kl_minibatch": 0.0013866578956367448,
          "anchor_loss": 0.00013866579138266388,
          "approx_kl": 0.0006307027815637412,
          "clip_fraction": 0.0003662109375,
          "entropy": 0.29503270983695984,
          "grad_norm": 0.16861828276887536,
          "other_samples": 1837,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.001971120247617364,
          "parent_kl_after_other": 0.0006315257051028311,
          "parent_kl_after_role": 0.013633846305310726,
          "parent_kl_before": 0.0010982315288856626,
          "parent_kl_before_other": 0.0004909980343654752,
          "parent_kl_before_role": 0.006384904496371746,
          "policy_loss": -0.0009244348620995879,
          "role_samples": 211,
          "role_weight_effective": 1.0,
          "total_loss": 0.0006263154791668057,
          "value_loss": 0.008724822633666918,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0019711200147867203,
          "weighted_parent_kl_before": 0.0010982315288856626
        }
      },
      {
        "update": 4,
        "metrics": {
          "anchor_kl_minibatch": 0.0025847111755865626,
          "anchor_loss": 0.00025847112101473613,
          "approx_kl": 0.00010348592149966862,
          "clip_fraction": 0.0013427734375,
          "entropy": 0.22804310731589794,
          "grad_norm": 0.2066090013831854,
          "other_samples": 1864,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0031734175863675773,
          "parent_kl_after_other": 0.001049010781571269,
          "parent_kl_after_role": 0.02469458244740963,
          "parent_kl_before": 0.0016679693944752216,
          "parent_kl_before_other": 0.000544181268196553,
          "parent_kl_before_role": 0.013052432797849178,
          "policy_loss": -0.0009647506303736009,
          "role_samples": 184,
          "role_weight_effective": 1.0,
          "total_loss": 7.814354921720224e-05,
          "value_loss": 0.006129708781372756,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0031734176445752382,
          "weighted_parent_kl_before": 0.0016679693944752216
        }
      },
      {
        "update": 5,
        "metrics": {
          "anchor_kl_minibatch": 0.0025836491549853235,
          "anchor_loss": 0.0002583649202279048,
          "approx_kl": 0.00012541545765998308,
          "clip_fraction": 0.001220703125,
          "entropy": 0.1985132908448577,
          "grad_norm": 0.2081951191648841,
          "other_samples": 1850,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.0024146372743416578,
          "parent_kl_after_other": 0.0008175019756890833,
          "parent_kl_after_role": 0.017337365075945854,
          "parent_kl_before": 0.002806656062602997,
          "parent_kl_before_other": 0.0006389797781594098,
          "parent_kl_before_role": 0.023060200735926628,
          "policy_loss": -0.0010153853945666924,
          "role_samples": 198,
          "role_weight_effective": 1.0,
          "total_loss": -0.0001689971577434335,
          "value_loss": 0.00514631241094321,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0024146372452378273,
          "weighted_parent_kl_before": 0.002806656062602997
        }
      },
      {
        "update": 6,
        "metrics": {
          "anchor_kl_minibatch": 0.003449124109465629,
          "anchor_loss": 0.0003449124169492279,
          "approx_kl": 0.0008023533728191978,
          "clip_fraction": 0.001708984375,
          "entropy": 0.21652532555162907,
          "grad_norm": 0.19249160587787628,
          "other_samples": 1856,
          "other_weight_effective": 1.0,
          "parent_kl_after": 0.004416325013153255,
          "parent_kl_after_other": 0.0024213672149926424,
          "parent_kl_after_role": 0.02370091713964939,
          "parent_kl_before": 0.0029750801622867584,
          "parent_kl_before_other": 0.0012947068316861987,
          "parent_kl_before_role": 0.01921868696808815,
          "policy_loss": -0.0014387313276529312,
          "role_samples": 192,
          "role_weight_effective": 1.0,
          "total_loss": -0.00015742157120257616,
          "value_loss": 0.006203300959896296,
          "weight_normalizer": 1.0,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.0044163246639072895,
          "weighted_parent_kl_before": 0.0029750801622867584
        }
      }
    ],
    "worker_active_seconds": null,
    "rollout_seconds": 151.500102500082,
    "ppo_seconds": 21.77718819997972,
    "checkpoint_seconds": 0.6983670999761671,
    "checkpoint_sha256": "36AA7C851441E1A28DE314C08E5B147F5FC53F647C51981C41A7A8ED8EAEE2BA",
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
    "reference_forward_seconds": 0.7165962998988107,
    "completed_games": 75,
    "full_curriculum_distribution": {
      "total_samples": 12288,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 15,
          "sample_count": 1801,
          "percentage_training": 0.14656575520833334,
          "learner_seats": {
            "0": 3,
            "1": 4,
            "2": 4,
            "3": 4
          },
          "composition_counts": {
            "D0+A+B": 3,
            "D0+A+C": 2,
            "D0+B+C": 2,
            "A+B+C": 2,
            "D0+D0+A": 2,
            "D0+D0+B": 2,
            "D0+D0+C": 2
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 12,
          "sample_count": 1949,
          "percentage_training": 0.15861002604166666,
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
          "episode_count": 13,
          "sample_count": 2372,
          "percentage_training": 0.19303385416666666,
          "learner_seats": {
            "0": 4,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 3,
            "S_NEW+SLD_v3+QB_v3": 2,
            "S_OLD+QB_v3+HHE_v3": 2,
            "S_NEW+QB_v3+HHE_v3": 3,
            "S_OLD+SLD_v3+HHE_v3": 2,
            "S_NEW+SLD_v3+HHE_v3": 1
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 12,
          "sample_count": 1677,
          "percentage_training": 0.136474609375,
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
          "sample_count": 1978,
          "percentage_training": 0.16097005208333334,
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
          "episode_count": 16,
          "sample_count": 2511,
          "percentage_training": 0.204345703125,
          "learner_seats": {
            "0": 4,
            "1": 4,
            "2": 4,
            "3": 4
          },
          "composition_counts": {
            "P0+P0+P0": 4,
            "P1+P1+P1": 4,
            "P2+P2+P2": 4,
            "P0+P1+P2": 4
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 173.97565780003788
  },
  {
    "kind": "PILOT",
    "run": "s2W",
    "samples": 12288,
    "updates": 6,
    "role_samples": 1278,
    "buckets": {
      "ANCHOR_HISTORICAL": 1801,
      "STRATEGIC_DUAL": 2216,
      "MIXED_STRATEGIC_EXPERT": 2372,
      "EXPERT_CONTROL": 1698,
      "CONVERSION_CHALLENGE": 1889,
      "FROZEN_POOL": 2312
    },
    "telemetry": [
      {
        "update": 1,
        "metrics": {
          "anchor_kl_minibatch": 0.0003445834868074371,
          "anchor_loss": 3.4458349412958e-05,
          "approx_kl": 0.000465348126454046,
          "clip_fraction": 0.0006103515625,
          "entropy": 0.21305692102760077,
          "grad_norm": 0.160331420134753,
          "other_samples": 1883,
          "other_weight_effective": 0.8053480386734009,
          "parent_kl_after": 0.0006637687183683738,
          "parent_kl_after_other": 0.000399804615881294,
          "parent_kl_after_role": 0.0036761595401912928,
          "parent_kl_before": 0.0,
          "parent_kl_before_other": 0.0,
          "parent_kl_before_role": 0.0,
          "policy_loss": -0.0010477799223735929,
          "role_samples": 165,
          "role_weight_effective": 3.2213921546936035,
          "total_loss": -0.0018476498589734547,
          "value_loss": 0.0025924814835889265,
          "weight_normalizer": 1.24169921875,
          "weight_sum": 2048.000244140625,
          "weighted_parent_kl_after": 0.0012501365272328258,
          "weighted_parent_kl_before": 0.0
        }
      },
      {
        "update": 2,
        "metrics": {
          "anchor_kl_minibatch": 0.002069365480565466,
          "anchor_loss": 0.00020693655096692964,
          "approx_kl": 0.00044006505095239845,
          "clip_fraction": 0.0001220703125,
          "entropy": 0.32347410172224045,
          "grad_norm": 0.19144153455272317,
          "other_samples": 1742,
          "other_weight_effective": 0.6904922723770142,
          "parent_kl_after": 0.0009751448378665373,
          "parent_kl_after_other": 0.0003892928652931005,
          "parent_kl_after_role": 0.0043102893978357315,
          "parent_kl_before": 0.0008785862592048943,
          "parent_kl_before_other": 0.00041463036905042827,
          "parent_kl_before_role": 0.003519799094647169,
          "policy_loss": -0.0008015474886633456,
          "role_samples": 306,
          "role_weight_effective": 2.7619690895080566,
          "total_loss": -0.0016782821185188368,
          "value_loss": 0.00430213930667378,
          "weight_normalizer": 1.4482421875,
          "weight_sum": 2048.000244140625,
          "weighted_parent_kl_after": 0.0020073980558663607,
          "weighted_parent_kl_before": 0.0016960622742772102
        }
      },
      {
        "update": 3,
        "metrics": {
          "anchor_kl_minibatch": 0.0012453737581381574,
          "anchor_loss": 0.0001245373787241988,
          "approx_kl": 0.0006812106248617056,
          "clip_fraction": 0.000732421875,
          "entropy": 0.28997058793902397,
          "grad_norm": 0.19787359749898314,
          "other_samples": 1827,
          "other_weight_effective": 0.7554407715797424,
          "parent_kl_after": 0.0006365411536535248,
          "parent_kl_after_other": 0.0004128769796807319,
          "parent_kl_after_role": 0.002485566074028611,
          "parent_kl_before": 0.0007838248275220394,
          "parent_kl_before_other": 0.0003608417755458504,
          "parent_kl_before_role": 0.004280611872673035,
          "policy_loss": -0.0011316534219076857,
          "role_samples": 221,
          "role_weight_effective": 3.0217630863189697,
          "total_loss": 0.0028281757986405864,
          "value_loss": 0.01346999651286751,
          "weight_normalizer": 1.32373046875,
          "weight_sum": 2048.0,
          "weighted_parent_kl_after": 0.001088737160898745,
          "weighted_parent_kl_before": 0.0016389964148402214
        }
      },
      {
        "update": 4,
        "metrics": {
          "anchor_kl_minibatch": 0.0017107399253291078,
          "anchor_loss": 0.00017107399526139488,
          "approx_kl": -5.275982130115153e-05,
          "clip_fraction": 0.0,
          "entropy": 0.264666841365397,
          "grad_norm": 0.18589601712301373,
          "other_samples": 1858,
          "other_weight_effective": 0.7822765707969666,
          "parent_kl_after": 0.0014079039974603802,
          "parent_kl_after_other": 0.0010669182520359755,
          "parent_kl_after_role": 0.004742384888231754,
          "parent_kl_before": 0.0008105546585284173,
          "parent_kl_before_other": 0.0005504293949343264,
          "parent_kl_before_role": 0.0033543058671057224,
          "policy_loss": -0.0008114349911920726,
          "role_samples": 190,
          "role_weight_effective": 3.129106283187866,
          "total_loss": 0.0006753425695933402,
          "value_loss": 0.007924743869807571,
          "weight_normalizer": 1.2783203125,
          "weight_sum": 2047.999755859375,
          "weighted_parent_kl_after": 0.00213389890268445,
          "weighted_parent_kl_before": 0.0013643890852108598
        }
      },
      {
        "update": 5,
        "metrics": {
          "anchor_kl_minibatch": 0.0026543345884419978,
          "anchor_loss": 0.0002654334657563595,
          "approx_kl": 0.00017661476977082202,
          "clip_fraction": 0.00048828125,
          "entropy": 0.22551762405782938,
          "grad_norm": 0.16852978616952896,
          "other_samples": 1858,
          "other_weight_effective": 0.7822765707969666,
          "parent_kl_after": 0.0019244425639044493,
          "parent_kl_after_other": 0.0012015742249786854,
          "parent_kl_after_role": 0.008993333205580711,
          "parent_kl_before": 0.0011952612549066544,
          "parent_kl_before_other": 0.0008107127505354583,
          "parent_kl_before_role": 0.00495573878288269,
          "policy_loss": -0.0009784384164959192,
          "role_samples": 190,
          "role_weight_effective": 3.129106283187866,
          "total_loss": -0.0008245574463217054,
          "value_loss": 0.004287247807951644,
          "weight_normalizer": 1.2783203125,
          "weight_sum": 2047.999755859375,
          "weighted_parent_kl_after": 0.003463505767285824,
          "weighted_parent_kl_before": 0.00201400532387197
        }
      },
      {
        "update": 6,
        "metrics": {
          "anchor_kl_minibatch": 0.004664765059715137,
          "anchor_loss": 0.0004664765128836734,
          "approx_kl": 0.0002902612668549409,
          "clip_fraction": 0.0029296875,
          "entropy": 0.2329199342057109,
          "grad_norm": 0.19316514395177364,
          "other_samples": 1842,
          "other_weight_effective": 0.7681920528411865,
          "parent_kl_after": 0.0031876832945272326,
          "parent_kl_after_other": 0.0017873246688395739,
          "parent_kl_after_role": 0.01570933684706688,
          "parent_kl_before": 0.0018383548595011234,
          "parent_kl_before_other": 0.001073314342647791,
          "parent_kl_before_role": 0.008679154329001904,
          "policy_loss": -0.001734697027131915,
          "role_samples": 206,
          "role_weight_effective": 3.072768211364746,
          "total_loss": -0.0017917825607582927,
          "value_loss": 0.0036112750822212547,
          "weight_normalizer": 1.3017578125,
          "weight_sum": 2048.000244140625,
          "weighted_parent_kl_after": 0.006090302020311356,
          "weighted_parent_kl_before": 0.003424106165766716
        }
      }
    ],
    "worker_active_seconds": null,
    "rollout_seconds": 150.65391689998796,
    "ppo_seconds": 22.963726299989503,
    "checkpoint_seconds": 0.6743285001139157,
    "checkpoint_sha256": "BEEB744979A9303627CA1160A7CB9DF16DF48EC6AE873552FCC4C891CB2F0F7B",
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
    "reference_forward_seconds": 0.7070769000565633,
    "completed_games": 76,
    "full_curriculum_distribution": {
      "total_samples": 12288,
      "buckets": {
        "ANCHOR_HISTORICAL": {
          "episode_count": 15,
          "sample_count": 1801,
          "percentage_training": 0.14656575520833334,
          "learner_seats": {
            "0": 3,
            "1": 4,
            "2": 4,
            "3": 4
          },
          "composition_counts": {
            "D0+A+B": 3,
            "D0+A+C": 2,
            "D0+B+C": 2,
            "A+B+C": 2,
            "D0+D0+A": 2,
            "D0+D0+B": 2,
            "D0+D0+C": 2
          }
        },
        "STRATEGIC_DUAL": {
          "episode_count": 14,
          "sample_count": 2216,
          "percentage_training": 0.18033854166666666,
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
          "episode_count": 13,
          "sample_count": 2372,
          "percentage_training": 0.19303385416666666,
          "learner_seats": {
            "0": 4,
            "1": 3,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "S_OLD+SLD_v3+QB_v3": 3,
            "S_NEW+SLD_v3+QB_v3": 2,
            "S_OLD+QB_v3+HHE_v3": 2,
            "S_NEW+QB_v3+HHE_v3": 3,
            "S_OLD+SLD_v3+HHE_v3": 2,
            "S_NEW+SLD_v3+HHE_v3": 1
          }
        },
        "EXPERT_CONTROL": {
          "episode_count": 12,
          "sample_count": 1698,
          "percentage_training": 0.13818359375,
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
          "episode_count": 10,
          "sample_count": 1889,
          "percentage_training": 0.15372721354166666,
          "learner_seats": {
            "0": 2,
            "1": 2,
            "2": 3,
            "3": 3
          },
          "composition_counts": {
            "S_NEW+D0+A": 4,
            "S_OLD+D0+B": 3,
            "S_NEW+D0+C": 3
          }
        },
        "FROZEN_POOL": {
          "episode_count": 16,
          "sample_count": 2312,
          "percentage_training": 0.18815104166666666,
          "learner_seats": {
            "0": 4,
            "1": 4,
            "2": 4,
            "3": 4
          },
          "composition_counts": {
            "P0+P0+P0": 4,
            "P1+P1+P1": 4,
            "P2+P2+P2": 4,
            "P0+P1+P2": 4
          }
        }
      }
    },
    "timed_rollout_ppo_checkpoint_seconds": 174.29197170009138
  },
  {
    "kind": "FORMAL",
    "run": "s0U",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "FORMAL",
    "run": "s0W",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "FORMAL",
    "run": "s1U",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "FORMAL",
    "run": "s1W",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "FORMAL",
    "run": "s2U",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  },
  {
    "kind": "FORMAL",
    "run": "s2W",
    "samples": 0,
    "updates": 0,
    "role_samples": 0,
    "buckets": {},
    "telemetry": [],
    "worker_active_seconds": null,
    "rollout_seconds": 0,
    "ppo_seconds": 0,
    "checkpoint_seconds": 0
  }
]

## 工程验收与保留的尝试

### G1：PASS
- C:\Python\Python314\python.exe -m pytest --maxfail=1 -p tests.training.f25_legacy_compat -p tests.training.f27_legacy_web_compat -q --basetemp runs/f27_f30_g1_pytest_tmp -o cache_dir=runs/f30_g1_pytest_cache：exit=0，4893.381175s，log SHA=F9AAF80996EBC78A6320AEC10C5E7C1016704C698F663E38FD00A05CF332DBB0
  实际pytest汇总：['695 passed in 4891.20s (1:21:31)']
- C:\Python\Python314\python.exe -m ruff check src tests scripts validation：exit=0，0.346620s，log SHA=82B3E6A6C090A57601D22943BD23FCA9218D1031DBE5A7B754092F9A156B4F18
- C:\Python\Python314\python.exe -m ruff format --check scripts/stage_f30.py scripts/train_stage_f30.py scripts/evaluate_stage_f30.py tests/training/test_stage_f30_training.py tests/training/test_stage_f30_evaluation.py tests/training/f25_legacy_compat.py tests/training/f27_legacy_web_compat.py tests/training/test_stage_f30_weighting.py：exit=0，0.321640s，log SHA=8E93D18AE56550D4EEF2FEAC77E6630617C7E169246E56E39C75D58B46167985
- C:\Python\Python314\python.exe -m mypy src --cache-dir runs/f30_g1_mypy_cache：exit=0，25.916907s，log SHA=EBC452C04843A6E276FCBCB457BB24C28FD326FFD6DBABB8C368B2549602046E
- C:\Python\Python314\python.exe -m mypy scripts/stage_f30.py scripts/train_stage_f30.py scripts/evaluate_stage_f30.py --follow-imports=silent --cache-dir runs/f30_g1_mypy_cache：exit=0，21.101051s，log SHA=281A094C39385B4D7B53E5DB635F52158036861433C2A4975B9039E77A627A24
- C:\Python\Python314\python.exe -m compileall -q src scripts tests validation：exit=0，0.340322s，log SHA=E3B0C44298FC1C149AFBF4C8996FB92427AE41E4649B934CA495991B7852B855
- C:\Python\Python314\python.exe scripts/play_random_games.py --games 10 --seed 0：exit=0，0.647876s，log SHA=98B289718609A1ED2619AA30F2E7A48BBEEB09469B8C163028060B9CF328A9EF
- C:\Python\Python314\python.exe scripts/validate_cross_process_replay.py --games 2 --seed 0：exit=0，1.313881s，log SHA=C6237684F7B6C20F8D470A59DB72531F2977578577FFE1704959255D8EE509ED
### G5：未完成

生产数量不含独立仪器训练和重放；全量套件也包含历史实验仪器回归。
完整G1包含新F30整局仪器64局；G5未运行时计0（完成时含64）。定向第二轮额外64局，均与生产量分开。
早期Ruff导入/长行、mypy本轮类型问题及所有失败/未完成尝试完整保留，未记生产update。

### 开发命令凭证
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "pytest", "tests/training/test_stage_f30_evaluation.py::test_statistical_direction_zero_difference_and_strict_inputs", "tests/training/test_stage_f30_weighting.py::test_pilot_uses_sixteen_updates_and_last_eight_timing", "-q", "--basetemp", "runs/f30_final_fast_checks", "-o", "cache_dir=runs/f30_targeted_cache"], "ended_at": 1791462274.4810257, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_final_fast_checks.log", "log_sha256": "363D39CE015196A5A7090282BD0BCD903A798BC0C241FD419EFFDB9F42399287", "seconds": 2.851872682571411, "started_at": 1791462271.6291533, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "ruff", "format", "scripts/evaluate_stage_f30.py", "tests/training/test_stage_f30_evaluation.py"], "ended_at": 1791462198.6701312, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_final_format.log", "log_sha256": "96A977F329EC3C59092D40E041A019B49DCF03CA04055E177AA0CCB8C27234DF", "seconds": 0.24672555923461914, "started_at": 1791462198.423406, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "ruff", "format", "scripts/stage_f30.py", "scripts/train_stage_f30.py", "scripts/evaluate_stage_f30.py", "tests/training/test_stage_f30_training.py", "tests/training/test_stage_f30_evaluation.py", "tests/training/test_stage_f30_weighting.py"], "ended_at": 1791460686.1397986, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_format_02.log", "log_sha256": "18E6D980F3240B191032244B3052F2BA69C5625810C41885654EB7D5488AC1E1", "seconds": 0.24394655227661133, "started_at": 1791460685.895852, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "ruff", "format", "scripts/stage_f30.py", "scripts/train_stage_f30.py", "tests/training/test_stage_f30_training.py", "tests/training/test_stage_f30_weighting.py"], "ended_at": 1791461493.9325826, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_format_03.log", "log_sha256": "ECADCAB6BA8DB65F26E491B8A5ABF181E94E6E96CF96718DC2E4C83E7C8AB2C5", "seconds": 0.2444911003112793, "started_at": 1791461493.6880918, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "ruff", "check", "--fix", "scripts/stage_f30.py", "scripts/train_stage_f30.py", "scripts/evaluate_stage_f30.py", "tests/training/test_stage_f30_training.py", "tests/training/test_stage_f30_evaluation.py", "tests/training/test_stage_f30_weighting.py"], "ended_at": 1791460683.2921247, "exit_code": 1, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_imports_fix.log", "log_sha256": "1290558F59721B86C8AFABEAE616202ACF759291F8DA07A1D0641A8E457BF7C3", "seconds": 0.2489030361175537, "started_at": 1791460683.0432217, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "ruff", "format", "scripts/stage_f30.py", "scripts/train_stage_f30.py", "scripts/evaluate_stage_f30.py", "tests/training/test_stage_f30_training.py", "tests/training/test_stage_f30_evaluation.py", "tests/training/test_stage_f30_weighting.py"], "ended_at": 1791460624.8915625, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_initial_format.log", "log_sha256": "9A5245D2C7957A6CBA6BBC41ED0760427C73D5E3F3C67F8541B2A77B26573071", "seconds": 0.24002456665039062, "started_at": 1791460624.6515381, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "ruff", "check", "scripts/stage_f30.py", "scripts/train_stage_f30.py", "scripts/evaluate_stage_f30.py", "tests/training/test_stage_f30_training.py", "tests/training/test_stage_f30_evaluation.py", "tests/training/test_stage_f30_weighting.py"], "ended_at": 1791460635.286817, "exit_code": 1, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_initial_lint.log", "log_sha256": "B136415DA98744667D4BF101D3444657F1580378A8F41AA93A653EE9008B3974", "seconds": 0.23992919921875, "started_at": 1791460635.0468879, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "mypy", "scripts/stage_f30.py", "scripts/train_stage_f30.py", "scripts/evaluate_stage_f30.py", "--follow-imports=silent", "--cache-dir", "runs/f30_dev_mypy_cache"], "ended_at": 1791460654.2362134, "exit_code": 1, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_initial_types.log", "log_sha256": "7BCBDEA2162113D30969C4B0AC0C2DF4AA3603784DCED6D2828CFF8BB3F3A116", "seconds": 18.972304821014404, "started_at": 1791460635.2639086, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "ruff", "check", "src", "tests", "scripts", "validation"], "ended_at": 1791461519.8357866, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_lint_02.log", "log_sha256": "82B3E6A6C090A57601D22943BD23FCA9218D1031DBE5A7B754092F9A156B4F18", "seconds": 0.24358630180358887, "started_at": 1791461519.5922005, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-c", "from maintenance_guard import chronological_descendants; p={2:1,3:2,4:1,5:4}; b={1:100.,2:90.,3:110.,4:101.,5:102.}; assert chronological_descendants(1,100.,p,b)=={4:101.,5:102.}; print('Chronological ancestry rejects reused-parent orphan subtree')"], "ended_at": 1791469750.4580724, "exit_code": 1, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_maintenance_guard_probe.log", "log_sha256": "4E508612B7694EB4B0B4CCC65C84A7E5B4BAC2755FB73B43FE6AE2AA6B6134B0", "seconds": 0.23610663414001465, "started_at": 1791469750.2219658, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-c", "import sys; sys.path.insert(0,'runs/engineering_validation/stage_f30'); from maintenance_guard import chronological_descendants; p={2:1,3:2,4:1,5:4}; b={1:100.,2:90.,3:110.,4:101.,5:102.}; assert chronological_descendants(1,100.,p,b)=={4:101.,5:102.}; print('Chronological ancestry rejects reused-parent orphan subtree')"], "ended_at": 1791469796.9975069, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_maintenance_guard_probe_02.log", "log_sha256": "FED0D627DF2649A4ECA24EA783783080F477F289550BBF927C86FDC0FC4B9301", "seconds": 1.519777536392212, "started_at": 1791469795.4777293, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "pytest", "tests/training/test_stage_f30_weighting.py", "-k", "weights or per_row or long_scale", "-q", "--basetemp", "runs/f30_dev_math_01", "-o", "cache_dir=runs/f30_dev_math_cache"], "ended_at": 1791460703.3340278, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_math_tests.log", "log_sha256": "4D6CDAD53B7E570BBDF387A8D781EC94D403CC5FCA87A04A53C91ECA5274D8E7", "seconds": 6.598842144012451, "started_at": 1791460696.7351859, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\backup.py", "source"], "ended_at": 1791468249.175286, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_source_backup.log", "log_sha256": "656A888DDFC7B22BB4BC427A5A1178A56FC285BA8B6A3EA3C3D5B11DE9784C65", "seconds": 5.596322059631348, "started_at": 1791468243.5789642, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "pytest", "tests/training/test_stage_f30_training.py", "tests/training/test_stage_f30_evaluation.py", "tests/training/test_stage_f30_weighting.py", "-q", "--maxfail=1", "-p", "tests.training.f25_legacy_compat", "-p", "tests.training.f27_legacy_web_compat", "--basetemp", "runs/f30_targeted_attempt_01", "-o", "cache_dir=runs/f30_targeted_cache"], "ended_at": 1791461309.1740901, "exit_code": 1, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_targeted_attempt_01.log", "log_sha256": "C61CE3C76910F267BB911C1CDE12DE7A5608CF38E1A13778BA08986CF35D25FB", "seconds": 587.1888155937195, "started_at": 1791460721.9852748, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "pytest", "tests/training/test_stage_f30_evaluation.py", "tests/training/test_stage_f30_weighting.py", "tests/training/test_stage_f30_training.py::test_old_publication_fixture_refuses_f30_scope", "-q", "--maxfail=1", "-p", "tests.training.f25_legacy_compat", "-p", "tests.training.f27_legacy_web_compat", "--basetemp", "runs/f30_targeted_attempt_02", "-o", "cache_dir=runs/f30_targeted_cache"], "ended_at": 1791461861.9661932, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_targeted_attempt_02.log", "log_sha256": "9C81D208C1821FF9EE37C129AE0A69C7A9EBC9241107F44A8BDEE57D0E6B8C26", "seconds": 365.6008722782135, "started_at": 1791461496.3653212, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "runs/engineering_validation/stage_f30/terminal.py", "verify"], "ended_at": 1791470076.792298, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_terminal_verify.log", "log_sha256": "3345E2AF64CF28B7CB1BE81A43EFB39002A5F4DFF240E7E6AFB224AEE53EBCEC", "seconds": 9.316729068756104, "started_at": 1791470067.475569, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "mypy", "scripts/stage_f30.py", "scripts/train_stage_f30.py", "scripts/evaluate_stage_f30.py", "--follow-imports=silent", "--cache-dir", "runs/f30_dev_mypy_cache"], "ended_at": 1791460698.0616517, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_types_02.log", "log_sha256": "281A094C39385B4D7B53E5DB635F52158036861433C2A4975B9039E77A627A24", "seconds": 1.098867654800415, "started_at": 1791460696.9627843, "survivors": [], "timed_out": false}
{"command": ["C:\\Python\\Python314\\python.exe", "-m", "mypy", "scripts/stage_f30.py", "scripts/train_stage_f30.py", "scripts/evaluate_stage_f30.py", "--follow-imports=silent", "--cache-dir", "runs/f30_dev_mypy_cache"], "ended_at": 1791461520.6632786, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\engineering_validation\\stage_f30\\f30_types_03.log", "log_sha256": "281A094C39385B4D7B53E5DB635F52158036861433C2A4975B9039E77A627A24", "seconds": 1.1110031604766846, "started_at": 1791461519.5522757, "survivors": [], "timed_out": false}

## 预算、时间表、当前屏障与缺失

null
{
  "evaluation_dispatch_stop_at": 1791514020.788159,
  "evaluation_finish_at": 1791514920.788159,
  "g5_reserve_seconds": 6179.211841225624,
  "manifest_hash": "BCEE6E19E6DFC10F3C26AB373AAE16E4A993DCEDEEDA379063EF8ABCDD364195",
  "validation_finish_at": 1791521100.0,
  "validation_g1_sha256": "D1638B4CFD399CCA2AAA1E4E3E40B20FE9AFB54F4EC6A43203AF3B5FDA8B558E",
  "window_hash": "EC01C809764A09C949134EF43089567C87ED7DBF926D9F85EFF86AE0798A069F",
  "window_id": "0001"
}
屏障：[]
缺失：null
当前NEEDS_HANDOFF不能直接用--resume-paused继续；须先修复、重新验收和明确授权执行版本。

统计未评估，正式数据或G5不足；不读取部分效果。

全部固定门槛均NOT_ASSESSED：
1.W-U在22非POOL桌排名改善≥0.10且95%下界>0；
2.至少两个训练重复改善>0、全部≥−0.10；
3.W-PARENT六POOL改善≥0.10且下界>0；
4.W-U六POOL下界≥−0.10；
5.M1/M2/M3/M4/M13/X01逐桌排名下界≥−0.10、第一组比例下界≥−0.03；
6.W-PARENT全部28桌点估计≥−0.10、宏平均下界≥0；
7.训练、课程、恢复、完整评测及G5通过。当前尚未获得这些证据。

## 提前停止与进程归属证据

{
  "detected_at": 1791468997.3547618,
  "factual_limit": "Registry membership does not prove process ownership; executable and earlier exit cause unknown",
  "manifest_started_at": 1791459933.7385058,
  "reason": "PROCESS_PREDATES_EXPERIMENT_CANNOT_AUTHENTICATE_F30_OWNERSHIP",
  "records": [
    {
      "identity_alive": false,
      "record": {
        "created_at": 1791174112.96101,
        "owner_pid": 62516,
        "pid": 34804,
        "purpose": "descendant",
        "window_id": "0001"
      },
      "record_sha256": "6EEEEE9311C3C4F5B74BE76AD25120F88F396A8AC8406324866FC472A5D6ADFF"
    }
  ],
  "source_sha256": "3F5822894BCF8544BAB23C62E0433D2A10F9DDA3BC1F9B2D3A60EB1D04BFBE7A",
  "training_effects_assessed": false
}
{
  "all_log_sha256": "B630CFD74DEAA199378071B72856DD0D3993C02CC085ED1C51F7607F05CBCD73",
  "execution_status": {
    "controller_created": 1791468249.6273384,
    "controller_pid": 50812,
    "learning_evidence_status": "NOT_ASSESSED",
    "reason": "UNEXPECTED_CONTROLLER_EXIT",
    "status": "NEEDS_HANDOFF",
    "window_id": "0001"
  },
  "explanatory_limit": "Cannot determine executable or prior exit cause of pre-experiment PID from present registry. Git failure causation unknown.",
  "frozen_source_unchanged": "3F5822894BCF8544BAB23C62E0433D2A10F9DDA3BC1F9B2D3A60EB1D04BFBE7A",
  "issue_sha256": "E0568634807813666D0CB69D11432F14AA67597F9FB8A66088CC0D546937A5BC",
  "next_action": "Repair ownership authentication and pause exception handling; independent complete validation and explicit authorization before any new execution version.",
  "pause_result_published": false,
  "recorded_at": 1791469798.4462657,
  "requested_by": "AUTOMATED_ENGINEERING_SAFETY",
  "user_requested": false
}
无正常pause_result，因此不提供直接--resume-paused自动接续指令；NEEDS_HANDOFF须先修复与明确授权。
完整all控制器异常原文保存在windows/0001/all_controller.log，不把Git异常归因于策略约束。
维护命令另加创建时间祖先链守卫及独立watchdog；仅修交付辅助，冻结实验源未修改。
{
  "at": 1791469905.2180405,
  "experiment_state_unchanged": true,
  "node": {
    "child_created": 1791469903.7247086,
    "child_pid": 62620,
    "owner_created": 1791469902.595028,
    "owner_pid": 62336,
    "watchdog_created": 1791469903.7310963,
    "watchdog_pid": 64460
  },
  "status": "PASS",
  "training_updates": 0
}

24seed探索性，父模型重复引用不增加训练重复；机制复用2seed，不证明角色改变致败。

## 哈希、Git与交付

{
  "manifest.json": "BCEE6E19E6DFC10F3C26AB373AAE16E4A993DCEDEEDA379063EF8ABCDD364195",
  "input_manifest.json": "38E996154165063799D5F3DFCDFE74828424650388285D831A2077CD02224469",
  "source_manifest.json": "3F5822894BCF8544BAB23C62E0433D2A10F9DDA3BC1F9B2D3A60EB1D04BFBE7A",
  "seed_manifest.json": "73F5907C0F20B5DE773A6DA246E1A26BC196A5244A3E793EEE074F603B5D59A0",
  "PREPARATION_READY.json": "9F76D7EDB39C8AA7BBA26CDFDC4511F290C39971FBAE8E6D4E93157D9AC02D3A",
  "local_backup.json": "4E413908A143171829593CD1776174BFBA50FB0E32B7A620D27B97B9D4B78B0F",
  "validation_g1.json": "D1638B4CFD399CCA2AAA1E4E3E40B20FE9AFB54F4EC6A43203AF3B5FDA8B558E"
}
父SHA：580CBF55FA05022F126656E28758B0445D2E8E1DBF94BEFAC44F0B5AB2A6D349
源提交：5ec565a532760a3ec864df7f643c4d5d8300981d
分支codex/stage-f30-role-weighted-parent-anchor，origin1106266806/puerto-rico-rl。
仅本轮文件提交，33历史未跟踪保留；main/Tag/D0/H1未改，不消费真人，不自动下一轮。
报告独立提交/有限push之后delivery_receipt绑定实际文件SHA/Gitblob/完整commit/远程及最终进程核验。
源码远程状态：{"attempts": [{"ended_at": 1791468248.6570396, "exit_code": 0, "log_path": "D:\\spark\\编程练习\\波多黎各\\runs\\ppo_baseline\\stage_f30_role_weighted_parent_anchor\\windows\\0001\\push_source_1.log", "log_sha256": "872992F75F889E01CCDDAADD61173098D8E00E0EEA4785904CF2496EF8535D50", "started_at": 1791468245.6580865, "timed_out": false}], "backup_status": "SYNCED", "branch": "codex/stage-f30-role-weighted-parent-anchor", "command": ["git", "-c", "http.version=HTTP/1.1", "push", "-u", "origin", "codex/stage-f30-role-weighted-parent-anchor"], "local_commit": "5ec565a532760a3ec864df7f643c4d5d8300981d", "recorded_at": 1791468248.7082605, "remote_verified_commit": "5ec565a532760a3ec864df7f643c4d5d8300981d", "verification_method": "ordinary successful push and matching tracking ref"}
模型及运行数据本地忽略，不宣称Git异地备份。未知耗时null。
