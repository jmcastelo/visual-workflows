"""A BSE database's excitons read in place, without their eigenvectors
(core/bse_light.py), and Get results, Results and Spectra using them."""

import asyncio
import os

import netCDF4
import numpy as np
import pytest

from test_results import CONDUCTION, VALENCE, chain, outputs, write_save
from visual_workflows.core.bse_light import LIGHT_OVER, LightError, light_name, read_remote
from visual_workflows.core.results import bse_databases, project_results
from visual_workflows.core.spectra import bse_steps, step_spectrum
from visual_workflows.core.transfer import RemoteFile, choose, fetch, plan
from visual_workflows.core.transport import LocalTransport

HARTREE_EV = 27.211386245988


def write_diago(path, n=900, eigenvectors=True):
    """An ndb.BS_diago_Q1 as yambo writes it (netCDF-4, each variable in one
    piece), its eigenvectors n × n complex (6.5 MB for 900)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1)
    energies = np.sort(rng.uniform(2.9, 6.0, n)) / HARTREE_EV
    residuals = rng.uniform(0, 1, (n, 2))
    with netCDF4.Dataset(path, "w") as ds:
        ds.createDimension("n", n)
        ds.createDimension("c", 2)
        ds.createDimension("two", 2)
        ds.createVariable("Bands", "i4", ("two",))[:] = [2, 7]
        ds.createVariable("BS_Energies", "f4", ("n", "c"))[:] = np.stack([energies, 0 * energies], 1)
        ds.createVariable("BS_left_Residuals", "f4", ("n", "c"))[:] = residuals
        ds.createVariable("BS_right_Residuals", "f4", ("n", "c"))[:] = residuals
        if eigenvectors:
            ds.createVariable("BS_EIGENSTATES", "f4", ("n", "n", "c"))[:] = rng.uniform(0, 1, (n, n, 2))
    return np.asarray(energies, np.float32)


def test_the_excitons_read_by_byte_ranges(tmp_path):
    db = tmp_path / "bse" / "ndb.BS_diago_Q1"
    energies = write_diago(db)

    async def go():
        async with LocalTransport(tmp_path) as t:
            return await read_remote(t, "bse/ndb.BS_diago_Q1", db.stat().st_size)
    data, fetched = asyncio.run(go())
    assert np.allclose(data["BS_Energies"][:, 0], energies) and list(data["Bands"]) == [2, 7]
    assert "BS_EIGENSTATES" not in data and fetched < db.stat().st_size / 10
    (tmp_path / "plain").write_text("not HDF5\n" * 1000)

    async def bad():
        async with LocalTransport(tmp_path) as t:
            return await read_remote(t, "plain", (tmp_path / "plain").stat().st_size)
    with pytest.raises(LightError, match="not readable in part"):
        asyncio.run(bad())
    assert light_name("ndb.BS_diago_Q12") == "excitons_Q12.vwf.nc"


def test_get_results_reads_a_big_bse_database_in_part(tmp_path):
    big = RemoteFile("bse/ndb.BS_diago_Q1", LIGHT_OVER + 1, 1000.0)
    small = RemoteFile("bse/ndb.BS_diago_Q2", 1000, 1000.0)
    kernel = RemoteFile("bse/ndb.BS_PAR_Q1", 2 << 30, 1000.0)
    by_path = {c.file.path: c for c in choose([big, small, kernel], "default")}
    assert by_path[big.path].light and not by_path[big.path].reason
    assert not by_path[small.path].light and by_path[kernel.path].reason        # over 1 GB
    assert not any(c.light for c in choose([big], "excitons")) and not any(c.light for c in choose([big], "all"))
    # fetched: its excitons into their own file, the remote time on it; then already here
    remote = tmp_path / "remote"
    write_diago(remote / "bse" / "ndb.BS_diago_Q1")
    os.utime(remote / "bse" / "ndb.BS_diago_Q1", (1000.0, 1000.0))
    st = (remote / "bse" / "ndb.BS_diago_Q1").stat()
    real = RemoteFile("bse/ndb.BS_diago_Q1", st.st_size, st.st_mtime)
    [item] = plan([c for c in choose([real], "default", max_size=None) if not c.reason], tmp_path / "out")
    if not item.light:                                   # the test file is small: force it
        item.light, item.local = True, item.local.with_name("excitons_Q1.vwf.nc")

    async def go():
        async with LocalTransport(remote) as t:
            await fetch(t, ".", item)
    asyncio.run(go())
    light = tmp_path / "out" / "bse" / "excitons_Q1.vwf.nc"
    assert light.is_file() and light.stat().st_size < st.st_size / 10
    assert not (tmp_path / "out" / "bse" / "ndb.BS_diago_Q1").exists()
    [again] = plan([c for c in choose([RemoteFile(real.path, LIGHT_OVER + 1, real.mtime)], "default")],
                   tmp_path / "out")
    assert again.light and again.have


def test_results_and_spectra_from_the_excitons_read_in_part(tmp_path):
    p = chain(tmp_path, bse="scissor", scissor_ev=0.5)
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    whole = outputs(p, "k6-04-bse") / "bse" / "ndb.BS_diago_Q1"
    write_diago(whole, n=50)
    expected = project_results(p, [p.step("k6-04-bse")])[0].bse[0]
    # only the part read: the same excitons
    from visual_workflows.core.bse_light import write_light
    from visual_workflows.core.results import _dataset
    with _dataset(whole) as ds:
        data = {k: np.asarray(ds[k][:]) for k in ("BS_Energies", "BS_left_Residuals", "BS_right_Residuals", "Bands")}
    whole.unlink()
    write_light(whole.with_name("excitons_Q1.vwf.nc"), data)
    assert [x.name for x in bse_databases(outputs(p, "k6-04-bse"))] == ["excitons_Q1.vwf.nc"]
    got = project_results(p, [p.step("k6-04-bse")])[0].bse[0]
    assert np.allclose(got.energies, expected.energies) and got.bands == (2, 7) and got.q_index == 1
    assert [s.id for s in bse_steps(p)] == ["k6-04-bse"] and len(step_spectrum(p, p.step("k6-04-bse")).excitons.energies) == 50
    # the whole database, once here, comes first
    write_diago(whole, n=50)
    assert [x.name for x in bse_databases(outputs(p, "k6-04-bse"))] == ["ndb.BS_diago_Q1"]
    # never given to Visual Excitons as the real thing
    from visual_workflows.core.excitons import opening
    whole.unlink()
    with pytest.raises(Exception, match="excitons were brought back.*--for-excitons"):
        opening(p, p.step("k6-04-bse")).arguments()
