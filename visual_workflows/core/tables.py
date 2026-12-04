"""The results as tables: plain data the windows show (sortable, copied,
saved as CSV) and tests read. A cell is a number (shown to its column's
decimals, sorted as a number), a text, or None (empty)."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

# A BSE's levels in the Excitons table, at most, per step and Q: the lowest
# (a 12×12×12 BSE has thousands, the window would crawl)
EXCITON_ROWS = 1000


@dataclass
class Column:
    name: str
    unit: str = ""
    decimals: int | None = None      # numbers: shown with these decimals
    tip: str = ""
    toned: bool = False              # its cells coloured by their row's tone

    @property
    def title(self) -> str:
        return f"{self.name} ({self.unit})" if self.unit else self.name


@dataclass
class Table:
    name: str
    columns: list[Column]
    rows: list[list] = field(default_factory=list)
    note: str = ""
    tones: list = field(default_factory=list)    # per row: a colour's name (gui/theme.py), or None

    def text(self, row: int, col: int) -> str:
        return shown(self.rows[row][col], self.columns[col])

    def write_csv(self, path: str | Path):
        """The table as CSV: the column titles, then numbers in full."""
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow([c.title for c in self.columns])
            for row in self.rows:
                w.writerow(["" if v is None else v for v in row])


def shown(value, column: Column) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and column.decimals is not None:
        return f"{value:.{column.decimals}f}"
    return str(value)


def tsv(table: Table, rows: list[int], cols: list[int]) -> str:
    """Rows and columns as tab-separated text, the titles first (a
    spreadsheet pastes it into cells)."""
    lines = ["\t".join(table.columns[c].title for c in cols)]
    lines += ["\t".join(table.text(r, c) for c in cols) for r in rows]
    return "\n".join(lines)


# -- Results ----------------------------------------------------------------------------

def _kind(r) -> str:
    return "BSE" if r.bse else "GW" if r.qp else "SAVE" if r.save else ""


def results_tables(results, kinds: dict | None = None) -> list[Table]:
    """Results as three tables: a row per step; the GW energies per state;
    the excitons by level. `kinds`: each step's kind (SCF, GW…), where the
    results do not say it."""
    from .results import absorption_peaks, binding
    eV = "eV"
    summary = Table("Summary", [
        Column("Step"), Column("Kind"),
        Column("Gap, DFT", eV, 3, "On the grid's k-points: the valence top to the conduction bottom"),
        Column("Gap, GW", eV, 3), Column("Direct, DFT", eV, 3, "The lowest direct transition"),
        Column("Direct, GW", eV, 3), Column("Lowest exciton", eV, 3, "At Q = 0"),
        Column("Lowest bright", eV, 3, "The lowest bright exciton (a degenerate set counted once)"),
        Column("Binding", eV, 3, "The lowest exciton below the lowest direct transition"),
        Column("Peaks", eV, None, "The strongest absorption peaks, by energy"),
        Column("Run time", "s", 0, "yambo's or pw.x's own, from its report")],
        note="A row per step; empty where the step has no such result.")
    gw = Table("GW energies", [
        Column("Step"), Column("k-point"), Column("Band"), Column("DFT", eV, 3), Column("GW", eV, 3),
        Column("GW − DFT", eV, 3)], note="Each state the GW corrected, zero at the DFT valence top.")
    excitons = Table("Excitons", [
        Column("Step"), Column("Q"), Column("Energy", eV, 4), Column("Excitons", "", None,
                                                                    "How many share this energy (a degenerate set)"),
        Column("Strength", "", 3, "Summed over the set, relative to the strongest level"),
        Column("Bright")],
        note=f"By level: a degenerate set of excitons together; the lowest {EXCITON_ROWS} levels of each "
             "BSE.")
    for r in results:
        row = [r.step, _kind(r) or (kinds or {}).get(r.step) or None] + [None] * 9
        gaps = None
        if r.qp is not None:
            if r.qp.indirect:
                row[2], row[3] = r.qp.indirect[0].value, r.qp.indirect[1].value
            if r.qp.direct:
                row[4], row[5] = r.qp.direct[0].value, r.qp.direct[1].value
            gaps = True
        if r.save is not None and not gaps and not r.save.metal:
            row[2] = r.save.indirect.value if r.save.indirect else None
            row[4] = r.save.direct.value if r.save.direct else None
        q0 = next((b for b in r.bse if b.q_index == 1), None)
        if q0 is not None:
            row[6] = q0.lowest
            row[7] = q0.lowest_bright
            row[8] = binding(q0, r.transition)
            peaks, _ = absorption_peaks(r, q0, 2)
            row[9] = ", ".join(f"{p.energy:.2f}" for p in peaks) or None
        total = sum(t.total for t in r.timings if t.total)
        row[10] = float(total) if total else None
        summary.rows.append(row)
        if r.qp is not None:
            names = r.k_names or []
            for k, b, e0, e in zip(r.qp.k_of, r.qp.band_of, r.qp.dft, r.qp.qp):
                k = int(k)
                name = names[k - 1] if 0 < k <= len(names) else f"k{k}"
                gw.rows.append([r.step, name, int(b), float(e0), float(e), float(e - e0)])
        for b in r.bse:
            for level in b.levels[:EXCITON_ROWS]:
                excitons.rows.append([r.step, b.q_index, level.energy, level.count, level.strength,
                                      "yes" if level.bright else "no"])
    return [t for t in (summary, gw, excitons) if t.rows]


# -- Bands ------------------------------------------------------------------------------

def bands_tables(sb, names: list[str] | None = None, windows=None) -> list[Table]:
    """A SAVE's bands as tables: each band's span; the energies at each
    k-point; the bands of the transitions up to some energies."""
    from .bands import default_windows
    s = sb.save
    occ = s.occupied or 0
    zero = "zero at the valence top" if occ else "absolute"
    names = names or [f"k{i}" for i in range(1, s.nk_ibz + 1)]
    spans = Table("Bands", [Column("Band"), Column("Lowest", "eV", 3), Column("Highest", "eV", 3),
                            Column("Width", "eV", 3), Column("")],
                  note=f"Each band over the SAVE's k-points; energies {zero}.")
    for b in sb.bands:
        mark = ("top valence" if b.index == occ else "bottom conduction" if b.index == occ + 1 else
                "valence" if b.index <= occ else "conduction") if occ else ""
        spans.rows.append([b.index, b.low, b.high, b.high - b.low, mark])
    e = s.energies[0]                                     # (k, band)
    at_k = Table("At the k-points", [Column("k-point"), Column("Weight", "", 4)]
                 + [Column(f"Band {b + 1}", "eV", 3) for b in range(e.shape[1])],
                 note=f"Each band's energy at each irreducible k-point (weights summing to 1); {zero}.")
    for k in range(e.shape[0]):
        at_k.rows.append([names[k] if k < len(names) else f"k{k + 1}", float(sb.weights[k])]
                         + [float(x) for x in e[k]])
    reach = Table("Transitions", [Column("Up to", "eV", 1), Column("First band"), Column("Last band"),
                                  Column("Valence"), Column("Conduction"),
                                  Column("BSE size", "", None, "Valence × conduction × k-points of the zone")],
                  note="The bands with a direct transition up to each energy: those a BSE up to it needs.")
    for energy in (windows if windows is not None else default_windows(sb)):
        w = sb.window(energy)
        reach.rows.append([float(energy)] + ([w.first, w.last, w.valence, w.conduction, w.bse_size or None]
                                             if w else [None] * 5))
    return [spans, at_k] + ([reach] if reach.rows else [])
