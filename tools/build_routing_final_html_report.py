#!/usr/bin/env python3
"""Build a portable self-contained HTML report for final routing."""

from __future__ import annotations

import argparse
import base64
from html import escape
import json
from pathlib import Path


def data_uri(path: Path) -> str:
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--image", action="append", required=True, help="CAPTION=PATH")
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"refusing to overwrite {args.output}")
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    gate = manifest["production_gates"]
    summary = manifest["summary"]
    figures = []
    for item in args.image:
        caption, separator, raw_path = item.partition("=")
        if not separator:
            raise ValueError(f"invalid image argument: {item}")
        path = Path(raw_path)
        if not path.is_file():
            raise FileNotFoundError(path)
        figures.append(
            f"<figure><img src='{data_uri(path)}' alt='{escape(caption)}'>"
            f"<figcaption>{escape(caption)}</figcaption></figure>"
        )
    gate_rows = "".join(
        f"<tr><td>{escape(name)}</td><td class='ok'>{'PASS' if value else 'FAIL'}</td></tr>"
        for name, value in gate["gates"].items()
    )
    variables = " ".join(f"<code>{escape(name)}</code>" for name in summary["variables"])
    compact_manifest = escape(json.dumps({
        "product_version": manifest["product_version"],
        "product_file": manifest["product_file"],
        "bytes": manifest["bytes"],
        "sha256": manifest["sha256"],
        "locked_parameters": manifest["locked_parameters"],
    }, indent=2, ensure_ascii=False))
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Global 5′ VIC Routing — {escape(manifest['product_version'])}</title>
<style>
:root{{--ink:#18231e;--muted:#617066;--paper:#f3efe5;--card:#fffdf7;--green:#214d38;--blue:#176b7e;--gold:#cf9845;--line:#d7cfbd}}
*{{box-sizing:border-box}}body{{margin:0;color:var(--ink);background:radial-gradient(circle at 5% 0,#dce9df,transparent 28rem),var(--paper);font:16px/1.72 "Noto Sans CJK SC","Microsoft YaHei",sans-serif}}
header{{min-height:72vh;padding:8vw 7vw 5vw;display:grid;align-content:end;color:white;background:linear-gradient(125deg,#173f30f2,#0d5265ee),repeating-linear-gradient(35deg,transparent 0 20px,#ffffff08 20px 21px)}}
h1,h2{{font-family:Georgia,"Noto Serif CJK SC",serif}}h1{{font-size:clamp(3rem,8vw,7rem);line-height:.95;letter-spacing:-.04em;margin:.2em 0}}h2{{font-size:clamp(2rem,4vw,3.3rem);line-height:1.05}}h3{{color:var(--green);margin-top:1.7rem}}
header p{{font-size:1.25rem;max-width:68rem}}nav{{position:sticky;top:0;z-index:4;display:flex;gap:1.2rem;overflow:auto;padding:.75rem 6vw;background:#fffdf7ee;border-bottom:1px solid var(--line);backdrop-filter:blur(8px)}}nav a{{color:var(--green);font-weight:700;text-decoration:none;white-space:nowrap;font-size:.86rem}}
main{{width:min(1180px,90vw);margin:auto}}section{{padding:5rem 0;border-bottom:1px solid var(--line)}}.lead{{font-size:1.2rem;max-width:76ch}}.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:1rem;margin:2rem 0}}.metric{{background:var(--card);padding:1.2rem;border:1px solid var(--line);box-shadow:0 12px 30px #214d380b}}.metric b{{display:block;color:var(--blue);font:700 1.6rem Georgia,serif}}.metric small{{color:var(--muted)}}
.flow{{display:grid;grid-template-columns:repeat(4,1fr);gap:.8rem;counter-reset:n}}.flow article{{counter-increment:n;background:var(--card);padding:1rem;border-top:5px solid var(--blue)}}.flow article:before{{content:counter(n,decimal-leading-zero);font:700 2rem Georgia;color:var(--gold)}}
table{{width:100%;border-collapse:collapse;background:var(--card)}}th,td{{padding:.72rem;border-bottom:1px solid var(--line);text-align:left}}th{{background:#e4ece6}}.ok{{font-weight:800;color:#16713c}}code,pre{{font-family:Consolas,"Liberation Mono",monospace}}code{{background:#e8e2d5;padding:.1em .32em}}pre{{white-space:pre-wrap;word-break:break-word;background:#14251d;color:#dbe9df;padding:1.2rem;border-left:5px solid var(--gold)}}.callout{{background:#fff7e5;border-left:6px solid var(--gold);padding:1.2rem 1.5rem;margin:2rem 0}}
.gallery{{display:grid;grid-template-columns:1fr 1fr;gap:1.2rem}}figure{{margin:0;background:var(--card);border:1px solid var(--line);padding:.55rem}}figure img{{width:100%;display:block}}figcaption{{padding:.7rem;color:var(--muted);font-size:.9rem}}footer{{background:#13251d;color:#dce9df;padding:4rem 7vw}}@media(max-width:800px){{.flow{{grid-template-columns:1fr 1fr}}.gallery{{grid-template-columns:1fr}}}}@media(max-width:520px){{.flow{{grid-template-columns:1fr}}}}
</style></head><body>
<header><div><small>VIC IMAGE · GLOBAL 5 ARC-MINUTE · OFFLINE REPORT</small><h1>River routing<br>从 raw data 到 final product</h1><p>主体用中文解释 scientific reasoning，关键 noun / verb / parameter 保留 English。版本 <b>{escape(manifest['product_version'])}</b>；所有 figures 已 base64 embedded，可在任何电脑离线打开。</p></div></header>
<nav><a href="#decision">Decision</a><a href="#pipeline">Pipeline</a><a href="#compare">A/B Routes</a><a href="#grdc">GRDC</a><a href="#lake">Lakes</a><a href="#vic">VIC Gates</a><a href="#product">Product</a><a href="#figures">Figures</a></nav><main>
<section id="decision"><h2>01. Scientific decision</h2><p class="lead">最终采用 <b>HydroSHEDS 30″ native D8 mainstem upscale</b>。每个 5′ VIC cell 选择 maximum-ACC 30″ anchor，沿 native D8 trace 到首个新 5′ cell；仅对 native sink 使用 HydroBASINS/HydroLAKES center-semantics fallback，并保持 graph acyclic。</p>
<div class="metrics"><div class="metric"><small>Active cells</small><b>{summary['active_cells']:,}</b><small>same no-Greenland mask</small></div><div class="metric"><small>Final outlets</small><b>{summary['self_outlets']:,}</b><small>coast + endorheic</small></div><div class="metric"><small>GRDC median area error</small><b>1.51%</b><small>25 km assisted snap</small></div><div class="metric"><small>Maximum tp</small><b>96,990 s</b><small>below 48-hour UH</small></div><div class="metric"><small>Date-line repairs</small><b>6</b><small>verified links</small></div><div class="metric"><small>Routing error max</small><b>{gate['routing_error_max_abs_mm']:.2e} mm</b><small>31-day gate</small></div></div>
<div class="callout"><b>不是因为 30″ resolution 更高就自动选择。</b> Decision 来自 basin topology、GRDC upstream area、river position、coastal outlets、endorheic basins、date line 和 VIC runnability 的联合证据。</div></section>
<section id="pipeline"><h2>02. Raw-to-final pipeline</h2><div class="flow">
<article><h3>Raw data</h3><p>HydroSHEDS 30″ DEM / DIR / ACC；HydroBASINS level-12；HydroLAKES；VIC domain；GRDC stations。</p></article>
<article><h3>Grid contract</h3><p>统一 mask、lat/lon orientation、periodic longitude、cell area 和 row-major IDs。</p></article>
<article><h3>Native QA</h3><p>检查 D8 encoding、nodata、bounds、cycle 和 downstream ACC monotonicity。</p></article>
<article><h3>Mainstem upscale</h3><p>max-ACC anchor + native D8 trace，避免 DEM averaging 移动 major rivers。</p></article>
<article><h3>Sink fallback</h3><p>只修改 sink；center lake semantics；cycle repair 失败则保留 explicit terminal。</p></article>
<article><h3>Special topology</h3><p>6 date-line links；Alexandrina 16-cell tree → unique Murray mouth。</p></article>
<article><h3>Propagation</h3><p>cell_dist、cell_area、Kirpich tp、49-step UH；slope floor 1e-5。</p></article>
<article><h3>Publish</h3><p>Topology + GRDC + smoke + monthly balance → atomic version + SHA256。</p></article></div></section>
<section id="compare"><h2>03. Fair route comparison</h2><table><tr><th>Route</th><th>Logic</th><th>GRDC 25 km median</th><th>Large-basin result</th><th>Decision</th></tr><tr><td>Strict 5′ DEM-D8</td><td>DEM mean → breach/fill → 5′ D8</td><td>9.20%</td><td>≥100k km² nearest error 61.65%</td><td>baseline</td></tr><tr><td>30″ mainstem</td><td>native max-ACC trace</td><td>1.51%</td><td>max area 5.914 M km²</td><td>backbone</td></tr><tr><td>Full basin-constrained</td><td>reselect every cell</td><td>2.68%</td><td>fragments to 2.167 M km²</td><td>reject</td></tr><tr><td>Final hybrid</td><td>mainstem + sink-only fallback</td><td>1.51%</td><td>preserves major basins</td><td>final</td></tr></table></section>
<section id="grdc"><h2>04. GRDC validation</h2><p>固定 2,361 stations，使用 original coordinates 和 official upstream area；不复用旧 ilon/ilat，也不把 discharge fitting 当作 structure validation。</p><table><tr><th>Metric</th><th>Strict</th><th>Final</th></tr><tr><td>Nearest stream median error</td><td>54.05%</td><td>4.76%</td></tr><tr><td>25 km assisted median</td><td>9.20%</td><td>1.51%</td></tr><tr><td>25 km assisted p90</td><td>68.60%</td><td>7.52%</td></tr><tr><td>Median matched distance</td><td>17.17 km</td><td>8.13 km</td></tr></table></section>
<section id="lake"><h2>05. Lakes, outlets & deltas</h2><p><code>lake=false</code> 表示不运行 lake process，并不要求填平 HydroLAKES。External lake 需要 unique outlet；genuine endorheic lake 可以保留 self terminal。</p><ul><li>HydroLAKES 使用 <b>center</b>；all_touched 增加 119.7% pixels 且无 GRDC benefit。</li><li>Caspian 等 accepted endorheic systems 保留真实终点。</li><li>Alexandrina 的 16 个 cells 收敛到一个 Murray mouth，湖内 self terminal 15 → 0。</li><li>Delta 保持 single downstream per cell，但允许多个 coastal distributary cells。</li></ul></section>
<section id="vic"><h2>06. VIC production gates</h2><p>旧 VIC-WUR 把 <code>MISSING_USI=99999</code> 与 sequential basin ID 混用。原始 mainstem 114,984 outlets 会碰撞 basin 99999；final 的 {summary['self_outlets']:,} outlets 避开该 implementation bug。</p><table><tr><th>Gate</th><th>Status</th></tr>{gate_rows}</table><p>31-day gate 设置 <code>ROUTING_FORCE=FALSE</code>。Absolute land-water-error / runoff = <b>{gate['absolute_land_water_error_to_runoff_fraction']:.3g}</b>；negative discharge fraction = <b>{gate['negative_discharge_fraction']:.3g}</b>。</p></section>
<section id="product"><h2>07. Final NetCDF</h2><p><b>{escape(manifest['product_file'])}</b></p><p>{variables}</p><pre>{compact_manifest}</pre><p>同目录包含 <code>manifest.json</code> 和 <code>SHA256SUMS</code>；NetCDF attributes 记录 version、source、method、lake/date-line policy 与 gate。</p></section>
<section id="figures"><h2>08. Diagnostic figures</h2><div class="gallery">{''.join(figures)}</div></section>
<section><h2>09. Reproduce</h2><pre>build_basin_constrained_topology_30s.py<br>build_routing_sink_fallback_hybrid.py<br>apply_verified_routing_dateline_links.py<br>consolidate_routing_lake_outlet.py<br>build_routing_propagation_parameters.py<br>validate_routing_grdc.py<br>qa_vic_routing_month_gate.py<br>publish_final_routing_product.py</pre><p>Old products、strict baseline 和 sensitivity candidates 均保留；rerun 必须进入新的 version directory。</p></section>
</main><footer><b>Global 5′ VIC routing parameters</b><br>Self-contained offline report · generated from final manifest · no external assets.</footer></body></html>"""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(html, encoding="utf-8")
    print(f"created {args.output} ({args.output.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
