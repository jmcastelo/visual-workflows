"""The absorption spectra of BSE steps, side by side: to see how a spectrum
changes with the k-grid (a new chain per grid) or any other setting.

Each spectrum is rebuilt from the step's excitons (`ndb.BS_diago_Q1`): a
Lorentzian of half-width η per exciton, weighted by its strength
|R_left · R_right|, as yambo builds ε₂ from them (its resonant part). Rebuilt,
it can be drawn on a fine energy grid and with any broadening; yambo's own
`o-*.eps_q1_*` file has points only every (range / BEnSteps), 0.1 eV by
default.

On its own the rebuilt spectrum has no units: the residuals lack yambo's
prefactor (the cell's volume, the number of k-points, 8π/q²). The prefactor
is a single number per step, so it is fitted to the step's ε₂ file where
that was downloaded: the rebuilt curve then *is* yambo's Im ε, at every
point (to 0.1 % on silicon), and spectra of different grids compare on one
scale. Without the file, or if the fit is poor (a damping that varies with
energy), the spectrum is drawn relative to its highest point.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .results import (BROADENING_EV, HARTREE_EV, ResultsError, StepResults, _array, _complex, _dataset,
                      _q_number, bse_databases, bse_mode, haydock_spectrum, project_results, read_eps)

# The fit to yambo's ε₂ is kept when it is this close, at worst, relative to the highest point
FIT_TOLERANCE = 0.02
POINTS = 3001


class SpectrumError(ResultsError):
    """A step's spectrum cannot be read."""


@dataclass
class Excitons:
    energies: np.ndarray             # eV
    strengths: np.ndarray            # |R_left · R_right|, yambo's units without its prefactor


@dataclass
class Spectrum:
    step: str
    label: str                       # "30-bse · 8×8×8 · scissor +0.53 eV"
    excitons: Excitons
    scale: float | None = None       # to yambo's Im ε (None: not fitted, relative)
    fit_error: float | None = None   # the fit's worst error, relative to the highest point
    eps: Path | None = None          # yambo's ε₂ file, if downloaded
    results: StepResults | None = None
    notes: list = field(default_factory=list)
    haydock: tuple | None = None     # (ω, Im ε) of yambo's Haydock spectrum: drawn as it is

    @property
    def absolute(self) -> bool:
        return self.scale is not None or self.haydock is not None

    def curve(self, w, broadening: float = BROADENING_EV) -> np.ndarray:
        """Im ε on the energies `w` (eV): yambo's units if fitted, else
        rebuilt and not scaled (see `relative`). A Haydock spectrum as yambo
        computed it, with its own broadening."""
        if self.haydock is not None:
            hw, him = self.haydock
            return np.interp(np.asarray(w, float), hw, him, left=0.0, right=0.0)
        return lorentzians(self.excitons, np.asarray(w, float), broadening) * (self.scale or 1.0)


def lorentzians(ex: Excitons, w: np.ndarray, eta: float) -> np.ndarray:
    """Σ strength · η / ((ω − E)² + η²), in chunks (thousands of excitons)."""
    out = np.zeros(len(w))
    for start in range(0, len(ex.energies), 2000):
        e, s = ex.energies[start:start + 2000], ex.strengths[start:start + 2000]
        out += (s[None, :] * eta / ((w[:, None] - e[None, :]) ** 2 + eta ** 2)).sum(1)
    return out


def read_excitons(path) -> Excitons:
    path = Path(path)
    if not path.is_file():
        raise SpectrumError(f"no {path}")
    with _dataset(path) as ds:
        energies = _complex(_array(ds, "BS_Energies", path)).real * HARTREE_EV
        left = _complex(_array(ds, "BS_left_Residuals", path))
        right = _complex(_array(ds, "BS_right_Residuals", path))
    order = np.argsort(energies)
    return Excitons(energies[order], np.abs(left * right)[order])


def fit_scale(ex: Excitons, w, im, eta: float) -> tuple[float, float]:
    """The factor taking the rebuilt spectrum to yambo's Im ε (least
    squares), and the fit's worst error relative to Im ε's highest point."""
    rebuilt = lorentzians(ex, np.asarray(w, float), eta)
    norm = float(rebuilt @ rebuilt)
    if norm <= 0 or np.max(np.abs(im)) <= 0:
        raise SpectrumError("an empty spectrum")
    scale = float(rebuilt @ im) / norm
    return scale, float(np.max(np.abs(scale * rebuilt - im)) / np.max(np.abs(im)))


def nscf_grid(project, step) -> tuple | None:
    """The k-grid of the nscf behind a yambo step's SAVE: its SAVE link to
    p2y, and the pw.x nscf before that (None if not found)."""
    from ..yambopy_ext.qepy.pw_input import read_pw_input
    link = (step.job.links if step.job else {}).get("SAVE", "")
    m = re.match(r"\.\./([^/]+)/", link)
    try:
        p2y = project.step(m.group(1)) if m else None
    except Exception:                                   # noqa: BLE001 - not a step of the project
        p2y = None
    for before in (p2y.after if p2y else []):
        try:
            nscf = project.step(before)
        except Exception:                               # noqa: BLE001
            continue
        for run in (nscf.job.runs if nscf.job else []):
            path = nscf.folder / run.input if run.input else None
            if run.program == "qe" and path is not None and path.is_file():
                try:
                    k = read_pw_input(path.read_text(encoding="utf-8", errors="replace")).k_points()
                except Exception:                       # noqa: BLE001 - not readable: no grid
                    return None
                return tuple(k.grid) if k is not None and k.kind == "automatic" and k.grid else None
    return None


def _label(step_id: str, grid, r: StepResults | None) -> str:
    parts = [step_id]
    if grid:
        parts.append("×".join(str(n) for n in grid))
    if r is not None and r.energies_from == "QP":
        parts.append("GW")
    elif r is not None and r.energies_from == "DFT + scissor":
        parts.append(f"scissor +{r.scissor:.2f} eV")
    elif r is not None and r.energies_from == "DFT":
        parts.append("DFT")
    return " · ".join(parts)


def bse_steps(project) -> list:
    """The steps with a downloaded BSE at Q = 0 (its excitons, or a Haydock
    spectrum), in the project's order."""
    from .project import OUTPUTS_DIR
    return [s for s in project.steps
            if any(_q_number(p)[1] == 1 for p in bse_databases(s.folder / OUTPUTS_DIR))
            or haydock_spectrum(s.folder / OUTPUTS_DIR) is not None]


def step_spectrum(project, step) -> Spectrum:
    """A BSE step's spectrum, fitted to its ε₂ file when downloaded."""
    from .project import OUTPUTS_DIR
    outputs = step.folder / OUTPUTS_DIR
    dbs = [p for p in bse_databases(outputs) if _q_number(p)[1] == 1]
    hay = haydock_spectrum(outputs)
    if not dbs and hay is None:
        raise SpectrumError(f"{step.id}: no BSE downloaded (Get results, once it has run)")
    ex = read_excitons(dbs[0]) if dbs else Excitons(np.zeros(0), np.zeros(0))
    try:
        r = next(iter(project_results(project, [step])), None)
    except ResultsError:
        r = None
    mode = bse_mode(step)
    s = Spectrum(step.id, _label(step.id, nscf_grid(project, step), r), ex, results=r)
    if hay is not None and (not dbs or ("s" in mode and "d" not in mode)):
        # only the lowest excitons (SLEPc), or none: the spectrum is Haydock's
        w, im, eta = read_eps(hay)
        s.haydock, s.eps = (w, im), hay
        s.label += " · Haydock"
        s.notes.append("Haydock's spectrum, with yambo's broadening"
                       + (f" ({eta:g} eV)" if eta else "") + ": the window's broadening does not change it"
                       + (f"; the lowest {len(ex.energies)} excitons by SLEPc" if len(ex.energies) else ""))
        return s
    eps = sorted(outputs.glob("o-*.eps_q1_*"))
    if not eps:
        s.notes.append("yambo's ε₂ not downloaded: drawn relative to its highest point")
        return s
    s.eps = eps[-1]                                     # the latest run's (yambo numbers them _01, _02…)
    try:
        w, im, eta = read_eps(s.eps)
        scale, error = fit_scale(ex, w, im, eta or BROADENING_EV)
    except (SpectrumError, OSError) as e:
        s.notes.append(f"yambo's ε₂ not read ({e}): drawn relative to its highest point")
        return s
    s.fit_error = error
    if error <= FIT_TOLERANCE:
        s.scale = scale
    else:
        s.notes.append(f"the excitons give yambo's ε₂ only within {100 * error:.0f} %: drawn relative "
                       "to its highest point")
    return s


def energy_grid(spectra, broadening: float = BROADENING_EV, low: float | None = None,
                high: float | None = None, points: int = POINTS) -> np.ndarray:
    """Energies covering the spectra's excitons."""
    if low is None or high is None:
        ends = []
        for s in spectra:
            if s.haydock is not None:               # where yambo's spectrum is not nothing
                hw, him = s.haydock
                seen = hw[him > 0.01 * him.max()] if him.max() > 0 else hw
                ends += [float(seen.min()), float(seen.max())]
            elif len(s.excitons.energies):
                ends += [float(s.excitons.energies.min()) - 5 * broadening,
                         float(s.excitons.energies.max()) + 5 * broadening]
        ends = ends or [0.0, 10.0]
        low = max(0.0, min(ends)) if low is None else low
        high = max(ends) if high is None else high
    return np.linspace(low, high, points)


@dataclass
class Summary:
    excitons: int
    lowest_bright: float | None      # eV
    below_direct: float | None       # eV under the lowest direct transition
    peaks: list                      # the two strongest, by energy: [Peak]


def summary(s: Spectrum, broadening: float = BROADENING_EV) -> Summary:
    """The spectrum's lowest bright exciton, how far below the lowest direct
    transition it lies (its binding), and its two strongest peaks."""
    from .results import absorption, find_peaks, levels
    e, st = s.excitons.energies, s.excitons.strengths
    top = st.max() if len(st) else 0
    # a degenerate set bright as a whole: how its strength is shared out is arbitrary
    lowest = next((x.energy for x in levels(e, st) if x.bright), None)
    transition = s.results.transition if s.results is not None else None
    if s.haydock is not None:
        peaks = find_peaks(*s.haydock)
    else:
        peaks = find_peaks(*absorption(e, st / top, broadening)) if top > 0 else []
    strongest = sorted(sorted(peaks, key=lambda p: -p.height)[:2], key=lambda p: p.energy)
    return Summary(len(e), lowest, transition - lowest if transition is not None and lowest is not None
                   else None, strongest)


def table(spectra, broadening: float = BROADENING_EV) -> list[str]:
    """One line per spectrum (see `summary`)."""
    width = max([len("spectrum")] + [len(s.label) for s in spectra])        # long labels kept in line
    lines = [f"{'spectrum':<{width}} {'excitons':>8} {'lowest bright':>13} {'below direct':>12}  strongest peaks"]
    for s in spectra:
        m = summary(s, broadening)
        lowest = f"{m.lowest_bright:.2f} eV" if m.lowest_bright is not None else "-"
        below = f"{m.below_direct:.2f} eV" if m.below_direct is not None else "-"
        lines.append(f"{s.label:<{width}} {m.excitons:>8} {lowest:>13} {below:>12}  "
                     + ", ".join(f"{p.energy:.2f} eV" for p in m.peaks))
    return lines


def write_csv(path, spectra, broadening: float = BROADENING_EV, w=None):
    """The spectra on one energy grid: ω, then each one's Im ε (yambo's, or
    relative to its highest point, as the header says)."""
    import csv
    w = energy_grid(spectra, broadening) if w is None else w
    columns = []
    for s in spectra:
        c = s.curve(w, broadening)
        columns.append(c if s.absolute else c / c.max() if c.max() > 0 else c)
    with open(path, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(["energy (eV)"] + [s.label + (" (Im ε)" if s.absolute else " (relative)") for s in spectra])
        for i, x in enumerate(w):
            out.writerow([f"{x:.4f}"] + [f"{c[i]:.6g}" for c in columns])
