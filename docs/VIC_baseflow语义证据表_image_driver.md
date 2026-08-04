# VIC baseflow 语义证据表（image driver，当前源码为准）

> 说明
>
> 1. 本表只以当前实际使用的 VIC image driver 源码为准，不把已弃用的 classic 文档当作当前语义权威。
> 2. 当前权威源码树：
>    `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
> 3. 版本信息：
>    - repository: `/lustre/nobackup/WUR/ESG/liu297/vic_coupled/VIC`
>    - branch: `modflow_coupled`
>    - commit: `c0350feb08831cc68c0a4c3a38ae806ebd95f4bf`
> 4. 这里的“证据”分两类：
>    - `源码证实`：已经在当前源码里直接看到。
>    - `待补证`：当前树中尚未找到对应读入/映射代码，不能假定。

## 1. 结论先行

- 当前 VIC image driver 的 baseflow 选项在源码中明确只有两类：
  - `ARNO`
  - `NIJSSEN2001`
- `ARNO` 的运行时公式在 `vic/vic_run/src/runoff.c` 和 `vic/vic_run/src/lakes.eb.c` 中都可以直接看到。
- 运行时公式明确使用四个参数：
  - `Ds`
  - `Dsmax`
  - `Ws`
  - `c`
- 当前 image driver 的 soil 参数读入代码已确认直接读取：
  - `Ds`
  - `Dsmax`
  - `Ws`
  - `c`
- 对 `BASEFLOW = NIJSSEN2001`，当前树不是去读 `d1..d4` 作为 NetCDF 文件变量名，而是把同一组文件变量在初始化阶段内部换算成 ARNO 语义。
- 因此，`NIJSSEN2001` 的“语义重载”风险是实在存在的，不能只看变量名是否存在。

## 2. 语义证据表

| 配置/变量 | 当前源码证据 | 内部字段/行为 | 语义结论 | 风险 |
|---|---|---|---|---|
| `BASEFLOW` | `vic/drivers/image/src/get_global_param.c:402-411`，`vic/drivers/image/src/display_current_settings.c:272-277` | 输入选项控制 baseflow 分支，并在日志中打印 | 只有两类：`ARNO` / `NIJSSEN2001` | 若上游 NetCDF/参数文件与选项不一致，可能静默运行 |
| `ARNO` | `vic/vic_run/include/vic_def.h:112-115` | baseflow 参数化枚举值之一 | 作为当前源码支持的 baseflow 算法 A | 无 |
| `NIJSSEN2001` | `vic/vic_run/include/vic_def.h:112-115` | baseflow 参数化枚举值之一 | 作为当前源码支持的 baseflow 算法 B | 无 |
| `Ds` | `vic/vic_run/include/vic_def.h:556`，`vic/vic_run/src/runoff.c:301-319`，`vic/drivers/shared_image/src/vic_init.c:457-462`，`vic/drivers/shared_image/src/vic_init.c:846-860` | 读入为 soil 文件变量 `Ds`，在 `NIJSSEN2001` 分支下参与内部换算后仍进入 ARNO 公式 | 当前文件变量名不变；`NIJSSEN2001` 模式下语义被内部重解释 | 若误填算法 B 数值，会把语义写错但未必报错 |
| `Dsmax` | `vic/vic_run/include/vic_def.h:558`，`vic/vic_run/src/runoff.c:301-319`，`vic/drivers/shared_image/src/vic_init.c:464-469`，`vic/drivers/shared_image/src/vic_init.c:846-860` | 读入为 soil 文件变量 `Dsmax`，在 `NIJSSEN2001` 分支下被重新解释 | 作为 baseflow 速率尺度进入公式 | 单位和时步换算必须一致 |
| `Ws` | `vic/vic_run/include/vic_def.h:570`，`vic/vic_run/src/runoff.c:301-319`，`vic/drivers/shared_image/src/vic_init.c:471-475`，`vic/drivers/shared_image/src/vic_init.c:846-860` | 读入为 soil 文件变量 `Ws`，在 `NIJSSEN2001` 分支下被归一化为相对含水量阈值 | 控制线性段与非线性段的分界 | 若用错算法语义，阈值意义会偏移 |
| `c` | `vic/vic_run/include/vic_def.h:583`，`vic/vic_run/src/runoff.c:315-318`，`vic/drivers/shared_image/src/vic_init.c:478-482`，`vic/drivers/shared_image/src/vic_init.c:846-860` | 读入为 soil 文件变量 `c`，在 `NIJSSEN2001` 分支下参与指数换算 | ARNO baseflow 指数；在 `NIJSSEN2001` 模式下仍保留为内部转换所需量 | 若文件写成 Nijssen 语义而数值仍按 ARNO 解释，会产生系统性偏差 |
| `d1` | `vic/drivers/shared_image/src/vic_init.c:846-860`（注释仅作为 Nijssen 语义） | 当前树中不直接读取 `d1..d4` 作为文件变量名 | `NIJSSEN2001` 的逻辑输入之一，最终映射进 `Ds/Dsmax/Ws/c` | 必须在 NetCDF 元数据中显式标注，防止语义重载 |
| `d2` | 同上 | 同上 | 同上 | 同上 |
| `d3` | 同上 | 同上 | 同上 | 同上 |
| `d4` | 同上 | 同上 | 同上 | 同上 |
| `soil_con->max_moist` | `vic/vic_run/src/runoff.c:307-310` | 用于相对湿度归一化 | 底层土层最大含水量参与 baseflow 归一化 | 依赖 soil layer 深度和孔隙度 |
| `resid_moist` | `vic/vic_run/src/runoff.c:307-310` | 最小含水量基准 | 用于计算相对湿度 | 若残余含水量异常，会影响 baseflow |

## 3. 当前可直接引用的公式证据

### 3.1 runoff 里的 ARNO baseflow

源码位置：`vic/vic_run/src/runoff.c:301-318`

公式链条是：

1. 相对含水量
   $$
   rel\_moist = \frac{liq - resid\_moist}{max\_moist - resid\_moist}
   $$
2. 线性项
   $$
   frac = \frac{Dsmax \cdot Ds}{Ws}
   $$
   $$
   dt\_baseflow = frac \cdot rel\_moist
   $$
3. 高湿段非线性项
   $$
   if\ rel\_moist > Ws:\quad
   dt\_baseflow += Dsmax\left(1 - \frac{Ds}{Ws}\right)\left(\frac{rel\_moist - Ws}{1 - Ws}\right)^c
   $$
4. 若结果为负，强制截断为 0

### 3.2 lake soil baseflow 也复用同一 ARNO 语义

源码位置：`vic/vic_run/src/lakes.eb.c:2012-2037`

这段代码明确写了：

- `is the ARNO formulation`
- 同样按 `Ds`, `Dsmax`, `Ws`, `c` 计算 `baseflow_out_mm`

这说明当前运行时的 soil baseflow 语义不是“classic 文档说什么就是什么”，而是源码中的 ARNO 分段公式。

## 4. 已确认与未确认的语义链

### 已确认

- `BASEFLOW` 枚举存在于当前源码。
- 当前源码确实支持 `ARNO` 和 `NIJSSEN2001` 两种 baseflow 选项。
- `ARNO` 的运行时公式和参数名是明确的。
- `c` 在当前源码中就是 ARNO baseflow 指数。
- image driver 的 global parameter 解析位置已经确认。
- image driver 的 soil NetCDF 读取位置已经确认。
- `BASEFLOW = NIJSSEN2001` 时会发生内部换算。

### 需要继续补证

- `NIJSSEN2001` 内部换算公式逐项的科学含义是否与历史文档完全一致。
- 当前树是否还有其他路径会写入或覆盖这些 baseflow 参数。
- 对误填算法 A/B 数值的数值级后果，需要用 smoke test 证实。

## 5. 对当前工程的直接含义

- 只要参数文件里四个 baseflow 字段名与当前选项不一致，就有语义重载风险。
- 对后续 soil 产品，必须把 baseflow 选项写入：
  - NetCDF 全局属性
  - 文件名
  - QA 报告
  - smoke test

  这样才能防止算法 A/B 的参数混用。
- 对 `NIJSSEN2001` 路线，不能只在报告里写“支持”，必须把“文件变量名仍是 `Ds/Dsmax/Ws/c`，但解释语义已被内部转换”写成硬性元数据。
