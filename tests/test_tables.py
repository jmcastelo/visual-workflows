"""The results and a SAVE's bands as tables (core/tables.py): their rows,
numbers shown to their columns' decimals, copied as tab-separated text,
saved as CSV."""

import csv

import pytest

from test_bands import sb  # noqa: F401 - the fixture
from test_results import CONDUCTION, VALENCE, chain, outputs, si_qp, write_bse, write_save
from visual_workflows.core.results import project_results
from visual_workflows.core.tables import EXCITON_ROWS, results_tables, bands_tables, tsv

pytest.importorskip("netCDF4")


def project(tmp_path):
    p = chain(tmp_path, gw=True, bse="gw")
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    si_qp(outputs(p, "k6-04-gw") / "gw" / "ndb.QP")
    write_bse(outputs(p, "k6-05-bse") / "bse" / "ndb.BS_diago_Q1",
              [(1.9, 0.01), (2.1, 0.5), (2.1, 0.5), (2.8, 0.9)])
    return p


def test_results_tables(tmp_path):
    p = project(tmp_path)
    summary, gw, excitons = results_tables(project_results(p), {"k6-03-p2y": "p2y"})
    assert [t.name for t in (summary, gw, excitons)] == ["Summary", "GW energies", "Excitons"]
    rows = {row[0]: row for row in summary.rows}
    assert set(rows) == {"k6-03-p2y", "k6-04-gw", "k6-05-bse"}
    save, qp, bse = rows["k6-03-p2y"], rows["k6-04-gw"], rows["k6-05-bse"]
    assert save[1] == "SAVE" and save[2] == pytest.approx(0.7, abs=1e-4) and save[3] is None
    assert qp[1] == "GW" and qp[3] == pytest.approx(1.25, abs=1e-4) and qp[5] == pytest.approx(2.25, abs=1e-4)
    assert bse[1] == "BSE" and bse[6] == pytest.approx(1.9, abs=1e-4)
    assert bse[7] == pytest.approx(2.1, abs=1e-4)                      # 1.9 is dark
    assert bse[8] == pytest.approx(0.35, abs=1e-3)                     # below the 2.25 eV transition
    i = summary.columns.index(next(c for c in summary.columns if c.name == "Gap, DFT"))
    assert summary.text(0, i) == "0.700" and summary.columns[i].title == "Gap, DFT (eV)"
    assert summary.text(0, 3) == ""                                    # no GW for the SAVE
    # the GW's states: 2 per k-point, k-points named
    assert len(gw.rows) == 6 and gw.rows[0][0] == "k6-04-gw" and [row[2] for row in gw.rows[:2]] == [4, 5]
    assert all(row[5] == pytest.approx(row[4] - row[3]) for row in gw.rows)
    # the excitons by level: the two at 2.1 eV together
    assert [(row[2], row[3]) for row in excitons.rows] == [(pytest.approx(1.9, abs=1e-4), 1),
                                                           (pytest.approx(2.1, abs=1e-4), 2),
                                                           (pytest.approx(2.8, abs=1e-4), 1)]
    assert [row[5] for row in excitons.rows] == ["no", "yes", "yes"]
    assert EXCITON_ROWS >= 1000


def test_copied_and_saved(tmp_path):
    summary = results_tables(project_results(project(tmp_path)))[0]
    text = tsv(summary, [0], [0, 2])
    assert text.split("\n") == ["Step\tGap, DFT (eV)", f"{summary.rows[0][0]}\t{summary.text(0, 2)}"]
    path = tmp_path / "summary.csv"
    summary.write_csv(path)
    read = list(csv.reader(path.open(encoding="utf-8")))
    assert read[0][0] == "Step" and len(read) == len(summary.rows) + 1
    assert float(read[1][2]) == pytest.approx(summary.rows[0][2])       # in full, not 3 decimals


def test_bands_tables(sb):  # noqa: F811 - the fixture
    spans, at_k, reach = bands_tables(sb, ["Γ", "X"])
    assert [row[0] for row in spans.rows] == list(range(1, 9))
    assert spans.rows[3][4] == "top valence" and spans.rows[4][4] == "bottom conduction"
    assert spans.rows[0][1:3] == [pytest.approx(-8.0, abs=1e-4), pytest.approx(-7.0, abs=1e-4)]
    assert [row[0] for row in at_k.rows] == ["Γ", "X"] and at_k.rows[1][1] == pytest.approx(0.75)
    assert at_k.columns[2].title == "Band 1 (eV)" and at_k.text(1, 6) == "1.000"
    assert [row[0] for row in reach.rows] == [2.5, 3.5, 5.5]          # the lowest direct (1.5 eV) + 1, 2, 4
    assert reach.rows[0][1:] == [4, 5, 1, 1, 4]                      # only 4 → 5 at X, × 4 k-points
    assert reach.rows[1][1:3] == [2, 6]                              # 3 eV: Γ's 2–4 → 5–6
