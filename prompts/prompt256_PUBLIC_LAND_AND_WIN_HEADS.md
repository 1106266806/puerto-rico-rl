# 公开土地记牌和下一阶段的四输出架构

## 用户原文

> 那就先把新版模拟器的农庄规则修复一下，另外设计一轮加入土地记牌信息的对照实验，先不跑，不要影响另一个窗口正在进行的实验，后续训练以新版模拟器为准。

> 要不我直接停止这一轮？由你先把模拟器修好？否则这一轮基于旧模拟器的实验收益也有限？你怎么看？

> 好的具体实验还是由astra light来做。

> 好的那就把这部分插进我们这阶段的训练大纲中

> 把下阶段的架构也表明一下

```text
                 Transformer
                      │
      ┌─────────┬─────┴─────┬──────────┐
      │         │           │          │
   Policy     Value       Win        Action-Win
      │         │           │          │
   动作偏好   综合价值    当前夺冠率   各动作夺冠率
是这个吗
```

## 对应交付

[新版模拟器的先行修复](https://github.com/1106266806/puerto-rico-rl/blob/fde3d0eecc20c1d98e612405f4fc99f9c6f442e3/prompts/prompt135_BATTLE_HACIENDA_AND_PUBLIC_LAND_DESIGN.md)独立存档。[大纲](../docs/evolver-strength-training-outline.md)和[记牌协议](../reports/report312_PUBLIC_LAND_MEMORY_DESIGN.md)只作设计。[执行交接](../docs/public-land-memory-astra-light.md)由用户后续派遣。
