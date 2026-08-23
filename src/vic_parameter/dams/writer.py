"""Write and audit the ``dam_class``-indexed NetCDF the VIC ``DAMS`` plugin reads.

Plugin contract, from ``vic_global/01oc_natural/02vic_src/plugins/dams``:

===================  ========================  ==========================  ====================================================
variable             dimensions                read by                     constraint
===================  ========================  ==========================  ====================================================
``dam_class``        --                        ``dam_start.c``             ``NDAMTYPES``: one index per dam.  10 000 dams means
                                                                           a ``dam_class`` of length 10 000.
``id_map``           ``(lat, lon)`` int        ``dam_alloc_free.c``        scattered over domain-active cells; unique there
``id``               ``(dam_class)`` int       ``dam_alloc_free.c``        matched against ``id_map``; no match silently
                                                                           drops the dam
``type``             ``(dam_class)`` int       ``dam_init.c``              0 local, 1 global; anything else is ``log_err``
``year``             ``(dam_class)`` int       ``dam_init.c``              stored into an **unsigned short**; the dam activates
                                                                           when ``sim_year >= year``
``capacity``         ``(dam_class)`` double    ``dam_init.c``              hm3
``inflow_fraction``  ``(dam_class)`` double    ``dam_init.c``              share of discharge (global) or runoff (local) taken
``Nservice``         ``(dam_class)`` int       ``dam_alloc_free.c``        the service array is ``malloc``ed at this length
``service``          ``(dam_class,lat,lon)``   ``dam_init.c``              at each serviced cell, the **dam's** cell id
``service_fraction`` ``(dam_class,lat,lon)``   ``dam_init.c``              demand weight per serviced cell
===================  ========================  ==========================  ====================================================

``lat``/``lon`` must match the domain file within 0.01 degrees
(``check_domain_info.c``).

Two consequences drive this module:

**Never write ``year = -1``.**  ``dam_con_struct.year`` is an ``unsigned short``
(``dams.h``), so -1 becomes 65535 and ``dmy.year >= dam_con->year`` never holds:
the dam is loaded, occupies a ``dam_class`` slot, and never operates.  Records
with no usable GDW year get :data:`DEFAULT_BUILD_YEAR` instead.

**Write only each dam's bounding box.**  The 3D variables are
``dam_class x 1680 x 4320``; materialising every slice in full costs ~29 MB per
dam per variable.  A service network is a river corridor, so writing just its
bounding box leaves the remaining chunks unallocated -- they read back as
``_FillValue``, which is exactly what the plugin expects.  This is what makes an
8 000-dam file 6 MB rather than 668 MB.
"""

from __future__ import annotations

import numpy as np
from netCDF4 import Dataset

#: Written when GDW has no usable construction year.  0 means "active from the
#: first simulated year", the right assumption for a reservoir that exists in
#: the GDW snapshot but carries no date.  Never use a negative sentinel.
DEFAULT_BUILD_YEAR = 0

#: ``unsigned short`` range, the type the plugin stores ``year`` in.
YEAR_LIMITS = (0, 65535)

#: lat/lon chunk size of the 3D variables.  Small enough that a service corridor
#: touches few chunks, large enough to keep the chunk count sane.
CHUNK = 128

DAM_TYPE_LOCAL = 0
DAM_TYPE_GLOBAL = 1


def clamp_years(years: np.ndarray, default: int = DEFAULT_BUILD_YEAR) -> np.ndarray:
    """Make a year array safe for the plugin's ``unsigned short`` storage."""
    low, high = YEAR_LIMITS
    out = np.where(np.isfinite(years), years, default)
    return np.clip(out, low, high).astype(np.int32)


class DamParameterWriter:
    """Incremental writer for one dam parameter file.

    Used as a context manager; call :meth:`write_dam` once per ``dam_class``
    index in order, then let the context close the file.
    """

    def __init__(self, path, lat, lon, id_map, n_dam, *, complevel=4, chunk=CHUNK):
        self.path = str(path)
        self.n_dam = int(n_dam)
        self.n_service = np.zeros(self.n_dam, dtype=np.int32)
        self.bbox_cells = 0

        ny, nx = id_map.shape
        self._nc = Dataset(self.path, "w", format="NETCDF4")
        self._nc.createDimension("lon", nx)
        self._nc.createDimension("lat", ny)
        self._nc.createDimension("dam_class", self.n_dam)
        self._nc.createVariable("lon", "f8", ("lon",))[:] = lon
        self._nc.createVariable("lat", "f8", ("lat",))[:] = lat

        kwargs = {"zlib": True, "complevel": complevel}
        id_var = self._nc.createVariable("id_map", "i4", ("lat", "lon"), fill_value=-1, **kwargs)
        id_var[:, :] = id_map
        id_var.long_name = "routing cell id; -1 outside the active domain"

        self._id = self._nc.createVariable("id", "i4", ("dam_class",), **kwargs)
        self._type = self._nc.createVariable("type", "i4", ("dam_class",), **kwargs)
        self._year = self._nc.createVariable("year", "i4", ("dam_class",), **kwargs)
        self._capacity = self._nc.createVariable("capacity", "f8", ("dam_class",), **kwargs)
        self._inflow = self._nc.createVariable("inflow_fraction", "f8", ("dam_class",), **kwargs)
        self._nserv = self._nc.createVariable("Nservice", "i4", ("dam_class",), **kwargs)

        shape = (1, min(ny, chunk), min(nx, chunk))
        self._service = self._nc.createVariable(
            "service", "i4", ("dam_class", "lat", "lon"),
            fill_value=-1, chunksizes=shape, **kwargs,
        )
        self._fraction = self._nc.createVariable(
            "service_fraction", "f8", ("dam_class", "lat", "lon"),
            fill_value=np.nan, chunksizes=shape, **kwargs,
        )

        self._type.long_name = "0 = local (sub-grid runoff), 1 = global (routed discharge)"
        self._year.long_name = "construction year; the dam is active once simulation year >= year"
        self._capacity.units = "hm3"
        self._inflow.long_name = "fraction of cell discharge or runoff captured by the dam"
        self._service.long_name = "dam cell id, repeated over every cell serviced by this dam"
        self._fraction.long_name = "demand weight of each serviced cell"

    def __enter__(self) -> "DamParameterWriter":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def write_dam(self, index, *, dam_id, dam_type, year, capacity, inflow_fraction, network):
        """Write one ``dam_class`` slice.

        Only the bounding box of ``network`` is written; every other chunk of
        this slice stays unallocated and reads back as ``_FillValue``.
        """
        self._id[index] = int(dam_id)
        self._type[index] = int(dam_type)
        self._year[index] = int(year)
        self._capacity[index] = float(capacity)
        self._inflow[index] = float(inflow_fraction)
        self._nserv[index] = len(network)
        self.n_service[index] = len(network)

        row0, row1 = int(network.rows.min()), int(network.rows.max()) + 1
        col0, col1 = int(network.cols.min()), int(network.cols.max()) + 1
        service = np.full((row1 - row0, col1 - col0), -1, dtype=np.int32)
        fraction = np.full((row1 - row0, col1 - col0), np.nan, dtype=np.float64)
        service[network.rows - row0, network.cols - col0] = int(dam_id)
        fraction[network.rows - row0, network.cols - col0] = network.fractions
        self._service[index, row0:row1, col0:col1] = service
        self._fraction[index, row0:row1, col0:col1] = fraction
        self.bbox_cells += service.size

    def set_attributes(self, **attributes) -> None:
        for key, value in attributes.items():
            self._nc.setncattr(key, value)

    def close(self) -> None:
        if self._nc is not None:
            self._nc.close()
            self._nc = None
