"""Structures from online databases through OPTIMADE (core/databases.py):
the search's filter, the answers read (as six databases gave them for BN on
2026-12-04, tests/data/optimade), a saved CIF saying where it came from, the
command line and the window. No network: the answers are recorded."""

import json
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import pytest

from visual_workflows.core import databases as dbs
from visual_workflows.core.databases import (BY_KEY, DatabaseError, database, entry, get, read_source,
                                             reduced_formula, save, search, search_filter)
from visual_workflows.core.structure import Structure

DATA = Path(__file__).parent / "data" / "optimade"


def recorded(url: str) -> dict:
    """The recorded answer of the database `url` is under (BN only)."""
    for db in dbs.DATABASES:
        if url.startswith(db.url):
            if "/v1/structures/" in url:                    # one entry
                eid = urllib.parse.unquote(url.rsplit("/", 1)[1])
                data = json.loads((DATA / f"bn-{db.key}.json").read_text())["data"]
                match = [d for d in data if d["id"] == eid]
                if not match:
                    raise DatabaseError("answered 404: not found")
                return {"data": match[0]}
            assert "BN" in urllib.parse.unquote(url) or '"B","N"' in urllib.parse.unquote(url)
            return json.loads((DATA / f"bn-{db.key}.json").read_text())
    raise DatabaseError("no answer in 30 s")


def test_what_is_searched():
    assert reduced_formula("MoS2") == reduced_formula("S2Mo") == reduced_formula("Mo2S4") == "MoS2"
    assert reduced_formula("B3N3") == "BN" and reduced_formula("SiO2") == "O2Si"     # alphabetical
    assert search_filter("BN") == 'chemical_formula_reduced="BN"'
    assert search_filter("Mo, S") == search_filter("Mo S") == 'elements HAS ALL "Mo","S" AND nelements=2'
    assert search_filter("Si") == 'elements HAS ALL "Si" AND nelements=1'
    for bad, message in (("hBN", "not a formula"), ("Ca(OH)2", "no brackets"), ("Xy Z", "Not an element"),
                         ("", "Type a formula")):
        with pytest.raises(DatabaseError, match=message):
            search_filter(bad)
    assert database("https://example.org/optimade/v1/").url == "https://example.org/optimade"
    with pytest.raises(DatabaseError, match="No database 'icsd'"):
        database("icsd")


def test_answers_read():
    found = {k: search(BY_KEY[k], "BN", recorded) for k in BY_KEY}
    assert all(not f.error for f in found.values())
    hbn = found["mc2d"].entries[0]                                  # the layer of the hBN tutorial
    assert (hbn.formula, hbn.nsites, hbn.layer, hbn.space_group) == ("BN", 2, True, "P-6m2 (187)")
    assert hbn.gap == pytest.approx(4.678, abs=1e-3) and hbn.structure.vacuum_axes() == (False, False, True)
    assert hbn.structure.cell[0][0] == pytest.approx(2.5093, abs=1e-4)
    assert [e.id for e in found["twodmatpedia"].entries] == ["2dm-1004", "2dm-4209", "2dm-4991"]
    jarvis = found["jarvis"].entries[0]
    assert jarvis.note == "a layer" and jarvis.layer and found["jarvis"].more == 45
    mp = {e.id: e for e in found["mp"].entries}
    assert mp["mp-601223"].hull == pytest.approx(2.562, abs=1e-3) and not mp["mp-601223"].layer
    assert found["mp"].more == 22
    assert found["mc3d"].entries[0].note == "from MPDS S1123448"
    assert found["alexandria"].entries[0].gap == pytest.approx(5.1045)
    failed = search(database("https://nowhere.example.org/optimade"), "BN", recorded)
    assert failed.error == "no answer in 30 s" and not failed.entries


def test_no_crystal():
    data = json.loads((DATA / "bn-mc2d.json").read_text())["data"][0]
    data["attributes"]["species"][0].update(chemical_symbols=["B", "C"], concentration=[0.5, 0.5])
    with pytest.raises(DatabaseError, match="a site shared by B, C"):
        entry(BY_KEY["mc2d"], data)
    data["attributes"]["lattice_vectors"][2] = [None, None, None]
    with pytest.raises(DatabaseError, match="no cell along a non-periodic direction"):
        entry(BY_KEY["mc2d"], data)


def test_saved_with_its_source(tmp_path):
    e = get(BY_KEY["mc2d"], "04b28fdc-d42b-4904-95b1-efb3627236f7", recorded)
    path = save(e, tmp_path / "hbn.cif", datetime(2026, 12, 4, tzinfo=timezone.utc))
    lines = path.read_text().splitlines()
    assert lines[0] == ("# BN from Materials Cloud MC2D (https://www.materialscloud.org/discover/mc2d), "
                        "entry 04b28fdc-d42b-4904-95b1-efb3627236f7")
    assert lines[1] == f"#   {e.url}" and "retrieved 2026-12-04 through OPTIMADE" in lines[2]
    assert lines[3] == "#   cite: Mounet et al., Nat. Nanotechnol. 13, 246 (2018)"
    back = Structure.read(path)                                     # ASE reads it, comments and all
    assert back.symbols == ["B", "N"] and back.vacuum_axes() == (False, False, True)
    assert read_source(path)[0].startswith("BN from Materials Cloud MC2D")
    (tmp_path / "plain.cif").write_text("# a comment\ndata_x\n")
    assert read_source(tmp_path / "plain.cif") == []
    with pytest.raises(DatabaseError, match="404"):
        get(BY_KEY["mc2d"], "nope", recorded)


def test_command_line(tmp_path, capsys, monkeypatch):
    from visual_workflows import cli
    monkeypatch.setattr(dbs, "_fetch", recorded)
    assert cli.main(["find-structure", "BN", "--database", "mc2d", "twodmatpedia"]) == 0
    out, err = capsys.readouterr()
    lines = out.splitlines()
    assert lines[0].split()[:3] == ["DATABASE", "ID", "FORMULA"] and len(lines) == 5
    assert "mc2d" in lines[1] and "P-6m2 (187)" in lines[1] and "vwf get-structure" in err
    target = tmp_path / "hBN.cif"
    assert cli.main(["get-structure", "twodmatpedia", "2dm-4991", "-o", str(target)]) == 0
    out, _ = capsys.readouterr()
    assert f"Saved {target}" in out and "Zhou et al., Sci. Data 6, 86 (2019)" in out
    assert Structure.read(target).formula == "BN"
    assert cli.main(["find-structure", "hBN"]) != 0
    assert "not a formula" in capsys.readouterr().err
