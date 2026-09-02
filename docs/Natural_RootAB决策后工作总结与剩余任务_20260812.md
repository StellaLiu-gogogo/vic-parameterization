# Natural run：Root-A/Root-B 决策后工作总结与剩余任务

> 更新日期：2026-08-12  
> 范围：从决定同时保留 Root-A 和 Root-B 开始，至 1979 vegetation-history pilot 运行期间。  
> 状态语义：“已生成”不等于“已通过 VIC 物理 smoke”；本文分开记录。

> 2026-08-18 后记：本文主体是 2026-08-12 的阶段快照，文中“正在生产”的
> Root-B、vegetation component 和 v1 bundle 后来均已生成。最新状态以
> `Natural参数Bundle组装契约.md`、`Natural_RootA_RootB全球QA与主产品建议_20260813.md`
> 和 `Natural_E1能量闭合结果与冠层积雪残差.md` 为准。v1 bundle 的变量级
> release QA 因 inactive-cell `overstory` mask/fill 不一致而失败；E1 已完成，
> E2、Root-A/B 同 forcing 对照和 E3 仍未完成。

## 1. 根系参数：为什么保留两套

### Root-A：旧5′兼容基线

Root-A 精确复制用户旧5′参数文件中的 class-constant root 设置，用于区分
“新 pipeline/soil 导致的差异”与“换 root 方法导致的差异”。它不被冒充为
Dropper 最终 Vliet spatial-root 的完整复制。

已完成：

- 源头追踪和契约：`docs/Natural_root_RootA来源审计与实施契约.md`；
- YAML：`configs/root_vic14_legacy5min_v1.yaml`；
- 生成/验收代码和测试；
- 产品：`outputs/natural/root/root_vic14_legacy5min_v1.nc`；
- manifest：`manifests/verification/root/root_vic14_legacy5min_v1.json`；
- 3张全球图和5个重点区域图；
- job `42016092` COMPLETED，MaxRSS约7.2 GiB；
- active cells `2,188,551`，负值0，root fraction 归一化错误0。

已发现但尚未修改：Root-A 总深度超过旧 soil profile 的 active cells 有
`32,350` 个（`1.4781%`），主要在高纬、山地和薄土区。不应对中间产品静默
截断；必须用最终 soil 重新审计。

### Root-B：Zeng et al. (2001) 科学候选

Root-B 使用 Zeng 累积根分布：

`Y(d) = 1 - 0.5 * [exp(-a d) + exp(-b d)]`

已完成：

- VIC14/IGBP 系数映射与实施决策：`docs/Natural_root_RootB_Zeng2001实施决策.md`；
- YAML：`configs/root_zeng2001_igbp_v1.yaml`；
- 积分与 soil-layer fraction 代码：`src/vic_parameter/root_zeng.py`；
- unit tests 已通过。

源码审计发现：VIC 会把超出 soil column 的 root fraction 推入最深土层后再
归一化，可能在薄土区人工增强深层取水。因此 Root-B 锁定为：

1. 按最终 soil layer interfaces 积分；
2. 丢弃 soil profile 以下不可达的 root mass；
3. 对 profile 内可达部分归一化；
4. root-zone depth 按当地 soil layer thickness 编码，使 VIC 回得相同的分层比例。

Root-B 的全球 writer、Slurm 脚本和单元测试已补齐；2026-08-13 已提交
job `42036816`。产品除 `root_depth/root_fract` 外，还显式保存
`root_fraction_accessible_in_soil` 和 `root_fraction_below_soil`，用于审计薄土区
被截断的生态根分布。产品尚需等 job 完成后做全球数值与地图 QA。

已锁定 soil：

`candidates/soil/vic_soil_soilgrids2_cosby_residual_5m_image_driver_candidate_v10/vic_global_5min_soilgrids2_cosby_residual_image_driver_candidate_v10.nc`

验收文档：`docs/SoilGrids2_Cosby_residual_v10正式验收.md`；全球机器 QA：
`manifests/soil/soilgrids2_cosby_residual_image_driver_candidate_v10/global_qa_v2.json`。

## 2. 已完成的 VIC 严格能量平衡源码审计

文档：`docs/Natural_VIC严格能量平衡源码审计与smoke设计.md`。

已锁定第一版 standalone baseline：

- GWM/MODFLOW 关闭；
- routing external discharge forcing 关闭；
- dam/water-use/irrigation/EFR/WOFOST 关闭；
- 陆面 smoke 先 `ROUTING FALSE`，routing integration 后续单独开；
- `FULL_ENERGY TRUE`；
- `CLOSE_ENERGY TRUE` 启用地面/冠层闭合迭代；
- 严格候选 `QUICK_FLUX FALSE`；
- 首次 smoke `TFALLBACK FALSE`，不隐藏不收敛；
- 当前 forcing 是 daily WFDE5，不伪造3-hourly forcing；
- frozen-soil 与 energy closure 分开评估，旧文件 `fs_active=0`。

已设计 1979 年 smoke 与 1979–1983 循环2–3次的 spin-up gate，但尚未在目标
HPC 执行完整 VIC smoke。

## 3. 已完成的 static vegetation library

对旧5′参数文件已做全字段抽样审计，确认 overstory、rarc、rmin、RGL、
attenuation、trunk ratio 和 wind height 均是 class constant；roughness 与 displacement
虽有 month 维，12个月完全一致。

已完成：

- 审计文档：`docs/Natural_vegetation_library源码与旧5min参数审计.md`；
- 审计 job `42017119` COMPLETED；
- 候选产品：`outputs/natural/vegetation_library/vegetation_library_vic14_legacy5min_v1.nc`；
- QA job `42017191` COMPLETED，MaxRSS约5.39 GiB；
- finite failure 0，roughness/displacement 月间差异0；
- 5张全球验收图；
- class 11 empty 和 class 14 bare 明确规范为零 attenuation/trunk。

仍有科学保留：class 13 urban 目前保留旧流程的低矮 vegetation 参数，它是兼容
设置，不是显式 urban physics。

## 4. Cv、Nveg、open water 与动态植被接口

文档：`docs/Natural_dynamic_vegetation_Cv_Nveg与1979_2002回填契约.md`。

已确认：

- Cv 来自 MCD12Q1 `LC_Type2`，不是 LC_Type1；
- raw class 0 open water 排除；`Cv>0.001` 保留，其余归零，terrestrial Cv
  按格归一化；
- 水陆混合格中 Cv 表示陆地部分内部的组成，open-water area 不会成为
  vegetation tile；
- `Nveg` 是二维静态 allocation，dynamic Cv 运行必须按全时段 class union
  预分配 tile；
- LAI/fcanopy/albedo 由 image-driver `FROM_VEGHIST` 读取；NDVI 不进入
  VIC，只是 fcanopy 的上游观测；
- dynamic Cv 由 `LANDUSE_FORCE` plugin 读取，会迁移 water/snow/carbon/energy
  state，不是单纯替换面积权重。

因此自然实验已拆成：

- NAT-S：static Cv + static monthly climatology；
- NAT-P：static Cv + dynamic LAI/fcanopy/albedo；
- NAT-PCV：dynamic phenology + annual dynamic Cv。

第一套正式 baseline 优先 NAT-S，避免将 soil/root/energy 错误与 land-use state
transfer 错误混在一起。

### Open-water/domain 冲突的最终 baseline 决策

canonical domain 有 `2,188,551` 个 active cells。其中：

- 2003–2022 至少一年没有 terrestrial Cv：`14,934`；
- 20年始终没有 terrestrial Cv：`13,529`；
- 这 `13,529` 个格点在旧5′参数中全部被设为 dominant class 14 barren，
  Cv closure 为1；
- 其中 `13,517` 个旧 `Nveg=0`，说明旧流程几乎统一将这些冲突格
  当作 bare tile；
- always-missing 中 `4,357` 个位于 domain 一格边缘内，`4,549` 个是当前
  routing self-link；这两类显著但不能解释全部冲突格。

已锁定不修改 canonical active domain，对没有 terrestrial composition 的 active cell
使用显式 barren fallback：`Cv(class14)=1`、其他类0、`Nveg=0`、
`LAI=0`、`fcanopy=0`、`albedo=0.2`。该决策不把水体宣称为真实裸地，
而是为保持 domain/routing 不变的 VIC 可运行 baseline 编码。

static/dynamic annual Cv fallback 产品和 manifest 已完成。全部 active cell 均闭合为1；
static fallback cell 为 `14,506`。bundle-ready static vegetation component 已于
2026-08-13 提交 job `42036852`，它会将上述写值显式固化到新产品，
不修改已验收的 MODIS 源产品。

## 5. 1979–2022 vegetation-history 工作

已锁定 1979–2002 规则：每年重复 2003–2022 的12月 climatology，保留季节性，
不做线性趋势外推。2003–2022 则使用已验收的逐月 dynamic 产品。

源码进一步确认：image driver 要求植被 forcing timestep 与 daily snow timestep
相同，所以每年文件必须把月值在月内按日重复，不能只写12条。

已完成：

- `src/vic_parameter/veghist.py`；
- `tools/build_natural_veghist_year.py`；
- `slurm/build_natural_veghist_1979_2022.slurm`；
- leap year、时间索引与 backcast unit tests；
- root/vegetation/veghist 相关测试合计 `10 passed`。

1979--2022 共44个 daily vegetation-history 文件已全部生成，总计约
1.18 TiB。1979--2002 重复2003--2022同月 climatology，2003--2022 用逐月
dynamic 值在月内逐日重复；barren fallback 已直接写入。全局抽样 QA job
`42036600` 于2026-08-13正在运行，尚需以其最终 manifest 作为验收门禁。

## 6. 目前距离一套可运行 NAT-S 还差什么

### P0：直接阻塞组装与初始化的任务

1. **完成 Root-B 并重做 Root-A/B 与 soil v10 的深度 QA**  
   全球生产 job 已提交；下一门禁是 fraction closure、截断量、重点流域地图和 Root-A/B 差异。

3. **完成 NAT-S parameter bundle assembler**  
   将 final soil、snowband、routing-compatible domain、static Cv/Nveg、Root-A/Root-B、static
   LAI/fcanopy/albedo 和 vegetation library 合并，严格遵守
   `docs/Natural参数Bundle组装契约.md`。

4. **全字段 bundle QA**  
   dimension/order/fill/compression/domain closure、Cv/Nveg、root fraction、soil-depth、snowband、
   NaN/范围、跨文件坐标和 checksum。

5. **锁定 standalone global configuration**  
   必须把已审计的 energy options 实际写入可运行 config，并确保 no routing external
   discharge、no MODFLOW、no human plugins。

6. **在另一 HPC 执行分级 smoke**  
   initialization → single cell → 小区域 → 1979 full year → 1979–1983 spin-up cycles。

### P1：NAT-S 运行后的科学比较

1. 用同一 soil/forcing/options 比较 Root-A 与 Root-B；
2. 比较 `QUICK_FLUX TRUE/FALSE`、energy closure 迭代、fallback 计数和收敛；
3. 检查 soil moisture spin-up 稳定性；
4. 再接入已验收 routing，做 discharge 整合 smoke；
5. 保留 Root-A 作兼容基线，根据水分/能量/流量证据决定 Root-B 是否成为
   科学默认。

### P2：动态植被版本

1. 验收1979 pilot：NetCDF可读、daily time/calendar、月内恒定、与 climatology 逐值
   一致、缺测、压缩率和估算全时段存储；
2. 根据 pilot 决定是否调整 chunk/compression，再生产1979–2022；
3. NAT-P strict-energy smoke；
4. 生成 annual Cv forcing 与 union-aware allocation；
5. NAT-PCV land-use water/snow/carbon/energy conservation 与 restart smoke。

## 7. 已有但不能被遗忘的其他 natural 组件

- routing final product 已存在，但第一次 land-surface smoke 不启用 routing；
- snowband product 已存在，最终 bundle 仍需做坐标、active mask、AreaFract 和空 band QA；
- decomposition 产品已存在，它是 MPI 运行布局，不是 land-surface physics；
- dynamic/static LAI、fcanopy、albedo 已验收；NDVI 不进入 VIC parameter/forcing；
- forcing inventory 和 1979–1983 的全年时间轴仍需在目标 HPC handoff 前生成机器
  manifest。

## 8. 最短完成路径

`soil v10 已锁定`
→ `active-water barren fallback 已锁定`
→ `Root-B 生产 + Root-A/B soil-depth QA（进行中）`
→ `NAT-S bundle 组装`
→ `bundle 机器 QA`
→ `strict-energy initialization/small-region smoke`
→ `1979 full-year`
→ `1979–1983 spin-up 2–3 cycles`
→ `正式1979年开始运行`。

1979 vegetation-history pilot 和 NAT-P/NAT-PCV 属于可并行的后续扩展，不应阻塞
第一套 NAT-S baseline；但 open-water/domain 冲突会直接阻塞三者的完整 Cv。
