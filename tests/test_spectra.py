"""BSE spectra side by side (core/spectra.py): rebuilt from the excitons,
scaled to yambo's ε₂ where it was downloaded."""

import numpy as np
import pytest

from test_results import CONDUCTION, VALENCE, chain, outputs, si_qp, write_bse, write_save
from visual_workflows import cli
from visual_workflows.core.spectra import (Excitons, bse_steps, energy_grid, fit_scale, lorentzians, nscf_grid,
                                           read_eps, step_spectrum, summary, table, write_csv)

EXCITONS = [(2.0, 0.04), (2.2, 1.0), (2.9, 0.6), (3.4, 0.3)]


def write_eps(path, excitons, scale, eta=0.1, points=60, damping_line=True, stated=None):
    """A yambo o-*.eps_q1_* file: Im ε = scale × the excitons' Lorentzians,
    on a coarse grid, as yambo writes it."""
    ex = Excitons(np.array([e for e, _ in excitons]), np.array([s for _, s in excitons]))
    w = np.linspace(0, 6, points)
    im = scale * lorentzians(ex, w, eta)
    header = ["#", "# Absorption @ Q(1)", "#    E[1] [eV]   Im(eps)   Re(eps)   Im(eps_o)   Re(eps_o)"]
    if damping_line:
        said = eta if stated is None else stated
        header.append(f"# |  {said:f} | {said:f} |         eV    # [BSS] Damping range")
    rows = [f"  {x:.6f}  {y:.6f}  1.0  0.5  1.0" for x, y in zip(w, im)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(header + rows) + "\n")


def test_fit_to_yambos_eps(tmp_path):
    ex = Excitons(np.array([2.0, 3.0]), np.array([1.0, 0.5]))
    write_eps(tmp_path / "o-bse.eps_q1_diago_bse", [(2.0, 1.0), (3.0, 0.5)], scale=4.0e7, eta=0.15)
    w, im, eta = read_eps(tmp_path / "o-bse.eps_q1_diago_bse")
    assert eta == pytest.approx(0.15) and len(w) == 60
    scale, error = fit_scale(ex, w, im, eta)
    assert scale == pytest.approx(4.0e7, rel=1e-5) and error < 1e-5
    # the wrong broadening fits badly
    assert fit_scale(ex, w, im, 0.05)[1] > 0.1


def test_step_spectra(tmp_path):
    p = chain(tmp_path, gw=True, bse="gw")
    assert bse_steps(p) == []
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    si_qp(outputs(p, "k6-04-gw") / "gw" / "ndb.QP")
    write_bse(outputs(p, "k6-05-bse") / "bse" / "ndb.BS_diago_Q1", EXCITONS)
    assert [s.id for s in bse_steps(p)] == ["k6-05-bse"]
    assert nscf_grid(p, p.step("k6-05-bse")) == (6, 6, 6)
    s = step_spectrum(p, p.step("k6-05-bse"))
    assert s.label == "k6-05-bse · 6×6×6 · GW" and not s.absolute and "not downloaded" in s.notes[0]
    # with yambo's ε₂: its units, the rebuilt curve equal to it at its points
    write_eps(outputs(p, "k6-05-bse") / "o-bse.eps_q1_diago_bse", EXCITONS, scale=1.2e8)
    s = step_spectrum(p, p.step("k6-05-bse"))
    assert s.absolute and s.scale == pytest.approx(1.2e8, rel=1e-4) and s.notes == []
    w, im, _ = read_eps(s.eps)
    assert np.allclose(s.curve(w, 0.1), im, rtol=1e-4, atol=1e-3 * im.max())
    # a damping that does not fit (yambo's varies with energy): relative then
    write_eps(outputs(p, "k6-05-bse") / "o-bse.eps_q1_diago_bse", EXCITONS, scale=1.2e8, eta=0.3, stated=0.1)
    s = step_spectrum(p, p.step("k6-05-bse"))
    assert not s.absolute and "only within" in s.notes[0]
    m = summary(s)
    assert m.excitons == 4 and m.lowest_bright == pytest.approx(2.2, abs=1e-4)
    assert m.below_direct == pytest.approx(2.25 - 2.2, abs=1e-4)          # the GW's lowest direct
    assert [round(x.energy, 1) for x in m.peaks] == [2.2, 2.9]
    assert "k6-05-bse · 6×6×6 · GW" in table([s])[1]
    w = energy_grid([s])
    assert w[0] == pytest.approx(1.5) and w[-1] == pytest.approx(3.9)
    write_csv(tmp_path / "s.csv", [s])
    lines = (tmp_path / "s.csv").read_text().splitlines()
    assert lines[0] == "energy (eV),k6-05-bse · 6×6×6 · GW (relative)" and len(lines) == 3002
    assert max(float(r.split(",")[1]) for r in lines[1:]) == pytest.approx(1.0, abs=1e-3)


def test_cli_spectra(tmp_path, capsys):
    p = chain(tmp_path, gw=True, bse="gw")
    assert cli.main(["project", "spectra", "-C", str(p.path)]) == 0
    assert "No BSE downloaded yet" in capsys.readouterr().out
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    write_bse(outputs(p, "k6-05-bse") / "bse" / "ndb.BS_diago_Q1", EXCITONS)
    write_eps(outputs(p, "k6-05-bse") / "o-bse.eps_q1_diago_bse", EXCITONS, scale=1.0e8)
    assert cli.main(["project", "spectra", "-C", str(p.path), "--csv", str(tmp_path / "s.csv")]) == 0
    out = capsys.readouterr().out
    assert "k6-05-bse · 6×6×6 · GW" in out and "(yambo's Im ε)" in out
    assert cli.main(["project", "spectra", "-C", str(p.path), "k6-04-gw"]) == 1
    assert "Not read: k6-04-gw: no BSE downloaded" in capsys.readouterr().out
