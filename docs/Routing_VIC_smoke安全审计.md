# Routing VIC smoke安全审计

状态：2026-07-30首轮三套模拟均成功，但月输出配置在3日smoke中不产生文件；
已改为每日输出并准备写入新的`2010_daily_*`隔离目录。

## 比较对象

三套配置只改变`ROUTING_PARAMETERS`和隔离的输出标签：

- baseline：原strict routing；
- dateline6：strict加6个已验证日期线连接；
- dateline6+slope：再增加`1e-5 m/m`最小坡度候选。

模拟时段统一为2010-01-01至2010-01-03。其余开关、domain、参数、初始状态、
气象forcing和routing discharge forcing均继承已有natural POC模板。

首轮作业`41791088`的三项均成功完成，但继承模板的`AGGFREQ NMONTHS 1`不会在
3日模拟内触发写出，因此依赖QA `41791089`因找不到NetCDF而失败。这不是VIC或
routing候选失败。重跑配置显式使用`AGGFREQ NDAYS 1`，旧运行目录保持不动。

## 读写审计

所有只读输入均已确认存在，包括92 GB初始化state、domain、parameter、七类
2010年气象forcing、2010年monthly discharge forcing和三套routing文件。

所有可能写入均限制在：

`vic_parameter/work/routing/smoke/`

分别包括每个候选自己的`results/`、`state/`和统一`logs/`。提交前审计器会
拒绝已存在的results/state目录、缺失输入、输出逃逸、非预期插件开关及forcing
数量异常，因此不会覆盖已有simulation。

## 插件决定及依据

保留`GWM=TRUE`与`ROUTING_FORCE=TRUE`，因为2010初始化state和原natural POC
模板是在该设置下生产，且对应monthly discharge forcing存在。为只比较routing，
继续保持模板中的`EFR/DAMS/WATERUSE/IRRIGATION=FALSE`。未凭推测关闭GWM，
避免改变state解释和地表—地下水水量过程。

执行文件使用现有natural工作流`config_module.py`的默认路径：

`00pre_analysis/downscaling5min/99VICWUR/vic/drivers/image/vic_image_5min.exe`

其SHA256为
`a722fa2300f35163507d3b267a331c3ca421f01f8e5718b14d97acf5e202ae4c`。

## 资源和提交

生产array为3个任务，每个8 MPI ranks、300 GB、4小时。资源沿用已有natural
POC的8 ranks/300 GB，并把20天walltime缩短为3日smoke的4小时。

准确提交链：

```bash
smoke_job=$(sbatch --parsable slurm/vic_routing_smoke.slurm)
sbatch --dependency=afterok:${smoke_job} slurm/qa_vic_routing_smoke.slurm
```

QA依赖三项array全部成功，检查每套结果唯一、`OUT_DISCHARGE`存在且全为有限值，
并写三套相对baseline的改变值数量、平均/最大绝对差和有符号总量差。
