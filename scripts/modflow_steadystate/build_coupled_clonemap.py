#!/usr/bin/env python
"""Re-encode the coupled plugin's clone map as a GeoTIFF.

`config_module` opens the clone map with GDAL and uses exactly two numbers from
it, the pixel sizes:

    delrow = clonemap.GetGeoTransform()[1] * 111 * 1000
    delcol = abs(clonemap.GetGeoTransform()[5]) * 111 * 1000

The map ships as NetCDF, and a GDAL build without the HDF5 driver plugin
returns None for it -- which is what the Snellius environment does:

    ERROR 4: ... not recognized as being in a supported file format. It could
    have been recognized by driver HDF5, but plugin gdal_HDF5.so is not
    available in your installation.
    AttributeError: 'NoneType' object has no attribute 'GetGeoTransform'

Rather than install a GDAL plugin into a shared environment or edit the plugin,
this writes the same geo-referencing as a one-band GeoTIFF, which every GDAL
build reads. The geotransform is COPIED from the source, not recomputed from
the grid: the stored pixel size is 0.08333333097803673 rather than 1/12, and
recomputing it would move delrow by 3e-5 m for no reason.

The raster values are irrelevant -- nothing reads them -- so the band is a
constant.

Usage example:
    python build_coupled_clonemap.py \
        --source /path/static/global/Clone_05min_oc.nc \
        --output /path/static/global/Clone_05min_oc.tif
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
from osgeo import gdal


def parse_args():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--source', required=True, help='The NetCDF clone map to re-encode')
    p.add_argument('--output', required=True, help='GeoTIFF to write')
    p.add_argument('--report', default=None)
    p.add_argument('--overwrite', action='store_true')
    return p.parse_args()


def main():
    args = parse_args()
    if os.path.exists(args.output) and not args.overwrite:
        sys.exit('ERROR: %s exists (use --overwrite).' % args.output)

    gdal.UseExceptions()
    src = gdal.Open(args.source)
    if src is None:
        sys.exit('ERROR: GDAL cannot open %s here either.' % args.source)
    gt = src.GetGeoTransform()
    nx, ny = src.RasterXSize, src.RasterYSize
    proj = src.GetProjection()

    drv = gdal.GetDriverByName('GTiff')
    dst = drv.Create(args.output, nx, ny, 1, gdal.GDT_Byte,
                     options=['COMPRESS=DEFLATE', 'ZLEVEL=6', 'TILED=YES'])
    dst.SetGeoTransform(gt)
    if proj:
        dst.SetProjection(proj)
    dst.GetRasterBand(1).WriteArray(np.ones((ny, nx), dtype=np.uint8))
    dst.FlushCache()
    dst = None
    print('written ->', args.output, flush=True)

    back = gdal.Open(args.output)
    if back is None:
        sys.exit('ERROR: the GeoTIFF just written cannot be reopened.')
    gt2 = back.GetGeoTransform()
    qa = {
        'created': datetime.now(timezone.utc).isoformat(),
        'created_by': os.path.basename(__file__),
        'source': args.source, 'output': args.output,
        'why': ('GDAL without the HDF5 plugin returns None for the NetCDF clone map; '
                'only the pixel sizes are ever read from it'),
        'source_geotransform': list(gt), 'output_geotransform': list(gt2),
        'raster_size': [nx, ny], 'output_raster_size': [back.RasterXSize, back.RasterYSize],
        'delrow_m_source': gt[1] * 111 * 1000,
        'delrow_m_output': gt2[1] * 111 * 1000,
        'delcol_m_source': abs(gt[5]) * 111 * 1000,
        'delcol_m_output': abs(gt2[5]) * 111 * 1000,
    }
    qa['geotransform_identical'] = bool(gt == gt2)
    qa['size_identical'] = bool([nx, ny] == [back.RasterXSize, back.RasterYSize])
    qa['all_checks_passed'] = bool(qa['geotransform_identical'] and qa['size_identical'])
    print(json.dumps(qa, indent=2), flush=True)
    report = args.report or (args.output + '.qa.json')
    with open(report, 'w') as f:
        json.dump(qa, f, indent=2)
    print('QA ->', report, flush=True)
    if not qa['all_checks_passed']:
        sys.exit('ERROR: verification failed.')
    print('all checks passed', flush=True)


if __name__ == '__main__':
    main()
