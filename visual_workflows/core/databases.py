"""Structures from online databases, through OPTIMADE: the common search
interface many structure databases share (https://www.optimade.org; Andersen
et al., Sci. Data 8, 217, 2021). A search by formula (BN, MoS2) or by
elements (B N) in the databases chosen; each answer read into a Structure;
one saved as a CIF whose first lines say where it came from, for citing it.

Only the search's words are sent, and the entry's id when getting one:
nothing of the project. No account or key is needed.

The databases below answered on 2026-12-04 (the Crystallography Open
Database's, OQMD's, AFLOW's and CMR's did not, or not to these searches).
Computed structures were relaxed with each database's own functional, so
their lattice constants can differ by about 1 % from those our functional
and pseudopotentials give."""

from __future__ import annotations

import io
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import numpy as np

from .structure import Structure, StructureError

# Answers per database and search (the first ones; the rest said to be there)
PAGE = 25
TIMEOUT = 30.0                       # s, per database


class DatabaseError(RuntimeError):
    pass


def _path(data, *keys):
    """data[k1][k2]…, None where one is missing."""
    for k in keys:
        if not isinstance(data, dict):
            return None
        data = data.get(k)
    return data


def _number(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and x > -1000 else None


@dataclass
class Database:
    key: str
    name: str
    url: str                          # its OPTIMADE base URL (…/v1/structures below it)
    about: str
    page: str                         # its web page
    cite: str = ""                    # the paper to cite, if it names one
    layers: bool = False              # two-dimensional layers
    gap: Callable[[dict], float | None] = lambda a: None          # its band gap (eV), computed
    gap_kind: str = ""
    hull: Callable[[dict], float | None] = lambda a: None         # eV/atom above the convex hull
    note: Callable[[dict], str] = lambda a: ""


def _mp_hull(a):
    stability = a.get("_mp_stability")
    if not isinstance(stability, dict):
        return None
    for key in ("gga_gga+u_r2scan", "gga_gga+u", *stability):
        value = _number(_path(stability, key, "energy_above_hull"))
        if value is not None:
            return value
    return None


DATABASES = [
    Database("mc2d", "Materials Cloud MC2D", "https://optimade.materialscloud.org/main/mc2d",
             "two-dimensional layers that can be exfoliated from known bulk crystals; computed (DFT)",
             "https://www.materialscloud.org/discover/mc2d",
             "Mounet et al., Nat. Nanotechnol. 13, 246 (2018)", layers=True,
             gap=lambda a: _number(a.get("_mcloud_band_gap")), gap_kind="DFT"),
    Database("twodmatpedia", "2DMatpedia", "http://optimade.2dmatpedia.org",
             "two-dimensional layers, from known crystals and substitutions; computed (DFT, PBE)",
             "http://www.2dmatpedia.org", "Zhou et al., Sci. Data 6, 86 (2019)", layers=True,
             gap=lambda a: _number(a.get("_twodmatpedia_band_gap")), gap_kind="PBE"),
    Database("jarvis", "JARVIS-DFT", "https://jarvis.nist.gov/optimade/jarvisdft",
             "bulk crystals and layers (NIST); computed (DFT, OptB88vdW)", "https://jarvis.nist.gov",
             "Choudhary et al., npj Comput. Mater. 6, 173 (2020)",
             gap=lambda a: _number(a.get("_jarvis_optb88vdw_bandgap")), gap_kind="OptB88vdW",
             note=lambda a: {"SingleLayer": "a layer", "Bulk": "bulk"}.get(a.get("_jarvis_typ"), "")),
    Database("mc3d", "Materials Cloud MC3D", "https://optimade.materialscloud.org/main/mc3d-pbesol-v2",
             "bulk crystals from experimental databases, relaxed (DFT, PBEsol)",
             "https://www.materialscloud.org/discover/mc3d",
             note=lambda a: (f"from {a['_mcloud_source_db'].upper()} {a.get('_mcloud_source_db_id', '')}".strip()
                             if a.get("_mcloud_source_db") else "")),
    Database("mp", "Materials Project", "https://optimade.materialsproject.org",
             "bulk crystals, known and hypothetical; computed (DFT, PBE and others)",
             "https://materialsproject.org", "Jain et al., APL Mater. 1, 011002 (2013)", hull=_mp_hull),
    Database("alexandria", "Alexandria", "https://alexandria.icams.rub.de/pbe",
             "bulk crystals, millions, most of them hypothetical; computed (DFT, PBE)",
             "https://alexandria.icams.rub.de",
             gap=lambda a: _number(a.get("_alexandria_band_gap")), gap_kind="PBE",
             hull=lambda a: _number(a.get("_alexandria_hull_distance"))),
]
BY_KEY = {d.key: d for d in DATABASES}


def database(key_or_url: str) -> Database:
    """One of DATABASES by its key, or any OPTIMADE database by its base URL."""
    if key_or_url in BY_KEY:
        return BY_KEY[key_or_url]
    if re.match(r"https?://", key_or_url):
        url = key_or_url.rstrip("/").removesuffix("/v1")
        return Database(url, urllib.parse.urlparse(url).netloc, url, "an OPTIMADE database", url)
    raise DatabaseError(f"No database {key_or_url!r}: {', '.join(BY_KEY)}, or an OPTIMADE URL")


# -- what to search for ----------------------------------------------------------------

def _elements(words) -> list[str]:
    from ase.data import chemical_symbols
    bad = [w for w in words if w not in chemical_symbols[1:]]
    if bad:
        raise DatabaseError(f"Not an element: {', '.join(bad)} (symbols as written: B, N, Mo, S)")
    return words


def reduced_formula(text: str) -> str:
    """A formula as OPTIMADE writes it reduced: elements in alphabetical
    order, counts divided by their greatest common divisor, 1 left out
    (MoS2, BN; S2Mo and Mo2S4 too)."""
    text = text.strip()
    parts = re.findall(r"([A-Z][a-z]?)(\d*)", text)
    if not parts or "".join(e + n for e, n in parts) != text:
        raise DatabaseError(f"{text!r}: not a formula the search reads (as MoS2 or BN: element symbols "
                            "and counts, no brackets)")
    counts: dict[str, int] = {}
    for e, n in parts:
        counts[e] = counts.get(e, 0) + (int(n) if n else 1)
    _elements(list(counts))
    common = math.gcd(*counts.values())
    return "".join(e + (str(c // common) if c // common > 1 else "") for e, c in sorted(counts.items()))


def search_filter(text: str) -> str:
    """The OPTIMADE filter for what was typed: a formula (MoS2: that
    compound), or elements apart (Mo S: compounds of those and only those)."""
    words = [w for w in re.split(r"[\s,;-]+", text.strip()) if w]
    if not words:
        raise DatabaseError("Type a formula (MoS2) or elements (Mo S)")
    if len(words) == 1 and not (len(words[0]) <= 2 and words[0].istitle()):
        return f'chemical_formula_reduced="{reduced_formula(words[0])}"'
    elements = _elements(words)
    listed = ",".join(f'"{e}"' for e in elements)
    return f"elements HAS ALL {listed} AND nelements={len(elements)}"


# -- the answers -----------------------------------------------------------------------

@dataclass
class Entry:
    database: Database
    id: str
    formula: str
    structure: Structure
    layer: bool                       # two-dimensional (the database's word, or vacuum found)
    gap: float | None = None          # eV, the database's own (its functional)
    hull: float | None = None         # eV/atom above the convex hull
    note: str = ""
    space_group: str = ""
    attributes: dict = field(default_factory=dict, repr=False)

    @property
    def url(self) -> str:
        """The entry itself, through OPTIMADE."""
        return f"{self.database.url}/v1/structures/{urllib.parse.quote(self.id, safe='')}"

    @property
    def nsites(self) -> int:
        return len(self.structure.symbols)


def entry(db: Database, data: dict) -> Entry:
    """An OPTIMADE structure (its JSON) read: DatabaseError when it cannot
    make a crystal (no cell, a disordered or partly occupied site)."""
    a = data.get("attributes") or {}
    eid = str(data.get("id", ""))
    formula = a.get("chemical_formula_reduced") or a.get("chemical_formula_descriptive") or "?"
    cell, positions, at_sites = a.get("lattice_vectors"), a.get("cartesian_site_positions"), \
        a.get("species_at_sites")
    if not cell or not positions or not at_sites:
        raise DatabaseError(f"{db.name} {eid}: no cell or positions given")
    if any(x is None for row in cell for x in row):
        raise DatabaseError(f"{db.name} {eid}: no cell along a non-periodic direction (a molecule or "
                            "a wire): give it a box first")
    species = {s["name"]: s for s in a.get("species") or [] if isinstance(s, dict) and "name" in s}
    symbols = []
    for name in at_sites:
        s = species.get(name, {"chemical_symbols": [name], "concentration": [1.0]})
        chem, conc = s.get("chemical_symbols") or [], s.get("concentration") or [1.0]
        if len(chem) != 1 or abs(sum(conc) - 1.0) > 1e-6 or chem[0] in ("X", "vacancy"):
            raise DatabaseError(f"{db.name} {eid}: a site shared by {', '.join(chem) or 'nothing'} "
                                "(disorder): not a crystal pw.x takes")
        symbols.append(chem[0])
    cell = np.array(cell, dtype=float)
    try:
        fractional = np.array(positions, dtype=float) @ np.linalg.inv(cell)
    except np.linalg.LinAlgError:
        raise DatabaseError(f"{db.name} {eid}: a flat cell") from None
    s = Structure(cell, symbols, fractional % 1.0, f"{formula} {db.key} {eid}")
    dims = a.get("dimension_types") or []
    layer = db.layers or a.get("nperiodic_dimensions") == 2 or (len(dims) == 3 and sum(dims) == 2)
    try:
        layer = layer or sum(s.vacuum_axes()) == 1
    except (StructureError, ValueError):
        pass
    try:
        space_group = f"{s.symmetry().international} ({s.symmetry().number})"
    except Exception:                              # noqa: BLE001 - spglib could not tell
        space_group = ""
    return Entry(db, eid, formula, s, bool(layer), db.gap(a), db.hull(a), db.note(a), space_group, a)


def _fetch(url: str, timeout: float = TIMEOUT) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "visual-workflows",
                                                   "Accept": "application/vnd.api+json, application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detail = "; ".join(x.get("detail") or x.get("title", "") for x in json.loads(e.read())["errors"])
        except Exception:                            # noqa: BLE001 - no OPTIMADE error in it
            detail = ""
        raise DatabaseError(f"answered {e.code}" + (f": {detail}" if detail else "")) from None
    except (TimeoutError, OSError) as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, TimeoutError) or "timed out" in str(reason):
            raise DatabaseError(f"no answer in {timeout:g} s") from None
        raise DatabaseError(f"could not be reached ({reason})") from None
    except ValueError:
        raise DatabaseError("answered something other than JSON") from None


@dataclass
class Found:
    database: Database
    entries: list[Entry] = field(default_factory=list)
    more: int | None = None           # how many more it has (None: none, or not said)
    skipped: list[str] = field(default_factory=list)    # entries that are no crystal
    error: str = ""                   # it could not be searched


def search(db: Database, text: str, fetch: Callable[[str], dict] | None = None, page: int = PAGE) -> Found:
    """The first `page` structures of `db` matching what was typed. A
    database that cannot be searched gives its error, not an exception."""
    query = urllib.parse.urlencode({"filter": search_filter(text), "page_limit": page})
    fetch = fetch or _fetch
    found = Found(db)
    try:
        answer = fetch(f"{db.url}/v1/structures?{query}")
    except DatabaseError as e:
        found.error = str(e)
        return found
    for data in (answer.get("data") or [])[:page]:
        try:
            found.entries.append(entry(db, data))
        except DatabaseError as e:
            found.skipped.append(str(e))
    total = _path(answer, "meta", "data_returned")
    if isinstance(total, int) and total > len(answer.get("data") or []):
        found.more = total - len(answer.get("data") or [])
    elif _path(answer, "links", "next") and len(answer.get("data") or []) >= page:
        found.more = 0                                # more, how many not said
    return found


def get(db: Database, eid: str, fetch: Callable[[str], dict] | None = None) -> Entry:
    """One entry by its id."""
    answer = (fetch or _fetch)(f"{db.url}/v1/structures/{urllib.parse.quote(eid, safe='')}")
    data = answer.get("data")
    if isinstance(data, list):
        data = data[0] if data else None
    if not data:
        raise DatabaseError(f"{db.name} has no entry {eid!r}")
    return entry(db, data)


# -- kept ------------------------------------------------------------------------------

def source_lines(e: Entry, when: datetime | None = None) -> list[str]:
    """Where the structure came from, to cite it."""
    when = when or datetime.now(timezone.utc)
    db = e.database
    lines = [f"{e.formula} from {db.name} ({db.page}), entry {e.id}",
             f"  {e.url}",
             f"  retrieved {when:%Y-%m-%d} through OPTIMADE; {db.about}"]
    if db.cite:
        lines.append(f"  cite: {db.cite}")
    return lines


def file_name(e: Entry) -> str:
    safe = re.sub(r"[^A-Za-z0-9.+-]+", "-", e.id).strip("-")
    return f"{e.formula}-{e.database.key}-{safe}.cif"


def save(e: Entry, path: str | Path, when: datetime | None = None) -> Path:
    """The structure as a CIF, its first lines (comments) saying where it came from."""
    import ase.io
    out = io.BytesIO()
    ase.io.write(out, e.structure.to_atoms(), format="cif")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    head = "".join(f"# {line}\n" for line in source_lines(e, when))
    path.write_text(head + out.getvalue().decode("utf-8"), encoding="utf-8")
    return path


def read_source(path: str | Path) -> list[str]:
    """The lines saying where a saved structure came from (its first comment
    lines, when save() wrote them); none for other files."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            head = [line.rstrip("\n") for _, line in zip(range(8), f)]
    except OSError:
        return []
    lines = []
    for line in head:
        if not line.startswith("#"):
            break
        lines.append(line[1:].strip())
    return lines if any("through OPTIMADE" in line for line in lines) else []
