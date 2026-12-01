"""A BSE's excitons without their eigenvectors: read in place on the cluster.

yambo's `ndb.BS_diago_Q<n>` holds the excitons' energies and strengths (the
residuals), a few kB to a few hundred kB, and, written with WRbsWF for
Visual Excitons' real-space views, their eigenvectors: N² complex numbers,
hundreds of MB on 10×10×10 and GB beyond. Results, Studies and Spectra
read only the first. The file is netCDF-4 (HDF5) with each variable in one
piece, so those can be read by byte ranges: h5py opens the file through a
stand-in that holds only the 64 KB blocks fetched so far; a read of a
block not there stops it, the blocks are fetched, and it tries again. A
few passes bring the file's index and the variables wanted, a fraction of
a MB, and they are written to a small netCDF file of their own beside
where the database would go (`excitons_Q1.vwf.nc`): not named like
yambo's, so that Visual Excitons is never given it for the real thing.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

import numpy as np

BLOCK = 1 << 16
AHEAD = 3                            # blocks fetched after a missing one (fewer passes)
MAX_PASSES = 400
# What Results, Studies and Spectra read from a BSE database
WANTED = ("BS_Energies", "BS_left_Residuals", "BS_right_Residuals", "Bands")
# Over this, a BSE database is read in part by default (Results, not Visual Excitons)
LIGHT_OVER = 16 << 20
LIGHT_ESTIMATE = 1 << 20             # what reading one in part takes, for the totals shown


class LightError(RuntimeError):
    """The database could not be read in part."""


def light_name(name: str) -> str:
    """ndb.BS_diago_Q1 → excitons_Q1.vwf.nc"""
    m = re.match(r"ndb\.BS_diago_Q(\d+)$", name)
    if not m:
        raise LightError(f"{name} is not a BSE database")
    return f"excitons_Q{m.group(1)}.vwf.nc"


def is_light(name: str) -> bool:
    return re.fullmatch(r"excitons_Q\d+\.vwf\.nc", name) is not None


class _Sparse(io.RawIOBase):
    """A file of `size` bytes of which only some blocks are here; reading
    one that is not notes it in `missing` and fails."""

    def __init__(self, size: int, blocks: dict):
        self.size, self.blocks, self.pos, self.missing = size, blocks, 0, set()

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        self.pos = {io.SEEK_SET: 0, io.SEEK_CUR: self.pos, io.SEEK_END: self.size}[whence] + offset
        return self.pos

    def readinto(self, buffer):
        end = min(self.pos + len(buffer), self.size)
        if end <= self.pos:
            return 0
        need = range(self.pos // BLOCK, (end - 1) // BLOCK + 1)
        absent = [b for b in need if b not in self.blocks]
        if absent:
            self.missing.update(absent)
            raise OSError("not fetched yet")
        data = b"".join(self.blocks[b] for b in need)
        start = self.pos - need[0] * BLOCK
        n = end - self.pos
        buffer[:n] = data[start:start + n]
        self.pos = end
        return n


def read_wanted(size: int, blocks: dict) -> tuple[dict | None, set]:
    """The wanted variables if the blocks hold them, else the blocks missing."""
    import h5py
    f = _Sparse(size, blocks)
    try:
        with h5py.File(f, "r") as h:
            return {k: np.asarray(h[k][()]) for k in WANTED if k in h}, set()
    except Exception:                                   # noqa: BLE001 - h5py wraps the stand-in's failure
        if not f.missing:
            raise
        return None, f.missing


async def read_remote(transport, remote: str, size: int, progress=None) -> tuple[dict, int]:
    """The wanted variables of a BSE database on the cluster, and the bytes fetched."""
    blocks: dict[int, bytes] = {}
    last = (size - 1) // BLOCK
    for _ in range(MAX_PASSES):
        try:
            data, missing = read_wanted(size, blocks)
        except Exception as e:                          # noqa: BLE001 - not HDF5, or damaged
            raise LightError(f"{remote}: not readable in part ({e})") from None
        if data is not None:
            if "BS_Energies" not in data:
                raise LightError(f"{remote}: no BS_Energies in it")
            return data, sum(len(b) for b in blocks.values())
        wanted = sorted({b + i for b in missing for i in range(AHEAD + 1) if b + i <= last} - set(blocks))
        for b in wanted:
            blocks[b] = await transport.read_range(remote, b * BLOCK, min(BLOCK, size - b * BLOCK))
            if progress:
                progress(len(blocks[b]))
    raise LightError(f"{remote}: still incomplete after {MAX_PASSES} passes")


def write_light(path, data: dict):
    """The variables as a small netCDF file, under yambo's names."""
    import netCDF4
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with netCDF4.Dataset(tmp, "w") as ds:
        for name, values in data.items():
            values = np.asarray(values)
            dims = []
            for i, n in enumerate(values.shape):
                dim = f"{name}_{i}"
                ds.createDimension(dim, n)
                dims.append(dim)
            ds.createVariable(name, values.dtype, tuple(dims))[:] = values
        ds.setncattr("vwf_note", "the excitons' energies and residuals of yambo's ndb.BS_diago_Q*, "
                                 "read in part by Visual Workflows (no eigenvectors)")
    tmp.replace(path)
