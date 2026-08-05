#!/usr/bin/env python3
"""Build the detailed Chinese-first, self-contained final routing report."""

from __future__ import annotations

import argparse
import base64
from html import escape
import json
from pathlib import Path


def uri(path: Path) -> str:
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def step(number: int, title: str, why: str, inputs: str, method: str,
         outputs: str, qa: str, tool: str) -> str:
    return f"""<article class="step"><div class="num">{number:02d}</div><div>
    <h3>{title}</h3><p><b>目的：</b>{why}</p>
    <dl><dt>输入</dt><dd>{inputs}</dd><dt>处理方法</dt><dd>{method}</dd>
    <dt>中间结果</dt><dd>{outputs}</dd><dt>通过条件</dt><dd>{qa}</dd>
    <dt>复现入口</dt><dd><code>{tool}</code></dd></dl></div></article>"""


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--manifest", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--image", action="append", default=[], help="中文说明=PATH")
    a = p.parse_args()
    if a.output.exists():
        raise FileExistsError(f"拒绝覆盖已有文件：{a.output}")
    m = json.loads(a.manifest.read_text(encoding="utf-8"))
    g, s = m["production_gates"], m["summary"]
    figs = []
    for spec in a.image:
        caption, sep, raw = spec.partition("=")
        if not sep or not Path(raw).is_file():
            raise ValueError(f"无效图片参数：{spec}")
        figs.append(f"<figure><img loading='lazy' src='{uri(Path(raw))}' alt='{escape(caption)}'>"
                    f"<figcaption>{escape(caption)}</figcaption></figure>")

    steps = "".join([
        step(1, "建立不可变工作边界", "保证审计不会改变旧的正式参数和候选产品。",
             "既有 strict_generation、outputs/routing、work/routing 及旧 Slurm 结果。",
             "所有旧文件只读；新候选写入带日期和方法名的 work 子目录，新证据写入 diagnostics/figures。",
             "独立候选、机器可读报告和日志；不对旧产品执行原位更新。",
             "目标文件若已存在则程序立即退出；发布程序采用临时文件加原子改名。", "所有 routing 工具的 FileExistsError 门禁"),
        step(2, "追溯旧流程及变量定义", "先明确旧产品究竟做了什么，不能把“曾经使用”当成科学正确。",
             "03Routing/strict_generation、旧 NetCDF、VIC routing 插件源码、配置和日志。",
             "逐项追踪 DEM 聚合、填洼、D8 编码、坡度、河长、Kirpich 传播时间、单位线和终点处理。发现旧路线实际是 30″ DEM 平均到5′后再生成D8，而不是保持30″原生河网。",
             "严格路线的算法说明、变量单位表和风险清单。",
             "方向编码合法；inactive/fill 一致；能解释 VIC 如何识别 self-link outlet。", "docs/河道路由参数严格审计.md"),
        step(3, "固定公平比较的网格契约", "排除由 mask、经纬度方向或海岸定义不同造成的虚假优劣。",
             "VIC 5′ domain、active mask、经纬度坐标和 cell ID。",
             "两条路线统一使用排除 Greenland 的 2,188,551 个 active cells；纬度在文件中按同一方向保存；经度覆盖全球并按周期边界解释；cell ID 使用同一 row-major 规则。",
             "所有候选可逐格对齐的 1680×4320 拓扑。",
             "active mask 完全相同；坐标唯一且等间距；inactive cell 不参与图搜索。", "tools/audit_routing_candidates.py"),
        step(4, "核验 HydroSHEDS 原生栅格", "确认30″流向和汇流量能够作为上尺度依据。",
             "HydroSHEDS v1.1 的30″ DEM、DIR、ACC 全球分区栅格。",
             "检查 CRS、仿射变换、nodata、分区拼接、D8编码和每条原生边的 ACC 下游单调性；同时识别产品在日期线处非周期这一事实。",
             "对齐后的原生水文栅格及一致性审计。",
             "DIR只含允许编码；下游索引不越界；异常单调边有计数和位置，不能静默忽略。", "tools/audit_hydrosheds_acc_dir_consistency.py"),
        step(5, "准备流域和湖泊约束", "用独立的流域、海岸与内流属性区分真实终点和算法伪终点。",
             "HydroBASINS standard v1c level-12 九区；HydroLAKES v1.0。",
             "下载清单记录 URL、字节数和校验；选择性解压；核验 1,034,083 个 basin ID 与 1,427,688 个 lake ID 的唯一性和属性。",
             "固定版本的矢量约束和下载/解压 manifest。",
             "九区齐全、ID唯一、文件 checksum 可复核。", "tools/prepare_routing_constraint_data.py"),
        step(6, "把约束投影到30″格网", "让候选出口选择在原生D8像元尺度上读取 basin/lake 身份。",
             "level-12 polygon、HydroLAKES polygon、30″ DIR grid。",
             "HydroBASINS 使用消歧规则；HydroLAKES 同时生成 center 和 all_touched 两套敏感性栅格；日期线边界单独统计。",
             "30″ basin ID、lake ID、ENDO、COAST、NEXT_DOWN 栅格及 manifest。",
             "栅格形状、transform、CRS与DIR逐像元一致；重叠对象有显式报告。", "tools/rasterize_routing_constraints_30s.py"),
        step(7, "生成路线A：直接5′ DEM-D8", "建立一个可运行且算法清楚的低分辨率基线。",
             "30″ DEM、统一5′ active mask。",
             "先把DEM聚合到5′，再进行 breach/fill，最后在5′格网上计算D8。104个单因子、48个组合及全球候选用于评估 depression 参数。",
             "strict 5′ topology、breached DEM、参数敏感性表和区域地图。",
             "无非法D8、越界连接或非self环；VIC可初始化；参数变化不能制造大量海岸出口迁移。", "slurm/routing_breach_sensitivity_*.slurm"),
        step(8, "锁定路线A的地形修正参数", "保留合理基线，但不因调参把它误当最终答案。",
             "各 breach 组合的地形改变量、D8变化、出口变化和八个重点流域地图。",
             "比较 dist、max_cost、flat_increment、fill、min_dist；综合局部切割深度和海岸出口稳定性。",
             "基线锁定为 dist=100、max_cost=100、flat_increment=0.001、fill=true、min_dist=false。",
             "其他组合未显示足以抵消额外切割和出口漂移的拓扑收益。", "tools/summarize_breach_sensitivity_pilot.py"),
        step(9, "生成路线B：保持30″主河道", "避免DEM平均把狭窄河谷、汇流点和主干位置移动到相邻5′格。",
             "30″ DIR/ACC 与统一5′网格。",
             "每个 active 5′ cell 选本格最大ACC的30″锚点；从锚点沿原生D8逐步追踪，第一次进入另一个active 5′ cell时把它设为下游。没有进入新格则标记为原生 sink。",
             "仅含 topology 的 mainstem30s 候选和锚点诊断。",
             "每格最多一个下游；所有ID在active set内或为self；无多格环；主干ACC总体沿下游增加。", "tools/build_routing_mainstem_30s.py"),
        step(10, "试验完整 basin-constrained 路线", "检验流域约束是否应该替换所有主干边，而不是只修问题格。",
             "30″主干锚点、basin/lake栅格和每格合法候选。",
             "center 与 all_touched 分别重选下游，并进行环检测和终点统计。",
             "两套完整流域约束候选。",
             "结果必须维持大流域连通和GRDC面积。实际最大连通面积从5.914降至2.167百万km²，故否决全格重选。", "tools/build_basin_constrained_topology_30s.py"),
        step(11, "只修复原生 sink", "保留路线B已经可靠的主干边，仅处理确实没有下游的格。",
             "mainstem30s topology 与 center-semantics 合法备选。",
             "非sink边逐值保持；sink才尝试同 basin/lake 语义的候选；若候选引入环则撤销并保留显式终点。",
             "mainstem30s + center sink-only fallback 混合候选。",
             "主干最大连通面积仍为5.914百万km²；无新环；unresolved 保留原因字段而非强行接通。", "tools/build_routing_sink_fallback_hybrid.py"),
        step(12, "修复日期线周期连接", "全球经度在物理上连续，但HydroSHEDS文件左右边界本身不周期。",
             "日期线候选表、breached 5′ DEM、混合拓扑。",
             "把经度视为周期邻域，检查11个边缘候选；只有同时满足最陡下降证据和人工核验的6条边被替换。",
             "带6条 periodic links 的拓扑。",
             "恰好修改6条；跨界距离取短弧；修改后无环、无越界；不能声称这些边来自原生HydroSHEDS。", "tools/apply_verified_routing_dateline_links.py"),
        step(13, "区分海岸、内流、湖泊和伪终点", "终点数量少并不自动代表更科学，真实内流区不能被强行接海。",
             "混合拓扑、HydroBASINS ENDO/COAST/NEXT_DOWN、HydroLAKES、原生海岸nodata距离和ACC。",
             "分类优先顺序为 ENDO、海岸属性、湖泊关系、算法原因；按ACC从高到低制作局部拓扑图。粗5′八邻域海岸标签会误分约29,057个近岸sink，因此不单独使用。",
             "79,461个最终self outlets的分类表；ACC≥10,000终点证据完备。",
             "高影响终点必须有海岸、内流或局部拓扑解释；低ACC不确定终点保留为已知限制。", "tools/diagnose_routing_hybrid_terminals.py"),
        step(14, "连接 Lake Alexandrina 与 Murray mouth", "把外流湖保留为普通routing cells，同时避免湖内产生多个无物理意义的出口。",
             "16个相连的5′湖格、原始主干敏感性路径、海岸目标格。",
             "湖内构建8邻域D8树，全部汇入 lake outlet ID 1066548，再连接唯一海岸终点 ID 1062228。",
             "唯一出口的 Alexandrina/Murray 拓扑候选。",
             "湖内self terminals由15降为0；只有1条external lake edge；无环；全部2,361个GRDC匹配逐值不变。", "tools/consolidate_routing_lake_outlet.py"),
        step(15, "计算距离、坡度和传播时间", "把审核通过的topology转成VIC实际读取的传播参数。",
             "最终downstream、conditioned elevation、cell coordinates和cell area。",
             "普通边用源格和目标格中心的 great-circle 距离，日期线取周期短弧；坡度为高程降差/距离并施加1e-5 m/m下限；Kirpich公式 tp=0.01947 L^0.77 S^-0.385。",
             "cell_dist、cell_area、tp；最大tp为96,990.3秒。",
             "距离和面积为正；tp有限；没有tp超过48小时；坡度下限只影响约0.47%的active cells。", "tools/build_routing_propagation_parameters.py"),
        step(16, "生成49步单位线", "把每格runoff按传播时间分配给VIC routing时间轴。",
             "tp、49个时间步和strict-compatible单位线定义。",
             "生成 uh_runoff 和 uh_inflow；每条单位线按时间归一化；inactive位置写fill value。",
             "具有完整11个变量的routing NetCDF候选。",
             "每个active cell的UH有限、非负且和为1；时间维为49；mask/fill逐项一致。", "tools/build_routing_propagation_parameters.py"),
        step(17, "用GRDC做结构验证", "用观测流域面积和站点位置验证河网，不把尚未可靠的流量拟合冒充拓扑证据。",
             "2,361个GRDC站点坐标、官方上游面积；固定100/500/1000 km²河流阈值。",
             "先测最近合格河格；再在25 km范围内以位置距离和面积误差辅助匹配；所有路线使用相同站点和mask。",
             "逐站CSV、尺度分组统计、异常站点表和全球地图。",
             "最终路线25 km匹配面积误差中位数1.51%、p90为7.52%、距离中位数8.13 km；显著优于strict的9.20%、68.60%、17.17 km。", "tools/validate_routing_grdc.py"),
        step(18, "通过VIC门禁并原子发布", "确认参数不仅拓扑合理，而且能被当前VIC二进制初始化并保持可接受水量闭合。",
             "最终候选、固定forcing和VIC配置。",
             "先运行3日初始化/smoke，再关闭外部routing forcing运行2010年1月31日；检查routing error、land water error、负流量比例和所有active值。门禁通过后复制到新版本临时目录，计算SHA256再原子发布。",
             f"{escape(m['product_file'])}、manifest、checksums和本报告。",
             f"3日作业41827745通过；31日作业41827875及QA 41827877通过；routing error最大绝对值{g['routing_error_max_abs_mm']:.3e} mm；绝对land water error/runoff={g['absolute_land_water_error_to_runoff_fraction']:.3e}。", "tools/publish_final_routing_product.py"),
    ])

    html = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>全球5′ VIC河道路由参数：完整生产过程</title>
<style>
:root{{--ink:#17211b;--paper:#f4f0e5;--card:#fffdf8;--river:#075d72;--forest:#214b38;--sand:#b87826;--line:#d7cfbd;--red:#9d392d}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;background:linear-gradient(90deg,#075d7208 1px,transparent 1px),linear-gradient(#075d7208 1px,transparent 1px),var(--paper);background-size:28px 28px;color:var(--ink);font:16px/1.8 "Noto Sans CJK SC","Microsoft YaHei","PingFang SC",sans-serif}}
header{{min-height:68vh;padding:8vw max(5vw,calc((100vw - 1240px)/2));display:flex;align-items:end;color:#fff;background:linear-gradient(120deg,#123d31ed,#075d72e8),repeating-linear-gradient(25deg,#fff0 0 22px,#fff1 23px 24px)}}
h1{{font:800 clamp(2.8rem,7vw,6.6rem)/1.02 "Noto Serif CJK SC","Songti SC",serif;margin:.2em 0;max-width:1100px}}h2{{font:800 clamp(2rem,4vw,3.5rem)/1.15 "Noto Serif CJK SC","Songti SC",serif;color:var(--forest)}}h3{{font-size:1.35rem;margin:.15rem 0 .65rem;color:var(--river)}}
header p{{font-size:1.25rem;max-width:68rem}}nav{{position:sticky;top:0;z-index:9;display:flex;gap:1.3rem;overflow:auto;padding:.7rem 5vw;background:#fffdf8f2;border-bottom:1px solid var(--line)}}nav a{{white-space:nowrap;color:var(--forest);font-weight:700;text-decoration:none}}main{{width:min(1240px,92vw);margin:auto}}section{{padding:4.5rem 0;border-bottom:1px solid var(--line)}}
.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:1rem}}.metric,.panel{{background:var(--card);border:1px solid var(--line);padding:1.25rem;box-shadow:0 12px 35px #173c2c0a}}.metric b{{display:block;font:800 1.7rem Georgia;color:var(--river)}}
.route{{display:grid;grid-template-columns:1fr 1fr;gap:1rem}}.route .chosen{{border-top:7px solid var(--forest)}}.route .base{{border-top:7px solid var(--sand)}}.callout{{padding:1.2rem 1.5rem;border-left:6px solid var(--sand);background:#fff4d9;margin:1.5rem 0}}.warning{{border-left-color:var(--red);background:#fff0eb}}
.step{{display:grid;grid-template-columns:64px 1fr;gap:1rem;background:var(--card);border:1px solid var(--line);margin:1rem 0;padding:1.25rem}}.num{{font:800 2rem Georgia;color:var(--sand)}}dl{{display:grid;grid-template-columns:7rem 1fr;margin:0}}dt{{font-weight:800;color:var(--forest);padding:.35rem 0}}dd{{margin:0;padding:.35rem 0;border-bottom:1px dotted var(--line)}}
table{{width:100%;border-collapse:collapse;background:var(--card);font-size:.94rem}}th,td{{padding:.75rem;border:1px solid var(--line);vertical-align:top}}th{{background:#dfe9e2;text-align:left}}.yes{{color:#08743c;font-weight:800}}.no{{color:var(--red);font-weight:800}}code{{font-family:Consolas,monospace;background:#e9e2d4;padding:.1em .3em;overflow-wrap:anywhere}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#14251d;color:#e7f1e9;padding:1.2rem;border-left:5px solid var(--sand)}}
.gallery{{display:grid;grid-template-columns:1fr 1fr;gap:1.2rem}}figure{{margin:0;background:var(--card);border:1px solid var(--line);padding:.55rem}}img{{display:block;width:100%;height:auto}}figcaption{{padding:.75rem;color:#526158}}footer{{padding:4rem max(5vw,calc((100vw - 1240px)/2));background:#15271f;color:#e5eee7}}@media(max-width:780px){{.route,.gallery{{grid-template-columns:1fr}}.step{{grid-template-columns:42px 1fr}}dl{{grid-template-columns:1fr}}dd{{margin-bottom:.4rem}}}}
</style></head><body><header><div><small>版本 {escape(m['product_version'])} · 单文件离线报告 · 修订版</small><h1>全球5′ VIC河道路由参数<br>从原始数据到最终产品</h1><p>这不是结果画廊，而是一份生产过程审计记录。正文以中文为主，仅保留数据集名、变量名、脚本名和无法避免的技术术语。</p></div></header>
<nav><a href="#read">阅读说明</a><a href="#decision">最终选择</a><a href="#steps">18步流程</a><a href="#comparison">路线比较</a><a href="#variables">变量形成</a><a href="#evidence">证据地图</a><a href="#limits">限制</a><a href="#reproduce">复现</a></nav><main>
<section id="read"><h2>如何阅读这份报告</h2><p>最终产品不是由一个脚本直接从DEM生成，而是经过候选构建、约束修复、观测验证和VIC运行门禁逐层筛选。下面每一步都说明输入、算法、中间产物、通过条件和复现入口。图中出现的旧路线和失败候选是决策证据，不是最终产品的一部分。</p><div class="metrics"><div class="metric"><span>统一active cells</span><b>{s['active_cells']:,}</b></div><div class="metric"><span>最终self outlets</span><b>{s['self_outlets']:,}</b></div><div class="metric"><span>GRDC站点</span><b>2,361</b></div><div class="metric"><span>25 km面积误差中位数</span><b>1.51%</b></div><div class="metric"><span>最大传播时间</span><b>96,990.3 s</b></div><div class="metric"><span>日期线修复</span><b>6条</b></div></div></section>
<section id="decision"><h2>最终选择及其边界</h2><div class="route"><div class="panel base"><h3>路线A：直接5′ DEM-D8</h3><p>30″ DEM先平均到5′，在粗网格上breach/fill，再计算D8。它结构稳定且可运行，因此保留为严格基线；但DEM平均会移动狭窄河谷和汇流位置，GRDC面积与大流域连通明显较差。</p></div><div class="panel chosen"><h3>路线B：30″原生主河道上尺度</h3><p>每个5′格选最大ACC锚点，并沿30″原生D8追踪到下一个5′格。最终只对原生sink应用center语义的流域/湖泊备选，再加入6条日期线连接和唯一Murray mouth。</p></div></div><div class="callout"><b>选择依据不是“30″更精细”。</b> 真正依据是：相同mask与阈值下，路线B同时改善主河道位置、GRDC上游面积、大流域连通和站点距离，并在湖泊、海岸、内流区和日期线修复后通过VIC门禁。</div></section>
<section id="steps"><h2>完整生产流程：18个可复现步骤</h2>{steps}</section>
<section id="comparison"><h2>候选路线的公平比较</h2><table><tr><th>候选</th><th>构建逻辑</th><th>25 km GRDC面积误差中位数</th><th>关键结果</th><th>处置</th></tr><tr><td>strict 5′ DEM-D8</td><td>平均DEM后在5′格网上breach/fill和D8</td><td>9.20%</td><td>可运行，但大流域面积和河道位置较差</td><td>保留为基线</td></tr><tr><td>30″ mainstem</td><td>最大ACC锚点沿原生D8追踪</td><td>1.51%</td><td>最大连通面积5.914百万km²</td><td>作为骨架</td></tr><tr><td>全格 basin-constrained</td><td>每个格都按流域约束重选</td><td>2.68%</td><td>最大连通面积碎裂至2.167百万km²</td><td class="no">否决</td></tr><tr><td>最终混合路线</td><td>主干不动，仅修sink，再处理日期线和Alexandrina</td><td>1.51%</td><td>保持主要流域并通过VIC门禁</td><td class="yes">采用</td></tr></table>
<h3>GRDC统一站点结果</h3><table><tr><th>指标</th><th>strict基线</th><th>最终路线</th></tr><tr><td>最近河格面积误差中位数</td><td>54.05%</td><td>4.76%</td></tr><tr><td>25 km辅助匹配面积误差中位数</td><td>9.20%</td><td>1.51%</td></tr><tr><td>25 km辅助匹配面积误差第90百分位</td><td>68.60%</td><td>7.52%</td></tr><tr><td>匹配距离中位数</td><td>17.17 km</td><td>8.13 km</td></tr></table></section>
<section id="variables"><h2>最终NetCDF中的变量怎样形成</h2><table><tr><th>变量</th><th>来源和计算</th><th>用途与检查</th></tr><tr><td><code>active_mask</code></td><td>直接继承统一VIC domain</td><td>限定参与routing的2,188,551格</td></tr><tr><td><code>downstream_id</code></td><td>30″主干追踪 + sink-only fallback + date-line6 + Murray mouth</td><td>每个active cell唯一整数下游；self-link表示出口</td></tr><tr><td><code>downstream</code></td><td>由source/target ID转为插件需要的索引关系</td><td>不得越界、不得指向inactive cell</td></tr><tr><td><code>cell_area</code></td><td>5′球面网格面积</td><td>m²；active位置为正</td></tr><tr><td><code>cell_dist</code></td><td>源格中心到目标格中心的great-circle距离</td><td>m；日期线使用周期短弧；不是30″曲折河长</td></tr><tr><td><code>tp</code></td><td><code>0.01947 L^0.77 S^-0.385</code>，坡度下限1e-5 m/m</td><td>s；最大96,990.3 s；没有超过48小时</td></tr><tr><td><code>uh_runoff</code></td><td>根据tp生成49步归一化响应</td><td>把格内runoff分配到routing时间轴</td></tr><tr><td><code>uh_inflow</code></td><td>与当前VIC插件兼容的入流响应</td><td>active位置有限、非负、时间和为1</td></tr><tr><td><code>lat/lon/time</code></td><td>统一网格坐标和49步传播轴</td><td>确定空间和时间索引</td></tr></table></section>
<section id="evidence"><h2>诊断地图与定量证据</h2><p>每幅图都服务于一个具体判断：路线差异、站点面积误差、终点分类、重点流域或参数敏感性。颜色差异本身不构成结论，结论必须同时对应表格统计或机器报告。</p><div class="gallery">{''.join(figs)}</div></section>
<section id="limits"><h2>已知限制和没有被掩盖的问题</h2><div class="callout warning"><b>本版本适合全球VIC运行，不等于每条小河都已人工核定。</b></div><ul><li>ACC≥10,000的终点均已取得解释；剩余不确定项主要是低影响海岸或微小流域终点。</li><li><code>cell_dist</code>是5′格中心距离，不是沿30″河道累积的曲折长度；未来若研究洪峰时序，可单独比较原生路径长度。</li><li>HydroSHEDS在60°N以北的基础地形质量弱于SRTM覆盖区，高纬流域仍是资料源限制。</li><li>D8要求每格只有一个下游；delta可由不同格形成多个河口，但单格不能分叉。</li><li><code>lake=false</code>只关闭湖泊水量/能量过程。湖区仍按普通routing cells传水，真实内流湖可保留终点。</li><li>当前VIC源码的basin编号与<code>MISSING_USI=99999</code>存在冲突，因此显式要求outlet数小于100,000；这是软件兼容门禁，不是河网科学优化目标。</li><li>月门禁中有极少负discharge值，比例为{g['negative_discharge_fraction']:.3e}；其全球水量影响未触发门禁，但应在长期模拟QA中持续监测。</li></ul></section>
<section id="reproduce"><h2>复现顺序和最终发布物</h2><p>复现时应按18步顺序执行，并写入新的版本目录。不要覆盖strict、mainstem、敏感性候选或本版本。</p><pre>01 audit_hydrosheds_acc_dir_consistency.py
02 prepare_routing_constraint_data.py
03 rasterize_routing_constraints_30s.py
04 build_routing_mainstem_30s.py
05 build_basin_constrained_topology_30s.py
06 build_routing_sink_fallback_hybrid.py
07 apply_verified_routing_dateline_links.py
08 diagnose_routing_hybrid_terminals.py
09 consolidate_routing_lake_outlet.py
10 build_routing_propagation_parameters.py
11 validate_routing_grdc.py
12 prepare_vic_routing_smoke_config.py
13 qa_vic_routing_smoke.py
14 qa_vic_routing_month_gate.py
15 publish_final_routing_product.py</pre><table><tr><th>项目</th><th>值</th></tr><tr><td>产品文件</td><td><code>{escape(m['product_file'])}</code></td></tr><tr><td>产品版本</td><td><code>{escape(m['product_version'])}</code></td></tr><tr><td>NetCDF字节数</td><td>{m['bytes']:,}</td></tr><tr><td>NetCDF SHA256</td><td><code>{m['sha256']}</code></td></tr><tr><td>3日初始化作业</td><td>Slurm 41827745，通过</td></tr><tr><td>31日无外部routing forcing作业</td><td>Slurm 41827875；QA 41827877，通过</td></tr></table></section></main>
<footer><b>全球5′ VIC河道路由参数完整生产记录</b><br>全部样式和图片内嵌，不访问网络，不依赖Python或服务器目录。</footer></body></html>"""
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(html, encoding="utf-8")
    print(f"已生成 {a.output}，{a.output.stat().st_size:,} bytes，内嵌 {len(figs)} 幅图")


if __name__ == "__main__":
    main()
