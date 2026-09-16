# Invalidated candidate v1

Candidate v1 must not be used. The source Pelletier GeoTIFF declares nodata as
`-1`, but its unsigned byte payload exposes nodata as `255` through rasterio.
The first builder passed the declared value directly to GDAL, so 255 leaked
into `pelletier_material_depth_m`. This was detected from the build statistics
before the global audit completed. Audit job `42641858` and smoke job
`42641859` were cancelled. Candidate v2 decodes both `-1` and `255` as nodata
and fails closed unless the finite Pelletier range remains within 0--50 m.
After correct decoding, candidate v2 also records bounded coastal gap filling:
nearest Pelletier donors are limited to 0.5 degree and cells without a bounded
donor receive a flagged, non-restricting 3 m material constraint.
