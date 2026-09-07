#!/usr/bin/env python
"""Identify which source raster the deployed MODFLOW aquifer thickness came
from, and characterise its missing-value mask.

`07mf_input/aqdepth_ini_oc.nc` carries no provenance metadata at all (its only
attribute is ``long_name = "GDAL Band Number 1"``), so the dataset behind it
cannot be read off the file. This script settles the question numerically: it
compares the deployed map cell-by-cell against every candidate source raster
given on the command line and reports, per candidate, whether the grids align,
whether the values are bit-identical on the overlap, and whether the
missing-value masks agree.

It then characterises the gap. Two questions decide how the gap should be
filled:

  * is the gap a mask shared by the whole input bundle (a domain artefact), or
    unique to the thickness map (a property of that dataset)?
  * do the gap cells fall in particular lithology classes?

The second is answered by crosstabbing the gap against the lithology-lookup
conductivity map (``ksat_log``), which is a 7-class product and *is* defined on
most of the cells where thickness is not. That crosstab is also what a
per-lithology fallback would have to be built on, so the per-class thickness
statistics of the cells that *do* have a value are reported alongside.

All statistics are computed inside the active domain only; the PCR rasters
extend beyond it and mixing the two gives numbers that do not reconcile.

Usage example:
    python qa_aqdepth_provenance.py \
        --domain /path/03vic_input/vic_global_5min_domain_nogl.nc \
        --aqdepth /path/07mf_input/aqdepth_ini_oc.nc \
        --candidate damc_ave=/path/isimip3b/inputmaps/damc_ave.nc \
        --candidate pcrglobwb2_thickness=/path/thickness_05min.nc:thickness_05min_map \
        --companion ksat_log=/path/07mf_input/ksat_log_oc.nc \
        --outdir /path/qa --tag aqdepth_provenance

Writes <tag>.json and <tag>.md into --outdir.
"""

import argparse
import json
import os
from datetime import datetime, timezone

import numpy as np
import xarray as xr

# The nodata sentinel PCRaster scalar maps carry into GDAL/netCDF conversions,
# and the one the original PCR-GLOBWB MODFLOW script tests against.
PCR_NODATA_SENTINELS = (-999.9, -9999.9, -3.402823e38)
PERCENTILES = (5, 25, 50, 75, 95)


def parse_spec(spec):
    """'name=path[:var]' -> (name, path, var|None). Tolerates ':' in paths."""
    if '=' not in spec:
        raise argparse.ArgumentTypeError(f'expected name=path[:var], got {spec!r}')
    name, rest = spec.split('=', 1)
    var = None
    if ':' in rest:
        head, tail = rest.rsplit(':', 1)
        # only treat the tail as a variable name if the head is a real file
        if os.path.exists(head):
            rest, var = head, tail
    return name, rest, var


def load_pcraster(path):
    """Read a PCRaster .map into a lat/lon DataArray via GDAL.

    The original PCR-GLOBWB inputs are PCRaster maps; being able to read them
    directly avoids a conversion step whose GDAL build may not have the netCDF
    driver, and keeps the comparison against the raw source rather than a copy.
    """
    from osgeo import gdal                                       # noqa: PLC0415
    ds = gdal.Open(path)
    if ds is None:
        raise ValueError(f'GDAL could not open {path}')
    x0, dx, _, y0, _, dy = ds.GetGeoTransform()
    band = ds.GetRasterBand(1)
    arr = band.ReadAsArray().astype('float64')
    nodata = band.GetNoDataValue()
    if nodata is not None:
        arr[np.isclose(arr, nodata, rtol=1e-6)] = np.nan
    lat = y0 + dy * (np.arange(ds.RasterYSize) + 0.5)
    lon = x0 + dx * (np.arange(ds.RasterXSize) + 0.5)
    return xr.DataArray(arr, dims=('lat', 'lon'),
                        coords={'lat': lat, 'lon': lon}), 'Band1'


def load_raster(path, var=None):
    """Return (DataArray, varname) with NaN for every recognised nodata code."""
    if path.endswith('.map'):
        return load_pcraster(path)
    ds = xr.open_dataset(path, decode_cf=True)
    if var is None:
        cands = [v for v in ds.data_vars
                 if ds[v].ndim == 2 and set(ds[v].dims) >= {'lat', 'lon'}]
        if not cands:
            raise ValueError(f'{path}: no 2-D lat/lon variable found')
        var = cands[0]
    da = ds[var].astype('float64')
    for sentinel in PCR_NODATA_SENTINELS:
        da = da.where(~np.isclose(da, sentinel, rtol=0, atol=abs(sentinel) * 1e-6))
    return da, var


def align_to(da, ref):
    """Select `da` onto `ref`'s grid. Returns (values, note) or (None, why).

    Coordinates are compared with a tolerance of a quarter cell: these rasters
    have been through PCRaster -> GDAL -> netCDF and back, and carry float32
    rounding in their coordinate axes that is far larger than any sane atol
    but far smaller than a cell.
    """
    dlat = float(np.diff(ref.lat)[0])
    tol = abs(dlat) * 0.25
    # PCRaster maps are north-up (descending latitude), the netCDF copies are
    # south-up. Put the candidate on the reference's axis direction first,
    # otherwise every comparison below fails on the sign alone.
    flipped = []
    for axis in ('lat', 'lon'):
        if np.sign(np.diff(da[axis])[0]) != np.sign(np.diff(ref[axis])[0]):
            da = da.isel({axis: slice(None, None, -1)})
            flipped.append(axis)
    flip_note = f' [{"+".join(flipped)} reversed]' if flipped else ''
    if da.shape == ref.shape and np.allclose(da.lat, ref.lat, atol=tol) \
            and np.allclose(da.lon, ref.lon, atol=tol):
        return da.values, 'identical grid' + flip_note
    cdlat = float(np.diff(da.lat)[0])
    if not np.isclose(abs(cdlat), abs(dlat), rtol=1e-3, atol=0):
        return None, (f'resolution differs: candidate {cdlat:.6f} vs '
                      f'reference {dlat:.6f} deg')
    try:
        sel = da.sel(lat=ref.lat, lon=ref.lon, method='nearest', tolerance=tol)
    except KeyError:
        return None, 'grids are offset; no cell-to-cell correspondence'
    return sel.values, (f'subset of a larger grid ({da.shape} -> {ref.shape})' + flip_note)


def describe(values, mask):
    """Percentile summary of `values` over the boolean `mask`."""
    v = values[mask & np.isfinite(values)]
    if v.size == 0:
        return {'n': 0}
    out = {'n': int(v.size), 'min': float(v.min()), 'max': float(v.max()),
           'mean': float(v.mean())}
    for p, q in zip(PERCENTILES, np.percentile(v, PERCENTILES)):
        out[f'p{p}'] = float(q)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--domain', required=True,
                    help='domain netCDF defining the active cells')
    ap.add_argument('--domain-var', default='mask')
    ap.add_argument('--aqdepth', required=True,
                    help='the deployed aquifer thickness raster to trace')
    ap.add_argument('--aqdepth-var', default=None)
    ap.add_argument('--candidate', action='append', default=[], type=parse_spec,
                    metavar='NAME=PATH[:VAR]',
                    help='candidate source raster; repeatable')
    ap.add_argument('--companion', action='append', default=[], type=parse_spec,
                    metavar='NAME=PATH[:VAR]',
                    help='other layer from the same bundle, for mask overlap; '
                         'repeatable')
    ap.add_argument('--crosstab', default=None, type=parse_spec,
                    metavar='NAME=PATH[:VAR]',
                    help='discrete-valued layer to crosstab the gap against '
                         '(e.g. the lithology-lookup ksat_log)')
    ap.add_argument('--elevation', default=None, type=parse_spec,
                    metavar='NAME=PATH[:VAR]', help='DEM, for per-class relief')
    ap.add_argument('--criterion-surface', default=None, type=parse_spec,
                    metavar='NAME=PATH[:VAR]',
                    help='land-surface elevation raster, to reconstruct the '
                         'published sediment-basin criterion')
    ap.add_argument('--criterion-floodplain', default=None, type=parse_spec,
                    metavar='NAME=PATH[:VAR]',
                    help='floodplain elevation raster, paired with '
                         '--criterion-surface')
    ap.add_argument('--criterion-threshold', type=float, default=50.0,
                    help='relief threshold in m separating sediment basins '
                         'from mountain ranges (de Graaf et al. 2015: 50)')
    ap.add_argument('--criterion-sweep', default='10,20,30,40,50,60,75,100,150',
                    help='comma-separated thresholds to sweep, to show whether '
                         'the published one is the best-matching value')
    ap.add_argument('--outdir', required=True)
    ap.add_argument('--tag', default='aqdepth_provenance')
    args = ap.parse_args()

    os.makedirs(args.outdir, exist_ok=True)
    report = {'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
              'domain': args.domain, 'aqdepth': args.aqdepth}

    dom = xr.open_dataset(args.domain)[args.domain_var]
    active = np.nan_to_num(dom.values, nan=0) == 1
    aq, aqvar = load_raster(args.aqdepth, args.aqdepth_var)
    report['aqdepth_var'] = aqvar
    if aq.shape != active.shape:
        raise SystemExit(f'aqdepth {aq.shape} does not match domain {active.shape}')
    aqv = aq.values
    have = active & np.isfinite(aqv)
    gap = active & ~np.isfinite(aqv)
    report['domain_cells'] = int(active.sum())
    report['aqdepth_defined'] = int(have.sum())
    report['aqdepth_gap'] = int(gap.sum())
    report['aqdepth_gap_frac'] = float(gap.sum() / active.sum())
    report['aqdepth_stats_where_defined'] = describe(aqv, have)
    report['aqdepth_unique_where_defined'] = int(np.unique(aqv[have]).size)

    # --- candidates: is the deployed map this raster? ------------------------
    report['candidates'] = {}
    for name, path, var in args.candidate:
        entry = {'path': path}
        try:
            cand, cvar = load_raster(path, var)
            entry['var'] = cvar
            entry['native_shape'] = list(cand.shape)
            vals, note = align_to(cand, aq)
            entry['alignment'] = note
            if vals is None:
                entry['verdict'] = 'not comparable'
            else:
                cf, af = np.isfinite(vals), np.isfinite(aqv)
                both = cf & af
                entry['mask_agree_cells'] = int((cf == af).sum())
                entry['mask_agree_frac'] = float((cf == af).mean())
                entry['both_finite'] = int(both.sum())
                if both.any():
                    d = np.abs(vals[both] - aqv[both])
                    entry['max_abs_diff'] = float(d.max())
                    entry['n_exact'] = int((d == 0).sum())
                    entry['frac_exact'] = float((d == 0).mean())
                    identical = (d.max() == 0.0) and bool((cf == af).all())
                else:
                    identical = False
                entry['verdict'] = ('IDENTICAL' if identical else
                                    'same values, different mask'
                                    if entry.get('max_abs_diff') == 0 else
                                    'different')
                # within domain only
                entry['in_domain_defined'] = int((np.isfinite(vals) & active).sum())
                entry['in_domain_stats'] = describe(vals, active)
        except Exception as exc:                                # noqa: BLE001
            entry['error'] = f'{type(exc).__name__}: {exc}'
        report['candidates'][name] = entry

    # --- companions: is the gap shared by the bundle? ------------------------
    report['companions'] = {}
    for name, path, var in args.companion:
        entry = {'path': path}
        try:
            comp, cvar = load_raster(path, var)
            entry['var'] = cvar
            vals, note = align_to(comp, aq)
            entry['alignment'] = note
            if vals is not None:
                cgap = active & ~np.isfinite(vals)
                entry['gap_cells'] = int(cgap.sum())
                entry['gap_frac'] = float(cgap.sum() / active.sum())
                entry['overlap_with_aqdepth_gap'] = int((cgap & gap).sum())
                entry['gap_cells_where_aqdepth_has_value'] = int((cgap & have).sum())
                entry['aqdepth_gap_covered_by_this_layer'] = int((gap & np.isfinite(vals)).sum())
                entry['unique_values_in_domain'] = int(
                    np.unique(vals[active & np.isfinite(vals)]).size)
        except Exception as exc:                                # noqa: BLE001
            entry['error'] = f'{type(exc).__name__}: {exc}'
        report['companions'][name] = entry

    # --- crosstab the gap against a discrete layer ---------------------------
    if args.crosstab:
        name, path, var = args.crosstab
        entry = {'path': path}
        try:
            xt, cvar = load_raster(path, var)
            entry['var'] = cvar
            vals, note = align_to(xt, aq)
            entry['alignment'] = note
            if vals is None:
                raise ValueError(f'crosstab layer not on the reference grid: {note}')
            elev = None
            if args.elevation:
                ename, epath, evar = args.elevation
                ed, _ = load_raster(epath, evar)
                elev, enote = align_to(ed, aq)
                entry['elevation'] = epath
                entry['elevation_alignment'] = enote
            classes = np.unique(vals[active & np.isfinite(vals)])
            entry['n_classes'] = int(classes.size)
            rows = []
            for c in classes:
                sel = active & np.isfinite(vals) & (vals == c)
                row = {'class_value': float(c),
                       'cells_in_domain': int(sel.sum()),
                       'cells_with_thickness': int((sel & have).sum()),
                       'cells_in_gap': int((sel & gap).sum())}
                row['gap_frac'] = (row['cells_in_gap'] / row['cells_in_domain']
                                   if row['cells_in_domain'] else None)
                row['share_of_all_gap'] = (row['cells_in_gap'] / int(gap.sum())
                                           if gap.sum() else None)
                row['thickness_where_defined'] = describe(aqv, sel & have)
                if elev is not None:
                    row['elev_gap'] = describe(elev, sel & gap)
                    row['elev_defined'] = describe(elev, sel & have)
                rows.append(row)
            entry['classes'] = rows
            entry['gap_cells_without_class'] = int((gap & ~np.isfinite(vals)).sum())
        except Exception as exc:                                # noqa: BLE001
            entry['error'] = f'{type(exc).__name__}: {exc}'
        report['crosstab'] = entry

    # --- reconstruct the published sediment-basin criterion -----------------
    # de Graaf et al. (2015) define sediment basins -- the only cells that get
    # a thickness -- as those where (surface elevation - floodplain elevation)
    # is at most 50 m; everything above that is a "mountain range with
    # negligible sediment thickness" and is left undefined. If that is really
    # what the gap is, the gap must reproduce from the two elevation rasters.
    if args.criterion_surface and args.criterion_floodplain:
        entry = {'threshold_m': args.criterion_threshold}
        try:
            _, spath, svar = args.criterion_surface
            _, fpath, fvar = args.criterion_floodplain
            entry['surface'], entry['floodplain'] = spath, fpath
            sd, _ = load_raster(spath, svar)
            fd, _ = load_raster(fpath, fvar)
            sv, snote = align_to(sd, aq)
            fv, fnote = align_to(fd, aq)
            entry['surface_alignment'], entry['floodplain_alignment'] = snote, fnote
            if sv is None or fv is None:
                raise ValueError('criterion rasters not on the reference grid')
            relief = sv - fv
            usable = active & np.isfinite(relief)
            entry['cells_usable'] = int(usable.sum())
            entry['relief_stats_where_thickness_defined'] = describe(relief, have)
            entry['relief_stats_in_gap'] = describe(relief, gap)

            sweep = []
            for thr in [float(x) for x in args.criterion_sweep.split(',')]:
                basin = usable & (relief <= thr)
                mountain = usable & (relief > thr)
                tp = int((basin & have).sum())     # basin and has thickness
                fp = int((basin & gap).sum())      # basin but no thickness
                fn = int((mountain & have).sum())  # mountain but has thickness
                tn = int((mountain & gap).sum())   # mountain and no thickness
                n = tp + fp + fn + tn
                sweep.append({
                    'threshold_m': thr,
                    'basin_and_defined': tp, 'basin_but_gap': fp,
                    'mountain_but_defined': fn, 'mountain_and_gap': tn,
                    'agreement': (tp + tn) / n if n else None,
                    'gap_recall': tn / (tn + fp) if (tn + fp) else None,
                    'gap_precision': tn / (tn + fn) if (tn + fn) else None,
                })
            entry['sweep'] = sweep
            best = max(sweep, key=lambda r: r['agreement'] or 0)
            entry['best_threshold_m'] = best['threshold_m']
            entry['best_agreement'] = best['agreement']
            entry['at_published_threshold'] = next(
                (r for r in sweep
                 if np.isclose(r['threshold_m'], args.criterion_threshold)), None)
        except Exception as exc:                                # noqa: BLE001
            entry['error'] = f'{type(exc).__name__}: {exc}'
        report['criterion'] = entry

    jpath = os.path.join(args.outdir, f'{args.tag}.json')
    with open(jpath, 'w') as fh:
        json.dump(report, fh, indent=2)

    # --- markdown summary ----------------------------------------------------
    L = [f'# aqdepth provenance check ({args.tag})', '',
         f'generated {report["generated_utc"]}', '',
         f'- domain: `{args.domain}` — {report["domain_cells"]:,} active cells',
         f'- traced raster: `{args.aqdepth}` (var `{aqvar}`)',
         f'- defined on {report["aqdepth_defined"]:,} cells, '
         f'missing on {report["aqdepth_gap"]:,} '
         f'({report["aqdepth_gap_frac"]:.1%}), '
         f'{report["aqdepth_unique_where_defined"]:,} unique values', '',
         '## Candidate sources', '',
         '| candidate | alignment | mask agreement | max abs diff | verdict |',
         '| --- | --- | --- | --- | --- |']
    for name, e in report['candidates'].items():
        if 'error' in e:
            L.append(f'| {name} | — | — | — | ERROR {e["error"]} |')
            continue
        mad = e.get('max_abs_diff')
        L.append(f'| {name} | {e.get("alignment","—")} | '
                 f'{e.get("mask_agree_frac", float("nan")):.6f} | '
                 f'{"—" if mad is None else f"{mad:.6g}"} | '
                 f'**{e.get("verdict","—")}** |')
    if report['companions']:
        L += ['', '## Same-bundle layers (is the gap shared?)', '',
              '| layer | own gap | overlap with aqdepth gap | covers aqdepth gap | unique values |',
              '| --- | --- | --- | --- | --- |']
        for name, e in report['companions'].items():
            if 'error' in e:
                L.append(f'| {name} | ERROR {e["error"]} | | | |')
                continue
            L.append(f'| {name} | {e.get("gap_cells",0):,} '
                     f'({e.get("gap_frac",0):.1%}) | '
                     f'{e.get("overlap_with_aqdepth_gap",0):,} | '
                     f'{e.get("aqdepth_gap_covered_by_this_layer",0):,} | '
                     f'{e.get("unique_values_in_domain","—")} |')
    xt = report.get('crosstab')
    if xt and 'classes' in xt:
        L += ['', '## Gap by lithology class', '',
              '| class | cells | with thickness | in gap | gap % | share of gap | '
              'thickness p25/p50/p75 (m) | median elev gap / defined (m) |',
              '| --- | --- | --- | --- | --- | --- | --- | --- |']
        for r in xt['classes']:
            t = r['thickness_where_defined']
            tt = ('—' if not t.get('n') else
                  f'{t["p25"]:.0f} / {t["p50"]:.0f} / {t["p75"]:.0f}')
            eg = r.get('elev_gap', {}).get('p50')
            ed = r.get('elev_defined', {}).get('p50')
            ee = ('—' if eg is None and ed is None else
                  f'{"—" if eg is None else f"{eg:.0f}"} / '
                  f'{"—" if ed is None else f"{ed:.0f}"}')
            L.append(f'| {r["class_value"]:g} | {r["cells_in_domain"]:,} | '
                     f'{r["cells_with_thickness"]:,} | {r["cells_in_gap"]:,} | '
                     f'{(r["gap_frac"] or 0):.1%} | '
                     f'{(r["share_of_all_gap"] or 0):.1%} | {tt} | {ee} |')
        L.append('')
        L.append(f'gap cells with no lithology class either: '
                 f'{xt["gap_cells_without_class"]:,}')
    cr = report.get('criterion')
    if cr and 'sweep' in cr:
        L += ['', '## Reconstructed sediment-basin criterion',
              '',
              f'relief = surface - floodplain, from `{cr["surface"]}` '
              f'and `{cr["floodplain"]}`; '
              f'{cr["cells_usable"]:,} cells usable.',
              '',
              f'- median relief where thickness IS defined: '
              f'{cr["relief_stats_where_thickness_defined"].get("p50", float("nan")):.1f} m',
              f'- median relief in the gap: '
              f'{cr["relief_stats_in_gap"].get("p50", float("nan")):.1f} m',
              '',
              '| threshold (m) | basin & defined | basin but gap | mountain but defined | mountain & gap | agreement | gap recall |',
              '| --- | --- | --- | --- | --- | --- | --- |']
        for r in cr['sweep']:
            L.append(f'| {r["threshold_m"]:g} | {r["basin_and_defined"]:,} | '
                     f'{r["basin_but_gap"]:,} | {r["mountain_but_defined"]:,} | '
                     f'{r["mountain_and_gap"]:,} | '
                     f'{(r["agreement"] or 0):.4f} | {(r["gap_recall"] or 0):.4f} |')
        L += ['', f'best-matching threshold: {cr["best_threshold_m"]:g} m '
                  f'(agreement {cr["best_agreement"]:.4f})']
    mpath = os.path.join(args.outdir, f'{args.tag}.md')
    with open(mpath, 'w') as fh:
        fh.write('\n'.join(L) + '\n')
    print(f'wrote {jpath}\nwrote {mpath}')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
