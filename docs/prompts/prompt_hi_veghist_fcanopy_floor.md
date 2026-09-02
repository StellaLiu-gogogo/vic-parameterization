# 任务：为 16-class monthly veghist 施加 fcanopy floor（1.001e-4）

> 提出方：natural/H 线运行验证侧（H0 preflight，2026-08-24）
> 结果依据：`vic_global/vic_parameter/docs/HumanImpact_H0_preflight结果_20260824.md` §C
> 优先级：**阻塞 H 线一切 FROM_VEGHIST 运行（H1 起就需要）**，请在 H1 排期前完成

## 问题

`outputs/human_impact/version_a/monthly_veghist/v1/HumanImpact_VersionA_16class_monthly_veghist_{2003..2022}.nc`
（20 个文件）的 `fcanopy` 未做下限处理，含大量 0 与 ≤1e-4 的值
（仅 2003 年即 7.7M+ 个 ≤1e-4）。

VIC 对分配瓦片的 fcanopy 检查是与 `MIN_FCANOPY = 1e-4`（double）的**严格大于**；
float32 的 1e-4 舍入后不满足严格大于。natural 线在 E5a 首跑因此产生
5,900 万条 WARN / 8.6 GB 日志（性能同时受 I/O 拖累）。

## 要求的修复（与 natural 线已验证方案完全一致）

对每个文件的 `fcanopy` 变量：

```python
data = np.where(np.isfinite(data), np.maximum(data, np.float32(1.001e-4)), data)
```

- 只动 `fcanopy`；`lai`/`albedo`/时轴/属性不变（NaN 保持 NaN）。
- floor 值必须是 **1.001e-4**（float32 的 1e-4 会因舍入不过 double 严格阈值，
  natural 线第一次用 1e-4 就翻车过，precedent：
  `vic_parameter/scripts/veghist_monthly/generate_monthly_veghist.py` 提交 7b3eaaa9）。
- 就地更新或出 v2 目录由你侧定；**更新对应清单（md5/SHA256）并在验收文档记录**。
- 完成后请更新 `HumanImpact_VersionA_Option1_最终验收报告_20260818.md` 或出补充说明。

## 验收标准

对 20 个文件全量扫描：`fcanopy` 有限值最小值 ≥ 1.001e-4，`n(≤1e-4) = 0`；
lai/albedo 与修复前逐比特一致；时轴不变。
