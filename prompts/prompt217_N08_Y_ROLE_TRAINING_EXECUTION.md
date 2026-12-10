# N08_Y 选角架构对照第二阶段执行

> 那就直接在这个窗口跑第二阶段吧，按原方案用同一批数据对照 MLP 和两层 Transformer，还是只改选角。

以 [Report287](../reports/report287_N08_Y_ROLE_TRANSFORMER_DESIGN.md) 的阶段二为执行规格，沿用 [第一阶段通过收据](../reports/report288_N08_Y_ROLE_OPPORTUNITY_SCREEN_RESULT.md)。在当前聊天生成 768 个独立训练局面的全合法角色配对标签，为 MLP 与两层 Transformer 冻结同一份训练数据。每臂三个复本，每复本 512 步。交付六个冷恢复终点、共享数据哈希和实耗预算。新模型路由限于焦点席选角。范围截止到阶段二交付，阶段三需另行授权。
