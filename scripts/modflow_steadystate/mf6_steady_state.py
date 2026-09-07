#!/usr/bin/env python
"""Global MODFLOW 6 steady-state preparation and run for VIC-WUR coupling.

Rebuilt 2026-08 from the audited historical implementations (see
docs/MODFLOW_SteadyState_历史审计与重构方案_20260822.md). Reference baseline:
01oc_natural/99input_processing/07steady_state_mf_DRN_dailybankfull.ipynb.

Domain and grid
---------------
* Grid: VIC-WUR native 5 arcmin, 1680 x 4320 (56S-84N), latitude ascending.
* Active domain: the current VIC-WUR domain WITHOUT Greenland
  (vic_global_5min_domain_nogl.nc, 2,188,551 land cells). The MODFLOW active
  domain is rebuilt from this mask so VIC and MODFLOW agree cell-by-cell.
* DIS uses uniform rectangular cells (delr = delc = 1/12 deg * 111 km).
  This cannot represent the true latitude-dependent cell geometry, so all
  vertical fluxes are rescaled by (true cell area) / (delr * delc), and
  conductances use the true cell area. Inherited PCR-GLOBWB convention;
  volume-conserving for vertical exchanges.

Boundary condition design (RIV / DRN / CHD semantics)
-----------------------------------------------------
* CHD: ocean cells within 2 cells of land (8-connectivity) form a constant
  head ring at sea level (head = 0) in both layers. All other ocean cells
  are inactive.
* RIV, "river cells" (bankfull width >= 30 m and valid slope): two-way
  river-aquifer exchange. Stage and bed are derived from bankfull and mean
  discharge via Lacey width (w = 4.8*sqrt(Qbank)) and Manning depth.
* RIV, "drain-style cells" (all other land cells): stage == bed == land
  surface (or floodplain surface for wide-but-flat rivers), so the entry can
  only RECEIVE groundwater, mimicking small-scale surface drainage. This is
  the inherited PCR-GLOBWB design, kept intentionally: one RIV package hosts
  both true rivers and the small-river drainage term.
* DRN on every land cell: linear-reservoir drainage above the floodplain
  surface, elevation = Z0_floodplain, conductance = clip(KQ3,1e-4,1)*Sy*A
  (PCR-GLOBWB recession parameterisation). DRN and RIV intentionally coexist
  on river cells: RIV represents channel exchange, DRN represents floodplain
  /shallow-subsurface drainage. Downstream coupling must sum RIV+DRN as the
  groundwater contribution to routing (no double counting: they drain
  different conceptual stores).

Hydrogeology (documented PCR-GLOBWB legacy, deliberately retained)
------------------------------------------------------------------
Aquifer thickness (damc), log-permeabilities (lkmc/kl1B/kl2B), storage
coefficient, recession coefficient KQ3, floodplain/min DEM. NOTE: the l1/l2
naming of the confining-layer permeabilities is inherited as-is from the
historical implementation (top layer <- kl2B, bottom layer <- kl1B).

Hydrological inputs (VIC-WUR, REQUIRED, fail-fast)
--------------------------------------------------
* RECHARGE_INPUT : long-term mean VIC-WUR groundwater recharge [mm/year]
* DISCHARGE_INPUT: long-term mean VIC-WUR routed discharge [m3/s]
* BANKFULL_DISCHARGE_INPUT: product of bankfull_preprocessing.py [m3/s]
If a file is missing the script stops; it never falls back to historical
PCR-GLOBWB data.

Units: length m, time days, conductance m2/day, budget m3/day.

Usage:
    python mf6_steady_state.py --output-root /path/to/run_dir [options]
    python mf6_steady_state.py ... --subset 20,40,60,90 --tag indus_test
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import xarray as xr

# ----------------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------------

VIC_ROOT = '/lustre/nobackup/WUR/ESG/liu297/vic_global'
MF_INPUT = f'{VIC_ROOT}/01oc_natural/07mf_input'

# --- The three VIC-WUR hydrological inputs (REQUIRED, fail-fast) -----------
# 1979-2019 products of the 41-year NAT-PCV production, GWM=TRUE arm
# (wur-wsg/VIC e083c9f3). See docs/MODFLOW_SteadyState_输入更新_prod41yr_20260906.md;
# they replace the 2025 placeholders mean30year_1979_2010_vicwur5min.nc (both
# recharge and discharge) and bankfull_discharge_daily_1979_2018.nc, which are
# left in place untouched. Variable names are unchanged.
MF_SS_INPUTS = f'{VIC_ROOT}/vic_parameter/outputs/modflow_steadystate/inputs_prod41yr_gwm_v1'
RECHARGE_INPUT = f'{MF_SS_INPUTS}/mean41yr_1979_2019_natpcv_gwm_v1.nc'
RECHARGE_VAR = 'OUT_GWRECHARGE'          # mm/year (annual sum, time-mean)
DISCHARGE_INPUT = f'{MF_SS_INPUTS}/mean41yr_1979_2019_natpcv_gwm_v1.nc'
DISCHARGE_VAR = 'OUT_DISCHARGE'          # m3/s
BANKFULL_DISCHARGE_INPUT = f'{MF_SS_INPUTS}/bankfull_discharge_daily_1979_2019_natpcv_gwm_v1.nc'
BANKFULL_VAR = 'bankfull_discharge'      # m3/s

# --- Domain (single source of truth for the active domain) -----------------
VIC_DOMAIN = f'{VIC_ROOT}/01oc_natural/03vic_input/vic_global_5min_domain_nogl.nc'

# --- Hydrogeological / topographic parameters (PCR-GLOBWB legacy) ----------
STATIC_INPUTS = {
    'dem':           (f'{MF_INPUT}/dem_ini_oc.nc', 'elev'),
    'min_dem':       (f'{MF_INPUT}/min_dem_oc.nc', 'Band1'),
    'z0_floodplain': (f'{MF_INPUT}/Z0_floodplain_oc.nc', 'Band1'),
    'aqdepth':       (f'{MF_INPUT}/aqdepth_ini_oc.nc', 'Band1'),
    'ksat_log':      (f'{MF_INPUT}/ksat_log_oc.nc', 'Band1'),
    'ksat_l1_log':   (f'{MF_INPUT}/ksat_l1_conf_log_oc.nc', 'Band1'),
    'ksat_l2_log':   (f'{MF_INPUT}/ksat_l2_conf_log_oc.nc', 'Band1'),
    'kq3':           (f'{MF_INPUT}/KQ3_oc.nc', 'Band1'),
    'sy':            (f'{MF_INPUT}/spe_yi_inp_oc.nc', 'Band1'),
    'riv_slope':     (f'{MF_INPUT}/riv_slope_oc.nc', 'Band1'),
}

MF6_EXE = f'{MF_INPUT}/executable/mf6'

# HydroSHEDS-consistent min_dem / Z0_floodplain, produced by
# recompute_floodplain_surfaces.py (same source DEM as the VIC elevation)
SURFACES_V2 = (f'{VIC_ROOT}/01oc_natural/10mf_ss_rebuild/surfaces_v2/'
               'floodplain_surfaces_v2.nc')

# --- Grid constants ---------------------------------------------------------
CELL_DEG = 1.0 / 12.0            # 5 arcmin
M_PER_DEG = 111_000.0            # nominal meters per degree
DELR = CELL_DEG * M_PER_DEG      # uniform rectangular cell size (m)
DELC = CELL_DEG * M_PER_DEG

# --- Physical / empirical constants (documented) ----------------------------
MANNING_N = 0.045                # channel Manning roughness [-]
BED_RESISTANCE_DAYS = 1.0        # riverbed resistance [days] (PCR legacy)
LACEY_COEF = 4.8                 # width = 4.8 * sqrt(Qbank)  [m per (m3/s)^0.5]
RIVER_WIDTH_MIN = 0.5            # floor on channel width [m]
RIVER_WIDTH_RIV = 30.0           # width threshold for a true RIV cell [m]
DRAIN_WIDTH_MIN = 10.0           # floor width for drain-style entries [m]
SLOPE_MIN = 5.0e-5               # slope floor [-]; legacy dropped such cells,
                                 # we clamp instead so flat lowland rivers keep
                                 # a RIV entry (affected cells are reported)
COND_MAX = 1.0e8                 # conductance cap [m2/day]; larger -> skip
AQDEPTH_DEFAULT = 200.0          # fallback aquifer thickness [m]
TOP_LAYER_FRACTION = 0.1         # top layer = 10% of aquifer thickness
KD_MIN = 30.0                    # transmissivity floor [m2/day] (PCR legacy)
KH_MIN = 0.01                    # hydraulic conductivity floor [m/day]
KV_ANISOTROPY = 0.1              # k33 = 0.1 * kh (as in the 07 baseline)
SY_MIN, SY_MAX, SY_FLOOR = 0.01, 1.0, 0.11
KQ3_MIN, KQ3_MAX = 1.0e-4, 1.0
SEA_LEVEL = 0.0
CHD_RING_WIDTH = 2               # coastal CHD ring width in cells
CPR_RELIEF_MAX = 25.0            # max sub-cell relief (mean DEM - model top) [m]
                                 # for the exported capillary-rise validity mask:
                                 # in cells with deeper relief the water table sits
                                 # far below the VIC (cell-mean) land surface, so
                                 # capillary rise to the VIC soil column must be
                                 # suppressed in the coupling

DAYS_PER_YEAR = 365.0


def parse_args():
    p = argparse.ArgumentParser(description='Global MODFLOW 6 steady-state builder/runner')
    p.add_argument('--output-root', required=True,
                   help='Directory for the MODFLOW workspace and exported products')
    p.add_argument('--tag', default='global', help='Run tag used in file names')
    p.add_argument('--icelltype', type=int, default=0, choices=[0, 1],
                   help='0 = confined/linear (default, PCR legacy); '
                        '1 = unconfined TOP layer (bottom stays confined) with '
                        'Newton-Raphson formulation')
    p.add_argument('--aqdepth-cap', type=float, default=None,
                   help='Optional cap on aquifer thickness [m] (e.g. 500). '
                        'Reduces bottom-layer transmissivity in mountains and '
                        'thereby damps extreme artesian heads in steep valleys. '
                        'Off by default (legacy behavior).')
    p.add_argument('--surfaces', default='v2', choices=['legacy', 'v2'],
                   help='Source of min_dem and Z0_floodplain: "legacy" = '
                        'PCR-GLOBWB products (with the terrain-consistency '
                        'clamp), "v2" = HydroSHEDS-consistent surfaces from '
                        'recompute_floodplain_surfaces.py')
    p.add_argument('--top-source', default='dem', choices=['dem', 'floodplain'],
                   help='Model top elevation source. "dem" = cell-mean DEM '
                        '(legacy). "floodplain" = Z0_floodplain surface (falls '
                        'back to DEM where missing): aligns the aquifer top '
                        'with the drainage datum and removes the spurious '
                        'extreme +/- water table depths caused by sub-cell '
                        'relief in mountains.')
    p.add_argument('--dvclose', type=float, default=0.1,
                   help='IMS outer/inner head closure [m]')
    p.add_argument('--rclose', type=float, default=100.0,
                   help='IMS residual closure [m3/day], applied as strict')
    p.add_argument('--outer-max', type=int, default=300)
    p.add_argument('--inner-max', type=int, default=1000)
    p.add_argument('--subset', default=None,
                   help='latmin,latmax,lonmin,lonmax subwindow for smoke tests '
                        '(subset edges become no-flow; results are for QA only)')
    p.add_argument('--skip-run', action='store_true',
                   help='Build and write MODFLOW inputs, do not execute mf6')
    p.add_argument('--mf6-exe', default=MF6_EXE)
    return p.parse_args()


# ----------------------------------------------------------------------------
# Loading and validation
# ----------------------------------------------------------------------------

def _require(path, label):
    if not os.path.exists(path):
        sys.exit(f'ERROR: required input "{label}" not found: {path}\n'
                 'This workflow never falls back to historical datasets.')


def load_inputs(subset, surfaces='legacy'):
    """Load all inputs onto the VIC grid; verify alignment; optional subset."""
    static_inputs = dict(STATIC_INPUTS)
    if surfaces == 'v2':
        static_inputs['min_dem'] = (SURFACES_V2, 'min_dem')
        static_inputs['z0_floodplain'] = (SURFACES_V2, 'z0_floodplain')
    for path, label in [(RECHARGE_INPUT, 'RECHARGE_INPUT'),
                        (DISCHARGE_INPUT, 'DISCHARGE_INPUT'),
                        (BANKFULL_DISCHARGE_INPUT, 'BANKFULL_DISCHARGE_INPUT'),
                        (VIC_DOMAIN, 'VIC_DOMAIN')]:
        _require(path, label)
    for key, (path, _) in static_inputs.items():
        _require(path, key)

    dom = xr.open_dataset(VIC_DOMAIN)
    ref_lat, ref_lon = dom['lat'].values, dom['lon'].values

    def aligned(da, label):
        # tolerance: 1e-3 deg (~1% of a 5-arcmin cell); several inputs carry
        # float noise up to ~6e-5 deg from different regridding tools
        lat = da['lat'].values if 'lat' in da.coords else da['latitude'].values
        if lat.shape != ref_lat.shape or not np.allclose(lat, ref_lat, atol=1e-3):
            sys.exit(f'ERROR: {label} latitude axis does not match the VIC domain grid.')
        if 'latitude' in da.coords:
            da = da.rename({'latitude': 'lat', 'longitude': 'lon'})
        # snap to the reference coordinates so subsetting stays consistent
        return da.assign_coords(lat=ref_lat, lon=ref_lon)

    data = {
        'mask': dom['mask'],
        'area': dom['area'],
    }
    for key, (path, var) in static_inputs.items():
        data[key] = aligned(xr.open_dataset(path)[var], key)

    rch = xr.open_dataset(RECHARGE_INPUT)[RECHARGE_VAR]
    dis = xr.open_dataset(DISCHARGE_INPUT)[DISCHARGE_VAR]
    qbf = xr.open_dataset(BANKFULL_DISCHARGE_INPUT)[BANKFULL_VAR]
    for da, label in [(rch, 'recharge'), (dis, 'discharge'), (qbf, 'bankfull')]:
        aligned(da, label)
    data['recharge_mm_yr'] = rch.squeeze(drop=True)
    data['qmean'] = dis.squeeze(drop=True)
    data['qbank'] = qbf.squeeze(drop=True)

    if subset is not None:
        lat0, lat1, lon0, lon1 = [float(x) for x in subset.split(',')]
        for k in list(data):
            data[k] = data[k].sel(lat=slice(lat0, lat1), lon=slice(lon0, lon1))

    arrays = {k: v.values.astype(np.float64) for k, v in data.items()}
    arrays['lat'] = data['mask']['lat'].values
    arrays['lon'] = data['mask']['lon'].values

    shp = arrays['mask'].shape
    for k, v in arrays.items():
        if k in ('lat', 'lon'):
            continue
        if v.shape != shp:
            sys.exit(f'ERROR: {k} shape {v.shape} != domain shape {shp}')

    # Terrain consistency: Z0_floodplain and min_dem stem from the PCR-GLOBWB
    # DEM, the model surface from the VIC DEM. In steep terrain the two
    # sources disagree by up to ~2400 m, which pinned drain elevations far
    # ABOVE the land surface and produced the spurious extreme artesian heads
    # of the legacy runs. Clamp both to the cell's VIC DEM. (Long-term fix:
    # recompute both surfaces from the VIC/HydroSHEDS DEM.)
    dem = arrays['dem']
    for key in ('z0_floodplain', 'min_dem'):
        v = arrays[key]
        fixable = ~np.isnan(v) & ~np.isnan(dem)
        n = int(np.sum(fixable & (v > dem)))
        arrays[key] = np.where(fixable, np.minimum(v, dem), v)
        arrays[f'n_clamped_{key}'] = n
        print(f'terrain consistency: clamped {key} to VIC DEM in {n:,} cells',
              flush=True)
    return arrays


# ----------------------------------------------------------------------------
# Model construction
# ----------------------------------------------------------------------------

def build_ibound(mask):
    """ibound: 1 = active land, 2 = coastal CHD ring (ocean), 0 = inactive."""
    from scipy.ndimage import convolve
    land = (np.nan_to_num(mask) == 1)
    ibound = np.zeros(mask.shape, dtype=np.int32)
    ibound[land] = 1
    kernel = np.array([[1, 1, 1], [1, 0, 1], [1, 1, 1]])
    for _ in range(CHD_RING_WIDTH):
        neighbours = convolve((ibound > 0).astype(np.int32), kernel,
                              mode='constant', cval=0)
        ring = (ibound == 0) & (neighbours > 0)
        ibound[ring] = 2
    return ibound


def build_dis(mask, dem, aqdepth_raw, aqdepth_cap=None,
              top_source='dem', z0_floodplain=None):
    land = (np.nan_to_num(mask) == 1)
    aqdepth = np.where(np.isnan(aqdepth_raw) | (aqdepth_raw < 0),
                       AQDEPTH_DEFAULT, aqdepth_raw)
    if aqdepth_cap is not None:
        aqdepth = np.minimum(aqdepth, aqdepth_cap)
    if top_source == 'floodplain':
        surface = np.where(np.isnan(z0_floodplain), dem, z0_floodplain)
    else:
        surface = dem
    top = np.where(land, surface, 0.0)
    n_dem_missing = int(np.sum(land & np.isnan(top)))
    top = np.where(np.isnan(top), 0.0, top)
    bot1 = top - aqdepth * TOP_LAYER_FRACTION
    bot2 = top - aqdepth
    return top, [bot1, bot2], aqdepth, n_dem_missing


def build_npf(mask, aqdepth, ksat_log, ksat_l1_log, ksat_l2_log, sy_raw):
    """Layer conductivities and specific yield.

    Permeability [m2, log10] -> hydraulic conductivity [m/day]:
    K = rho*g/mu * 10**logk * 86400. Confining-layer permeabilities override
    the bulk value where defined (inherited l1/l2 assignment, see module doc).
    """
    land = (np.nan_to_num(mask) == 1)
    rho, mu, g = 1000.0, 0.001, 9.81
    to_K = lambda logk: rho * (10.0 ** logk) * (g / mu) * 86400.0

    k_bulk = to_K(ksat_log)
    k_conf_bot = to_K(ksat_l1_log)   # 'fine grained' in the legacy comments
    k_conf_top = to_K(ksat_l2_log)   # 'coarse grained' in the legacy comments
    k_top = np.where(~np.isnan(k_conf_top), k_conf_top, k_bulk)
    k_bot = np.where(~np.isnan(k_conf_bot), k_conf_bot, k_bulk)
    k_top = np.clip(k_top, KH_MIN, None)
    k_bot = np.clip(k_bot, KH_MIN, None)

    thick_top = aqdepth * TOP_LAYER_FRACTION
    thick_bot = aqdepth - thick_top
    # transmissivity floor, then back to K (PCR legacy stabilisation)
    k_top = np.maximum(KD_MIN, k_top * thick_top) / thick_top
    k_bot = np.maximum(KD_MIN, k_bot * thick_bot) / thick_bot
    k_top = np.where(np.isnan(k_top), 20.0, k_top)
    k_bot = np.where(np.isnan(k_bot), 20.0, k_bot)

    sy = np.where(land, sy_raw, np.nan)
    sy = np.clip(sy, SY_MIN, SY_MAX)
    sy = np.maximum(sy, SY_FLOOR)
    sy = np.where(np.isnan(sy), SY_FLOOR, sy)

    k_hor = [k_top, k_bot]
    k_ver = [k_top * KV_ANISOTROPY, k_bot * KV_ANISOTROPY]
    return k_hor, k_ver, sy


def build_rch(ibound, recharge_mm_yr, area):
    """RCH flux [m/day] rescaled by true area / rectangular cell area."""
    rch = np.where(np.isnan(recharge_mm_yr), 0.0, recharge_mm_yr)
    n_negative = int(np.sum(rch < 0))
    rch = np.clip(rch, 0.0, None)
    flux = (rch / 1000.0 / DAYS_PER_YEAR) * area / (DELR * DELC)
    flux = np.where(ibound == 1, flux, 0.0)
    spd = []
    nrow, ncol = flux.shape
    for i in range(nrow):
        for j in range(ncol):
            v = flux[i, j]
            if v > 0:
                spd.append([0, i, j, v])
    diag = {'n_negative_recharge_cells': n_negative,
            'n_rch_entries': len(spd),
            'total_rch_m3day': float(np.sum(flux * DELR * DELC))}
    return spd, flux, diag


def build_riv(ibound, qbank, qmean, riv_slope, min_dem, z0_floodplain, top, area):
    """RIV package: true river cells + drain-style entries (see module doc)."""
    land = ibound == 1
    qbank = np.where(np.isnan(qbank) | (qbank < 0), 0.0, qbank)
    qmean_c = np.where(np.isnan(qmean) | (qmean < 0), 0.0, qmean)

    width = np.maximum(LACEY_COEF * np.sqrt(qbank), RIVER_WIDTH_MIN)
    slope_valid = ~np.isnan(riv_slope)
    slope = np.where(slope_valid, np.maximum(riv_slope, SLOPE_MIN), np.nan)
    n_slope_floored = int(np.sum(land & slope_valid & (riv_slope < SLOPE_MIN)
                                 & (width >= RIVER_WIDTH_RIV)))

    min_dem2 = np.where(np.isnan(min_dem), np.nan, np.maximum(min_dem, 0.0))
    z0 = np.where(np.isnan(z0_floodplain), np.nan,
                  np.where(z0_floodplain < 0.0,
                           np.maximum(min_dem2, z0_floodplain), z0_floodplain))

    with np.errstate(invalid='ignore', divide='ignore'):
        depth_bkfl = ((MANNING_N * np.sqrt(qbank)) /
                      (LACEY_COEF * np.sqrt(slope))) ** 0.6
        depth_avg = ((MANNING_N * qmean_c) / (width * np.sqrt(slope))) ** 0.6
    depth_avg = np.where(np.isnan(depth_avg) | (depth_avg < 0.01), 0.0, depth_avg)

    bed = min_dem2 - depth_bkfl
    stage = bed + depth_avg

    # surface used by drain-style entries: floodplain for wide channels,
    # land surface otherwise
    head_ini = np.where(width > RIVER_WIDTH_RIV, np.where(np.isnan(z0), top, z0), top)

    is_river = land & (width >= RIVER_WIDTH_RIV) & slope_valid & (qbank > 0) \
        & ~np.isnan(bed) & ~np.isnan(stage)
    cond_river = width * np.sqrt(2.0 * area) / BED_RESISTANCE_DAYS
    cond_drain = np.maximum(DRAIN_WIDTH_MIN, width) * np.sqrt(2.0 * area) \
        / BED_RESISTANCE_DAYS

    stage_out = np.where(is_river, stage, head_ini)
    bed_out = np.where(is_river, bed, head_ini)
    cond_out = np.where(is_river, cond_river, cond_drain)
    stage_out = np.where(land, stage_out, np.nan)
    bed_out = np.where(land, bed_out, np.nan)
    cond_out = np.where(land, cond_out, np.nan)

    spd = []
    n_skipped_cond = 0
    nrow, ncol = stage_out.shape
    for i in range(nrow):
        for j in range(ncol):
            s, b, c = stage_out[i, j], bed_out[i, j], cond_out[i, j]
            if np.isnan(s) or np.isnan(b) or np.isnan(c) or c <= 0:
                continue
            if c > COND_MAX:
                n_skipped_cond += 1
                continue
            if s < b:  # cannot happen by construction; guard anyway
                raise AssertionError(f'stage < bed at ({i},{j})')
            spd.append([0, i, j, s, c, b])

    arrays = {'riv_width': width, 'riv_depth_bkfl': depth_bkfl,
              'riv_bed': bed_out, 'riv_stage': stage_out,
              'riv_cond': cond_out, 'riv_is_river': is_river.astype(np.int8)}
    diag = {'n_riv_entries': len(spd),
            'n_true_river_cells': int(is_river.sum()),
            'n_drain_style_cells': len(spd) - int(is_river.sum()) + n_skipped_cond,
            'n_slope_floored_large_rivers': n_slope_floored,
            'n_skipped_cond_cap': n_skipped_cond}
    return spd, arrays, diag


def build_drn(ibound, z0_floodplain, kq3, sy, area):
    """DRN: elevation = floodplain surface, conductance = KQ3*Sy*A.

    The historical subcatchment-minimum (BASE_S3) computation is dead code
    (it always reduces to Z0_floodplain) and is intentionally not reproduced.
    """
    land = ibound == 1
    elev = np.where(land, z0_floodplain, np.nan)
    cond = np.clip(kq3, KQ3_MIN, KQ3_MAX) * sy * area
    cond = np.where(land & ~np.isnan(elev), cond, 0.0)
    spd = []
    nrow, ncol = elev.shape
    for i in range(nrow):
        for j in range(ncol):
            c = cond[i, j]
            if np.isnan(c) or c <= 0:
                continue
            spd.append([0, i, j, elev[i, j], c])
    arrays = {'drn_elev': elev, 'drn_cond': np.where(cond > 0, cond, np.nan)}
    return spd, arrays, {'n_drn_entries': len(spd)}


def build_chd(ibound):
    spd = []
    nrow, ncol = ibound.shape
    for lay in (0, 1):
        for i in range(nrow):
            for j in range(ncol):
                if ibound[i, j] == 2:
                    spd.append([lay, i, j, SEA_LEVEL])
    return spd


def build_simulation(args, workspace, top, botm, ibound, k_hor, k_ver,
                     rch_spd, riv_spd, drn_spd, chd_spd):
    import flopy
    name = f'mf6_ss_{args.tag}'
    nrow, ncol = top.shape
    sim = flopy.mf6.MFSimulation(sim_name=name, version='mf6', sim_ws=workspace,
                                 exe_name=args.mf6_exe, continue_=False,
                                 nocheck=True)
    flopy.mf6.ModflowTdis(sim, time_units='DAYS', nper=1, perioddata=[(1.0, 1, 1.0)])
    flopy.mf6.ModflowIms(sim, complexity='COMPLEX', print_option='SUMMARY',
                         outer_dvclose=args.dvclose, inner_dvclose=args.dvclose,
                         under_relaxation='simple', under_relaxation_gamma=0.9,
                         relaxation_factor=0, linear_acceleration='bicgstab',
                         outer_maximum=args.outer_max, inner_maximum=args.inner_max,
                         rcloserecord=f'{args.rclose} strict')
    # Unconfined test: top layer convertible, bottom layer stays confined;
    # Newton-Raphson is required for a global unconfined model to converge.
    newton = 'NEWTON UNDER_RELAXATION' if args.icelltype == 1 else None
    icelltype = [1, 0] if args.icelltype == 1 else [0, 0]
    gwf = flopy.mf6.ModflowGwf(sim, modelname=name, model_nam_file=f'{name}.nam',
                               newtonoptions=newton, save_flows=True)
    flopy.mf6.ModflowGwfdis(gwf, nogrb=True, length_units='METERS',
                            nlay=2, nrow=nrow, ncol=ncol,
                            idomain=[ibound, ibound],
                            delr=DELR, delc=DELC, top=top, botm=botm)
    flopy.mf6.ModflowGwfnpf(gwf, save_flows=True, icelltype=icelltype,
                            k=k_hor, k33=k_ver)
    # No STO package: with a single stress period this yields a true
    # steady-state solution in MODFLOW 6.
    flopy.mf6.ModflowGwfic(gwf, strt=[top, top])
    flopy.mf6.ModflowGwfchd(gwf, save_flows=True, stress_period_data=chd_spd)
    flopy.mf6.ModflowGwfrch(gwf, save_flows=True, stress_period_data=rch_spd)
    flopy.mf6.ModflowGwfriv(gwf, save_flows=True, stress_period_data=riv_spd)
    flopy.mf6.ModflowGwfdrn(gwf, save_flows=True, stress_period_data=drn_spd)
    flopy.mf6.ModflowGwfoc(gwf, saverecord=[('HEAD', 'ALL'), ('BUDGET', 'ALL')],
                           head_filerecord=[f'{name}.hds'],
                           budget_filerecord=[f'{name}.cbb'])
    return sim, name


# ----------------------------------------------------------------------------
# Post-processing
# ----------------------------------------------------------------------------

def _budget_to_grid(cbb, text, nrow, ncol):
    """Sum a budget term onto the 2D grid (all layers), m3/day."""
    grid = np.zeros((nrow, ncol))
    for rec in cbb.get_data(text=text):
        nodes = np.asarray(rec['node'], dtype=np.int64) - 1  # 1-based -> 0-based
        q = np.asarray(rec['q'], dtype=np.float64)
        rem = nodes % (nrow * ncol)
        rows, cols = rem // ncol, rem % ncol
        np.add.at(grid, (rows, cols), q)
    return grid


def _write_nc(path, lat, lon, variables, description):
    ds = xr.Dataset(
        {name: (('lat', 'lon'), arr.astype(np.float32)) for name, arr in variables.items()},
        coords={'lat': lat, 'lon': lon})
    ds.attrs['description'] = description
    ds.attrs['created'] = datetime.now(timezone.utc).isoformat()
    ds.attrs['created_by'] = os.path.basename(__file__)
    enc = {v: {'zlib': True, 'complevel': 4} for v in ds.data_vars}
    ds.to_netcdf(path, encoding=enc)


def postprocess(args, workspace, name, arrays, ibound, top, diag, out_dir):
    import flopy.utils.binaryfile as bf
    lat, lon = arrays['lat'], arrays['lon']
    nrow, ncol = top.shape
    land_nan = np.where(ibound == 1, 1.0, np.nan)

    hds = bf.HeadFile(os.path.join(workspace, f'{name}.hds'))
    head = hds.get_data(kstpkper=(0, 0))
    gwl1 = head[0] * land_nan
    gwl2 = head[1] * land_nan
    # Two water-table-depth definitions:
    #   wtd            : below the MODEL TOP (drainage datum when
    #                    --top-source floodplain)
    #   wtd_landsurface: below the cell-mean DEM, i.e. the VIC land surface --
    #                    this is the depth relevant for capillary-rise coupling
    wtd = top * land_nan - gwl1
    dem_mean = arrays['dem']
    wtd_landsurface = dem_mean * land_nan - gwl1
    subcell_relief = (dem_mean - top) * land_nan
    cpr_valid = np.where(np.isnan(land_nan), np.nan,
                         (subcell_relief <= CPR_RELIEF_MAX).astype(np.float64))

    cbb = bf.CellBudgetFile(os.path.join(workspace, f'{name}.cbb'), precision='double')
    riv_q = _budget_to_grid(cbb, 'RIV', nrow, ncol)
    drn_q = _budget_to_grid(cbb, 'DRN', nrow, ncol)
    rch_q = _budget_to_grid(cbb, 'RCH', nrow, ncol)
    chd_q = _budget_to_grid(cbb, 'CHD', nrow, ncol)

    # MODFLOW sign convention: positive = into the aquifer.
    budget = {
        'RCH_in': float(rch_q.sum()),
        'RIV_leakage_in': float(riv_q[riv_q > 0].sum()),
        'RIV_baseflow_out': float(riv_q[riv_q < 0].sum()),
        'DRN_out': float(drn_q.sum()),
        'CHD_in': float(chd_q[chd_q > 0].sum()),
        'CHD_out': float(chd_q[chd_q < 0].sum()),
    }
    total_in = budget['RCH_in'] + budget['RIV_leakage_in'] + budget['CHD_in']
    total_out = -(budget['RIV_baseflow_out'] + budget['DRN_out'] + budget['CHD_out'])
    budget['total_in_m3day'] = total_in
    budget['total_out_m3day'] = total_out
    budget['discrepancy_pct'] = 100.0 * (total_in - total_out) / max(total_in, 1e-30)

    # Combined groundwater contribution to surface drainage, positive = to river
    area = arrays['area']
    baseflow_m3day = -(riv_q + drn_q)
    baseflow_mmday = baseflow_m3day / area * 1000.0

    _write_nc(os.path.join(out_dir, f'mf_ss_{args.tag}_gwl.nc'), lat, lon,
              {'gwl_l1': gwl1, 'gwl_l2': gwl2},
              'Steady-state groundwater head (m), layers 1 (top) and 2 (bottom)')
    _write_nc(os.path.join(out_dir, f'mf_ss_{args.tag}_wtd.nc'), lat, lon,
              {'wtd': wtd, 'wtd_landsurface': wtd_landsurface,
               'subcell_relief': subcell_relief, 'cpr_valid': cpr_valid},
              'Steady-state water table depth (m): "wtd" below the model top '
              f'(top source: {args.top_source}); "wtd_landsurface" below the '
              'cell-mean DEM (VIC land surface, use for capillary-rise '
              'coupling); "subcell_relief" = mean DEM - model top; '
              f'"cpr_valid" = 1 where relief <= {CPR_RELIEF_MAX} m (capillary '
              'rise allowed), 0 where it must be suppressed')
    _write_nc(os.path.join(out_dir, f'mf_ss_{args.tag}_baseflow.nc'), lat, lon,
              {'baseflow_mmday': baseflow_mmday * land_nan,
               'riv_exchange_m3day': riv_q * land_nan,
               'drn_flux_m3day': drn_q * land_nan},
              'Steady-state groundwater discharge; baseflow = -(RIV+DRN), '
              'positive = groundwater to surface drainage')
    _write_nc(os.path.join(out_dir, f'mf_ss_{args.tag}_riv_drn_params.nc'), lat, lon,
              {k: v.astype(np.float64) for k, v in arrays['riv_arrays'].items()} |
              arrays['drn_arrays'],
              'Static RIV/DRN parameters: width, bankfull depth, bed, stage, '
              'conductances, drain elevation')

    report = {
        'run': vars(args) | {'mf6_exe': args.mf6_exe},
        'created_utc': datetime.now(timezone.utc).isoformat(),
        'inputs': {
            'RECHARGE_INPUT': RECHARGE_INPUT, 'RECHARGE_VAR': RECHARGE_VAR,
            'DISCHARGE_INPUT': DISCHARGE_INPUT, 'DISCHARGE_VAR': DISCHARGE_VAR,
            'BANKFULL_DISCHARGE_INPUT': BANKFULL_DISCHARGE_INPUT,
            'VIC_DOMAIN': VIC_DOMAIN,
        },
        'domain': diag['domain'],
        'packages': {k: diag[k] for k in ('rch', 'riv', 'drn', 'chd')},
        'budget_m3day': budget,
        'heads': {
            'wtd_min_m': float(np.nanmin(wtd)),
            'wtd_max_m': float(np.nanmax(wtd)),
            'wtd_mean_m': float(np.nanmean(wtd)),
            'n_head_above_surface': int(np.nansum(wtd < 0)),
            'n_wtd_below_-100m': int(np.nansum(wtd < -100)),
            'wtd_landsurface_mean_m': float(np.nanmean(wtd_landsurface)),
            'n_cpr_valid': int(np.nansum(cpr_valid == 1)),
            'n_cpr_suppressed': int(np.nansum(cpr_valid == 0)),
        },
    }
    with open(os.path.join(out_dir, f'mf_ss_{args.tag}_report.json'), 'w') as f:
        json.dump(report, f, indent=2, default=str)
    print(json.dumps(report['budget_m3day'], indent=2))
    print(f'outputs written to {out_dir}')
    return report


# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------

def main():
    args = parse_args()
    out_dir = os.path.abspath(args.output_root)
    workspace = os.path.join(out_dir, f'workspace_{args.tag}')
    os.makedirs(workspace, exist_ok=True)

    print('loading inputs ...', flush=True)
    arrays = load_inputs(args.subset, surfaces=args.surfaces)
    mask = arrays['mask']

    ibound = build_ibound(mask)
    n_land = int((ibound == 1).sum())
    n_chd = int((ibound == 2).sum())
    print(f'active land cells: {n_land:,}   CHD ring cells: {n_chd:,}', flush=True)

    top, botm, aqdepth, n_dem_missing = build_dis(mask, arrays['dem'],
                                                  arrays['aqdepth'],
                                                  aqdepth_cap=args.aqdepth_cap,
                                                  top_source=args.top_source,
                                                  z0_floodplain=arrays['z0_floodplain'])
    k_hor, k_ver, sy = build_npf(mask, aqdepth, arrays['ksat_log'],
                                 arrays['ksat_l1_log'], arrays['ksat_l2_log'],
                                 arrays['sy'])

    rch_spd, rch_flux, rch_diag = build_rch(ibound, arrays['recharge_mm_yr'],
                                            arrays['area'])
    riv_spd, riv_arrays, riv_diag = build_riv(ibound, arrays['qbank'],
                                              arrays['qmean'], arrays['riv_slope'],
                                              arrays['min_dem'],
                                              arrays['z0_floodplain'], top,
                                              arrays['area'])
    drn_spd, drn_arrays, drn_diag = build_drn(ibound, arrays['z0_floodplain'],
                                              arrays['kq3'], sy, arrays['area'])
    chd_spd = build_chd(ibound)
    print(f"RCH {rch_diag['n_rch_entries']:,} | RIV {riv_diag['n_riv_entries']:,} "
          f"(true rivers {riv_diag['n_true_river_cells']:,}) | "
          f"DRN {drn_diag['n_drn_entries']:,} | CHD {len(chd_spd):,}", flush=True)

    diag = {
        'domain': {'n_active_land': n_land, 'n_chd_ring': n_chd,
                   'n_dem_missing_on_land': n_dem_missing,
                   'n_clamped_z0_floodplain': arrays['n_clamped_z0_floodplain'],
                   'n_clamped_min_dem': arrays['n_clamped_min_dem'],
                   'grid_shape': list(mask.shape)},
        'rch': rch_diag, 'riv': riv_diag, 'drn': drn_diag,
        'chd': {'n_chd_entries': len(chd_spd)},
    }

    sim, name = build_simulation(args, workspace, top, botm, ibound,
                                 k_hor, k_ver, rch_spd, riv_spd, drn_spd, chd_spd)
    print('writing simulation ...', flush=True)
    sim.write_simulation()

    if args.skip_run:
        with open(os.path.join(out_dir, f'mf_ss_{args.tag}_build_diag.json'), 'w') as f:
            json.dump(diag, f, indent=2)
        print('--skip-run: inputs written, mf6 not executed.')
        return

    print('running mf6 ...', flush=True)
    success, _ = sim.run_simulation()
    if not success:
        sys.exit('ERROR: MODFLOW 6 did not converge / terminate normally. '
                 'See the listing file in the workspace.')

    arrays['riv_arrays'] = riv_arrays
    arrays['drn_arrays'] = drn_arrays
    postprocess(args, workspace, name, arrays, ibound, top, diag, out_dir)


if __name__ == '__main__':
    main()
