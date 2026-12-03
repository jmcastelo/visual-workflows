"""The fast BSE solver: Haydock's spectrum and SLEPc's lowest excitons
(BSSmod = "hs"), and Results and Spectra reading them."""

import numpy as np
import pytest

from test_results import CONDUCTION, VALENCE, chain, outputs, write_bse, write_save
from visual_workflows.core.results import project_results, report
from visual_workflows.core.spectra import bse_steps, energy_grid, step_spectrum, summary
from visual_workflows.yambopy_ext.io.yambo_input import read_yambo_input


def haydock_file(path, peaks=((3.2, 40.0), (4.0, 48.0)), eta=0.1):
    """An o-*.eps_q1_haydock_bse: Im ε every 0.01 eV over 0–10 eV."""
    w = np.linspace(0, 10, 1001)
    im = sum(h * eta ** 2 / ((w - e) ** 2 + eta ** 2) for e, h in peaks)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# E/ev[1]  EPS-Im[2]  EPS-Re[3]", f"# |  {eta:f} | {eta:f} |  eV  # [BSS] Damping range"]
    lines += [f"  {x:.4f}  {y:.6f}  1.0" for x, y in zip(w, im)]
    path.write_text("\n".join(lines) + "\n")


def test_the_fast_solvers_input(tmp_path):
    full = chain(tmp_path / "full", bse="scissor", scissor_ev=0.5)
    fast = chain(tmp_path / "fast", bse="scissor", scissor_ev=0.5, bse_solver="fast")
    a = read_yambo_input((full.step("k6-04-bse").folder / "bse.in").read_text())
    b = read_yambo_input((fast.step("k6-04-bse").folder / "bse.in").read_text())
    assert a.get("BSSmod") == "d" and a.has_flag("WRbsWF")
    assert b.get("BSSmod") == "hs" and not b.has_flag("WRbsWF")
    assert b.get("BSSNEig") == 50 and b.get("BEnSteps") == 1001
    from visual_workflows.core.chain import check_chain
    found = check_chain(fast)
    assert not any("WRbsWF" in str(x) for v in found.values() for x in v)    # chosen so: no warning
    more = chain(tmp_path / "more", bse="scissor", scissor_ev=0.5, bse_solver="fast", bse_excitons=200)
    assert read_yambo_input((more.step("k6-04-bse").folder / "bse.in").read_text()).get("BSSNEig") == 200
    from visual_workflows.core.yambo_inputs import SaveInfo as _S, bse_input as _b
    with pytest.raises(ValueError, match="at least one exciton"):
        _b(_S(nbnd=24, occupied=4, nk_bz=216, nk_ibz=16), scissor_ev=0.5, solver="fast", excitons=0)
    with pytest.raises(ValueError, match="no BSE solver"):
        from visual_workflows.core.yambo_inputs import SaveInfo, bse_input
        bse_input(SaveInfo(nbnd=24, occupied=4, nk_bz=216, nk_ibz=16), scissor_ev=0.5, solver="slow")


def test_results_and_spectra_of_a_fast_bse(tmp_path):
    p = chain(tmp_path, bse="scissor", scissor_ev=0.5, bse_solver="fast")
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    out = outputs(p, "k6-04-bse")
    write_bse(out / "bse" / "ndb.BS_diago_Q1", [(2.1, 1.0), (2.15, 0.2), (2.3, 0.5)])    # SLEPc's lowest
    haydock_file(out / "o-bse.eps_q1_haydock_bse")
    r = project_results(p, [p.step("k6-04-bse")])[0]
    assert r.bse_mode == "hs" and r.haydock is not None
    text = "\n".join(report([r]))
    assert "3 excitons (the lowest, by SLEPc; the spectrum is Haydock's)" in text
    assert "Absorption peaks, with their heights relative to the highest (Haydock's spectrum, 0.1 eV" in text
    assert "3.20 eV (0.84), 4.00 eV (1.00)" in text                          # from Haydock, not 3 excitons
    assert [x.id for x in bse_steps(p)] == ["k6-04-bse"]
    s = step_spectrum(p, p.step("k6-04-bse"))
    assert s.absolute and s.label.endswith("· Haydock") and "window's broadening does not change it" in s.notes[0]
    w = energy_grid([s])
    assert w[-1] > 4.5                                  # the spectrum's range, not the 3 excitons'
    assert s.curve([4.0])[0] == pytest.approx(48.0 + 40 * 0.01 / (0.64 + 0.01), rel=1e-3)
    m = summary(s)
    assert m.excitons == 3 and m.lowest_bright == pytest.approx(2.1, abs=1e-4)
    assert [round(x.energy, 2) for x in m.peaks] == [3.2, 4.0]
    # Haydock alone (BSSmod = h): the spectrum without excitons
    (out / "bse" / "ndb.BS_diago_Q1").unlink()
    s = step_spectrum(p, p.step("k6-04-bse"))
    assert s.haydock is not None and len(s.excitons.energies) == 0 and summary(s).lowest_bright is None


def test_rim_for_a_bulk_gw(tmp_path):
    """RIM for a bulk crystal's GW: rim_cut, RandQpts, RandGvec, no cutoff;
    a layer has it with its cutoff already."""
    from visual_workflows.core.chain import check_chain
    p = chain(tmp_path, gw=True, gw_rim=True)
    gw = read_yambo_input((p.step("k6-04-gw").folder / "gw.in").read_text())
    assert gw.has_flag("rim_cut") and gw.get("RandQpts") == 1000000 and gw.get("RandGvec") == 100
    assert gw.get("CUTGeo") is None
    plain = chain(tmp_path / "plain", gw=True)
    assert not read_yambo_input((plain.step("k6-04-gw").folder / "gw.in").read_text()).has_flag("rim_cut")
    assert check_chain(p) == {}
