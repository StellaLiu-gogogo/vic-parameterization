#!/usr/bin/env python
"""Check a coupled FOC month: did the capillary-rise path do what it claims?

FOC adds one path to POC: MODFLOW's EVT package (capillary rise) ->
`get_cpr_array()` (m3/day -> mm/month) -> `update_statefile()`, which adds
the month's capillary rise to layer 3 of STATE_SOIL_MOISTURE and spills any
excess over `max_moist` upward. Nothing else differs, so with the same inputs
the month's VIC run must be identical to a POC run of the same month, and the
only difference between the two end-of-month states is that edit. A POC tree
that ran the same month is therefore the reference that isolates the FOC edit.

Reported (and judged) per the handover brief section 3.3:
  1. EVT registered: the MODFLOW listing carries an EVT budget term; the EVT
     package file's MAXBOUND equals the cells the parameter file registers.
  2. Magnitude: `capillary_rise` (mm/month) exported by the driver -- stats,
     cells above 50 mm/month; export vs listing EVT rate x days.
  3. State file: opens, size, other STATE_ variables and snow bands 1..n
     untouched, NaN pattern unchanged, Cv-weighted moisture <= max_moist.
  4. Conservation: water added to the VIC column (Cv-weighted delta, band 0,
     summed over layers) vs the capillary rise the driver exported, per cell
     and as a global volume; also vs the listing's EVT volume.

The script measures; it does not edit anything. Run on a compute node (the
state is read one vegetation class at a time, ~1 GB per slice).

Usage example:
    python check_coupled_foc_smoke.py --tree Simulation_focsmoke --reference-tree Simulation_rstA \
        --month 1979-01 --capillary static/global/capillary_rise_oc_v2.nc \
        --bundle bundles/natural_v1/....nc --domain vic_global_5min_domain_nogl.nc \
        --joblog Simulation/log/global/cpl_foc_26645008.out --report focsmoke.json
"""
import argparse
import calendar
import json
import os
import re
import sys

import netCDF4 as nc
import numpy as np
import xarray as xr


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--tree', required=True, help='FOC CPL_SIM tree')
    p.add_argument('--reference-tree', required=True, help='POC CPL_SIM tree that ran the same month from the same inputs')
    p.add_argument('--mode', default='nat')
    p.add_argument('--vic-out-suffix', default='5min_nogl')
    p.add_argument('--month', required=True, help='YYYY-MM')
    p.add_argument('--capillary', required=True, help='the VIC_MF_CAPILLARY_FILE the run used')
    p.add_argument('--bundle', required=True, help='VIC parameter bundle (Cv)')
    p.add_argument('--domain', required=True)
    p.add_argument('--joblog', default=None)
    p.add_argument('--report', default=None)
    p.add_argument('--tolerance', type=float, default=0.01, help='relative tolerance for the volume comparisons')
    return p.parse_args()


def stats(v, sel):
    x = v[sel & np.isfinite(v)]
    if x.size == 0:
        return None
    return {'n': int(x.size), 'min': float(x.min()), 'p05': float(np.percentile(x, 5)),
            'p50': float(np.percentile(x, 50)), 'mean': float(x.mean()),
            'p95': float(np.percentile(x, 95)), 'max': float(x.max())}


def last_budget_block(lst_path):
    """Return the last VOLUME BUDGET block of a MODFLOW 6 listing as {term: {in,out}} plus discrepancy."""
    block, cur, inblock = None, [], False
    with open(lst_path, 'r', errors='replace') as f:
        for line in f:
            if 'VOLUME BUDGET FOR ENTIRE MODEL' in line:
                inblock, cur = True, [line]
            elif inblock:
                cur.append(line)
                if 'PERCENT DISCREPANCY' in line:
                    block, inblock = cur, False
    if block is None:
        return None
    out, side = {'terms': {}, 'percent_discrepancy': None}, None
    for line in block:
        s = line.strip()
        if s.startswith('IN:'):
            side = 'in'
        elif s.startswith('OUT:'):
            side = 'out'
        m = re.match(r'^([A-Z]+) =\s+([-0-9.E+]+)\s+([A-Z]+) =\s+([-0-9.E+]+)', s)
        if m and side:
            term = m.group(1)
            out['terms'].setdefault(term, {})
            out['terms'][term][side + '_cumulative_m3'] = float(m.group(2))
            out['terms'][term][side + '_rate_m3_day'] = float(m.group(4))
        m = re.search(r'PERCENT DISCREPANCY =\s+([-0-9.]+)', s)
        if m:
            out['percent_discrepancy'] = float(m.group(1))
    return out


def main():
    args = parse_args()
    y, m = (int(s) for s in args.month.split('-'))
    days = calendar.monthrange(y, m)[1]
    ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
    foc, poc = '%s_foc' % args.mode, '%s_poc' % args.mode
    rep = {'month': args.month, 'days': days, 'tree': args.tree, 'reference_tree': args.reference_tree, 'checks': {}}
    checks = rep['checks']

    dom = xr.open_dataset(args.domain)
    land = np.nan_to_num(dom['mask'].values) == 1
    area = dom['area'].values.astype(np.float64)
    cap = xr.open_dataset(args.capillary)
    cprate, cpd, cps = (cap[v].values for v in ('cprate', 'cpdistinct', 'cpsurface'))
    max_moist = cap['max_moist'].values.astype(np.float64)
    registered = land & np.isfinite(cprate) & np.isfinite(cpd) & np.isfinite(cps) & (cprate != 0)
    rep['evt_cells_in_parameter_file'] = int(registered.sum())

    # ---- 0. job log ---------------------------------------------------------------
    if args.joblog and os.path.exists(args.joblog):
        txt = open(args.joblog, errors='replace').read()
        rep['joblog'] = {
            'saturated_lines': re.findall(r'there are cells in layer \d saturated', txt),
            'not_saturated_lines': re.findall(r'layer \d is not saturated', txt),
            'top_layer_overflow': 'no where to add the excess water' in txt,
            'state_updated': 'updated the state file' in txt,
            'normal_terminations': txt.count('Normal termination of simulation'),
            'tracebacks': txt.count('Traceback'),
            'error_lines': len(re.findall(r'\[ERROR\]|ERROR', txt)),
            'exit_line': (re.findall(r'cpl_foc exit=\d+.*', txt) or [None])[-1],
        }

    # ---- 1. EVT registered ------------------------------------------------------------
    ws = os.path.join(args.tree, 'tmp/global/modflow_workspace/mf_%s' % foc)
    lst = os.path.join(ws, 'mf_%s.lst' % foc)
    evtf = os.path.join(ws, 'mf_%s.evt' % foc)
    budget = last_budget_block(lst) if os.path.exists(lst) else None
    maxbound = None
    if os.path.exists(evtf):
        with open(evtf, errors='replace') as f:
            for line in f:
                mm = re.search(r'MAXBOUND\s+(\d+)', line, re.I)
                if mm:
                    maxbound = int(mm.group(1)); break
    rep['evt'] = {'package_file': os.path.exists(evtf), 'maxbound': maxbound, 'listing_budget': budget}
    evt_rate = budget['terms'].get('EVT', {}).get('out_rate_m3_day') if budget else None
    checks['evt_registered_in_listing'] = bool(budget and 'EVT' in budget['terms'])
    checks['evt_maxbound_equals_parameter_file'] = bool(maxbound == int(registered.sum()))
    checks['listing_discrepancy_below_0.1pct'] = bool(
        budget and budget['percent_discrepancy'] is not None and abs(budget['percent_discrepancy']) < 0.1)

    # ---- 2. magnitude ---------------------------------------------------------------
    cpr_file = os.path.join(args.tree, 'result/global/modflow/capillary/global_%s_capillary_rise.nc' % foc)
    cpr = None
    if os.path.exists(cpr_file):
        with nc.Dataset(cpr_file) as ds:
            t = ds.variables['time']
            times = nc.num2date(t[:], t.units, getattr(t, 'calendar', 'standard'))
            idx = [i for i, d in enumerate(times) if d.year == y and d.month == m]
            if idx:
                cpr = np.array(ds.variables['capillary_rise'][idx[-1], :, :], dtype=np.float64)
    if cpr is not None:
        pos = land & (cpr > 0)
        cpr_volume = float(np.nansum(np.where(land, cpr, 0.0) / 1000.0 * area))
        rep['capillary_rise_export'] = {
            'file': cpr_file, 'cells_gt_0': int(pos.sum()), 'cells_outside_registered_gt_0': int(np.sum(pos & ~registered)),
            'mm_month_on_positive_cells': stats(cpr, pos), 'cells_gt_50_mm_month': int(np.sum(pos & (cpr > 50))),
            'global_volume_m3': cpr_volume,
            'listing_evt_volume_m3': (evt_rate * days) if evt_rate is not None else None,
        }
        if evt_rate:
            rel = abs(cpr_volume - evt_rate * days) / (evt_rate * days)
            rep['capillary_rise_export']['export_vs_listing_relative_diff'] = float(rel)
            checks['export_matches_listing_evt'] = bool(rel < args.tolerance)
        checks['no_cell_above_50_mm_month'] = bool(np.sum(pos & (cpr > 50)) == 0)
    else:
        checks['capillary_export_exists'] = False

    # ---- 3+4. state file and conservation -------------------------------------------------
    st_foc = os.path.join(args.tree, 'state/global/vic/%s_state_file_.%04d%02d01_00000.nc' % (foc, ny, nm))
    st_poc = os.path.join(args.reference_tree, 'state/global/vic/%s_state_file_.%04d%02d01_00000.nc' % (poc, ny, nm))
    rep['state'] = {'foc': st_foc, 'poc_reference': st_poc,
                    'foc_size_bytes': os.path.getsize(st_foc) if os.path.exists(st_foc) else None,
                    'poc_size_bytes': os.path.getsize(st_poc) if os.path.exists(st_poc) else None}
    checks['state_file_exists'] = os.path.exists(st_foc)
    if os.path.exists(st_foc) and os.path.exists(st_poc):
        bun = xr.open_dataset(args.bundle)
        cv = np.nan_to_num(bun['Cv'].values.astype(np.float64))
        cv_sum2 = (cv ** 2).sum(axis=0)
        # update_statefile edits snow band 0 only; the grid-cell mean weights it by AreaFract[0]
        af0 = np.nan_to_num(bun['AreaFract'].values[0].astype(np.float64)) if 'AreaFract' in bun else np.ones_like(cv_sum2)
        with nc.Dataset(st_foc) as a, nc.Dataset(st_poc) as b:
            checks['state_file_opens'] = True
            va, vb = a.variables['STATE_SOIL_MOISTURE'], b.variables['STATE_SOIL_MOISTURE']
            nveg, nband, nlay = va.shape[:3]
            delta_w = np.zeros((nlay,) + va.shape[3:])          # Cv-weighted delta, band 0
            after_w = np.zeros_like(delta_w)                    # Cv-weighted moisture after, band 0
            other_bands_diff, nan_mismatch, band0_masked_changed = 0, 0, 0
            fill_to_value, value_to_fill = 0, 0          # direction of NaN-pattern changes
            fill_to_value_cv0, fill_to_value_layers = 0, np.zeros(nlay, dtype=int)
            for v in range(nveg):
                xa = np.ma.filled(va[v, :, :, :, :].astype(np.float64), np.nan)
                xb = np.ma.filled(vb[v, :, :, :, :].astype(np.float64), np.nan)
                nan_mismatch += int(np.sum(np.isnan(xa) != np.isnan(xb)))
                f2v = np.isnan(xb) & ~np.isnan(xa)
                fill_to_value += int(f2v.sum()); value_to_fill += int(np.sum(~np.isnan(xb) & np.isnan(xa)))
                fill_to_value_cv0 += int(np.sum(f2v & (cv[v][None, None] == 0)))
                fill_to_value_layers += f2v.sum(axis=(0, 2, 3)).astype(int)
                d = np.where(np.isnan(xa) | np.isnan(xb), 0.0, xa - xb)
                other_bands_diff += int(np.sum(d[1:] != 0))
                delta_w += np.nan_to_num(d[0]) * cv[v][None]
                after_w += np.nan_to_num(np.where(np.isnan(xa[0]), 0.0, xa[0])) * cv[v][None]
            other_vars = {}
            for name in a.variables:
                if not name.startswith('STATE_') or name == 'STATE_SOIL_MOISTURE':
                    continue
                if name not in b.variables:
                    other_vars[name] = 'missing in reference'; continue
                xa = np.ma.filled(a.variables[name][:].astype(np.float64), np.nan)
                xb = np.ma.filled(b.variables[name][:].astype(np.float64), np.nan)
                same = (xa.shape == xb.shape) and np.array_equal(np.isnan(xa), np.isnan(xb)) and \
                       np.array_equal(np.nan_to_num(xa), np.nan_to_num(xb))
                other_vars[name] = bool(same)
        total_delta = delta_w.sum(axis=0)
        added_volume = float(np.nansum(np.where(land, total_delta, 0.0) / 1000.0 * area))
        added_volume_band_weighted = float(np.nansum(np.where(land, total_delta * af0, 0.0) / 1000.0 * area))
        cpr0 = np.nan_to_num(cpr) if cpr is not None else np.zeros_like(total_delta)
        touched = land & (total_delta != 0)
        over = np.zeros(nlay, dtype=int)
        for l in range(nlay):
            over[l] = int(np.sum(land & (cpr0 > 0) & (after_w[l] > max_moist[l] + 1e-6)))
        ratio = np.where(cpr0 > 0, total_delta / np.where(cpr0 > 0, cpr0, 1.0), np.nan)
        cv2_match = land & (cpr0 > 0) & np.isfinite(ratio) & (np.abs(ratio - cv_sum2) < 1e-6)
        one_match = land & (cpr0 > 0) & np.isfinite(ratio) & (np.abs(ratio - 1.0) < 1e-6)
        rep['state'].update({
            'nan_pattern_mismatch': nan_mismatch,
            'nan_pattern_fill_to_value': fill_to_value,
            'nan_pattern_fill_to_value_in_absent_tiles_Cv0': fill_to_value_cv0,
            'nan_pattern_fill_to_value_per_layer': fill_to_value_layers.tolist(),
            'nan_pattern_value_to_fill': value_to_fill,
            'snow_bands_1_to_n_cells_changed': other_bands_diff,
            'other_state_variables_identical': all(v is True for v in other_vars.values()),
            'other_state_variables_not_identical': [k for k, v in other_vars.items() if v is not True],
            'cells_with_moisture_change': int(touched.sum()),
            'cells_changed_without_capillary_rise': int(np.sum(touched & (cpr0 <= 0))),
            'cells_with_capillary_rise_but_no_change': int(np.sum(land & (cpr0 > 0) & (total_delta == 0))),
            'cv_weighted_delta_mm_per_layer_on_cpr_cells': [stats(delta_w[l], land & (cpr0 > 0)) for l in range(nlay)],
            'cells_above_max_moist_after_update_per_layer': over.tolist(),
            'added_over_exported_ratio_on_cpr_cells': stats(ratio, land & (cpr0 > 0)),
            'cells_where_added_equals_exported': int(one_match.sum()),
            'cells_where_added_equals_exported_times_sum_Cv2': int(cv2_match.sum()),
            'sum_Cv2_on_cpr_cells': stats(cv_sum2, land & (cpr0 > 0)),
            'added_volume_m3': added_volume,
            'added_volume_m3_weighted_by_AreaFract_band0': added_volume_band_weighted,
            'AreaFract_band0_on_cpr_cells': stats(af0, land & (cpr0 > 0)),
            'exported_volume_m3': rep.get('capillary_rise_export', {}).get('global_volume_m3'),
            'listing_evt_volume_m3': (evt_rate * days) if evt_rate is not None else None,
        })
        exported = rep['state']['exported_volume_m3']
        if exported:
            rel = abs(added_volume - exported) / exported
            rep['state']['added_vs_exported_relative_diff'] = float(rel)
            checks['water_added_equals_water_exported'] = bool(rel < args.tolerance)
        checks['state_other_variables_untouched'] = bool(rep['state']['other_state_variables_identical'])
        checks['state_nan_pattern_unchanged'] = bool(nan_mismatch == 0)
        # the cap writes max_moist into every veg index, including absent tiles (Cv == 0) that were fill;
        # VIC never reads those, so only a change in a PRESENT tile is a hard failure
        checks['state_nan_pattern_unchanged_in_present_tiles'] = bool(
            value_to_fill == 0 and fill_to_value == fill_to_value_cv0)
        checks['state_no_layer_above_max_moist'] = bool(over.sum() == 0)
        checks['state_size_within_20pct_of_reference'] = bool(
            abs(rep['state']['foc_size_bytes'] - rep['state']['poc_size_bytes']) / rep['state']['poc_size_bytes'] < 0.2)
    elif os.path.exists(st_foc):
        with nc.Dataset(st_foc) as a:
            checks['state_file_opens'] = 'STATE_SOIL_MOISTURE' in a.variables

    # ---- VIC month output identical to POC (same inputs, FOC edits only the state afterwards) -----
    va_p = os.path.join(args.tree, 'result/global/vic/%s/%s_%s.%04d-%02d.nc' % (foc, foc, args.vic_out_suffix, y, m))
    vb_p = os.path.join(args.reference_tree, 'result/global/vic/%s/%s_%s.%04d-%02d.nc' % (poc, poc, args.vic_out_suffix, y, m))
    if os.path.exists(va_p) and os.path.exists(vb_p):
        a, b = xr.open_dataset(va_p), xr.open_dataset(vb_p)
        diffs = {}
        for v in a.data_vars:
            if v not in b.data_vars:
                diffs[v] = 'missing'; continue
            xa, xb = np.asarray(a[v].values, np.float64), np.asarray(b[v].values, np.float64)
            d = np.where(np.isnan(xa) & np.isnan(xb), 0.0, np.abs(xa - xb))
            diffs[v] = float(np.nanmax(d)) if d.size else 0.0
        rep['vic_month_output_vs_poc_max_abs_diff'] = diffs
        checks['vic_month_identical_to_poc'] = bool(all(isinstance(x, float) and x == 0.0 for x in diffs.values()))
    gwl = os.path.join(args.tree, 'result/global/modflow/gwl/%s/mf_%s_gwl_%04d%02d%02d.nc' % (foc, foc, y, m, days))
    checks['head_file_exists'] = os.path.exists(gwl)

    hard = ['evt_registered_in_listing', 'evt_maxbound_equals_parameter_file', 'state_file_exists', 'state_file_opens',
            'state_other_variables_untouched', 'state_nan_pattern_unchanged_in_present_tiles', 'head_file_exists']
    rep['hard_checks_passed'] = bool(all(checks.get(k, False) for k in hard))
    rep['all_checks_passed'] = bool(all(checks.values()))
    print(json.dumps(rep, indent=2, default=str), flush=True)
    if args.report:
        with open(args.report, 'w') as f:
            json.dump(rep, f, indent=2, default=str)
        print('report ->', args.report)
    print('HARD CHECKS:', 'passed' if rep['hard_checks_passed'] else 'FAILED',
          '| ALL CHECKS:', 'passed' if rep['all_checks_passed'] else 'not all passed (see checks)')
    sys.exit(0 if rep['hard_checks_passed'] else 1)


if __name__ == '__main__':
    main()
