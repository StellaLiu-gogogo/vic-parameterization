# Legacy global parameter maps (vic_global_5min_params_nogl.nc), 2026-06-22

> 日期：2026-06-22（图件生成）；2026-09-16 记录迁入本仓库
> 工具：`tools/plot_vic_parameter_maps.py`、`slurm/plot_vic_parameter_maps.slurm`
> 作业：Anunna `40655342`，11 min 45 s，80 GB
> 产物（未入 Git，仍在 Anunna 磁盘）：`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/Analysis/99_global_param/`
> - `figures/`：93 张 PNG（每个变量一张，多维变量按页分张）
> - `pdf/`：33 个多页 PDF（每个多维变量一个）
> - `tables/global_parameter_plot_index.csv`：变量名、维度、形状、单位、色标范围、输出文件
> - `logs/plot_global_params_40655342.{out,err}`

## 这是什么

对**旧的**（Dropper/Nijssen 一代）全球 5 分参数文件
`/lustre/nobackup/WUR/ESG/liu297/vic_coupled/Data/VIC/parameter/vic_global_5min_params_nogl.nc`
逐变量画的 Cartopy 地图，用于在 2026-06 开始重建参数前把每个字段看一遍。
它不是本仓库任何产品的验收图；本仓库产品的验收图各自在 `figures/` 与对应的验收文档里。

## 怎么重跑

```bash
sbatch slurm/plot_vic_parameter_maps.slurm \
  /lustre/nobackup/WUR/ESG/liu297/vic_coupled/Data/VIC/parameter/vic_global_5min_params_nogl.nc \
  figures/legacy_global_parameter_maps
```

`--only var1,var2` / `--skip ...` 可以只画部分变量；`--stride` 控制抽稀（默认 6，
即约 30 分辨率的预览图）；`--no-robust` 用全范围而非 2–98 百分位做色标。

## 来源

原位于 vic-coupled-workflow 仓库 `analysis/indus/99_global_param/`
（`README_global_parameter_plots.md`、`scripts/plot_global_params.py`、
`slurm_plot_global_params.sh`）。那个仓库现在只保留 Indus 的内容，全球参数相关
的工具归本仓库。脚本逻辑未改，只去掉了写死的 vic_coupled 路径。
