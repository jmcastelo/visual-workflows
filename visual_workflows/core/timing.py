"""Where a step's run time went, from the programs' own reports.

yambo ends its report (r-<job>_<runlevels>) with a "Timing Overview": the
time of each section of the run on its "global" clock, and the total
(`Timing [Min/Max/Average]: 26m-43s/...`, the max over the MPI tasks).
pw.x ends its output with a table of routines, `PWSCF : 4.43s CPU 4.75s
WALL` the total. The largest sections are named in plain words, with their
share: what to speed up (more threads, another solver) is then plain.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# yambo's sections in plain words; the umbrella ones (a section that holds
# another one listed) are left out, so a time is not counted twice
YAMBO_SECTIONS = {
    "SERIAL_HERMITIAN_diagonalization": "diagonalising the BSE matrix",
    "PARALLEL_HERMITIAN_diagonalization": "diagonalising the BSE matrix (ScaLAPACK)",
    "SERIAL_diagonalization": "diagonalising the BSE matrix",
    "PARALLEL_diagonalization": "diagonalising the BSE matrix (ScaLAPACK)",
    "Slepc Solver": "the lowest excitons (SLEPc)",
    "Haydock solver": "the spectrum (Haydock)",
    "X T_space Kernel": "the BSE kernel",
    "T_space CORR Osc.": "the kernel's oscillators",
    "GW(ppa)": "the GW self-energy (plasmon pole)",
    "GW(real-axis)": "the GW self-energy (real axis)",
    "GW(mpa)": "the GW self-energy (multipole)",
    "Xo (procedure)": "the screening (response function)",
    "X (procedure)": "the screening (inversion)",
    "HF": "the exchange self-energy",
    "Dipoles": "the dipoles",
    "WF_load_FFT": "loading the wave functions",
    "io_BS": "writing the BSE kernel",
    "io_BSS_diago": "writing the excitons",
    "io_X": "writing the screening",
}
UMBRELLAS = {"Diago Solver", "LINEAR ALGEBRA", "BSE matrix filling"}
SHOWN = 3                            # sections named
LEAST_SHARE = 0.03                   # smaller ones are not worth naming


@dataclass
class RunTiming:
    program: str                     # "yambo", "pw.x"
    source: Path
    total: float                     # seconds
    sections: list = field(default_factory=list)   # [(name in words, seconds)], largest first
    note: str = ""

    def text(self) -> str:
        if self.note:
            return f"{self.program} ran {duration(self.total)}; {self.note}"
        parts = [f"{share(s, self.total)} {name} ({duration(s)})" for name, s in self.sections[:SHOWN]
                 if self.total > 0 and s / self.total >= LEAST_SHARE]
        return f"{self.program} ran {duration(self.total)}" + (": " + ", ".join(parts) if parts else "")


def share(seconds: float, total: float) -> str:
    return f"{100 * seconds / total:.0f} %"


def duration(seconds: float) -> str:
    """4.8 s, 7 min 13 s, 2 h 05 min."""
    if seconds < 60:
        return f"{seconds:.1f} s" if seconds < 10 else f"{seconds:.0f} s"
    m, s = divmod(round(seconds), 60)
    if m < 60:
        return f"{m} min {s:02d} s"
    h, m = divmod(m, 60)
    return f"{h} h {m:02d} min"


def yambo_seconds(text: str) -> float | None:
    """yambo's times: 0.0102s, 433.0633s, 25m-32s, 1h-02m-03s, 1d-02h-03m."""
    text = text.strip()
    if not re.fullmatch(r"(\d+(\.\d+)?[dhms]-?)+", text):
        return None
    total = 0.0
    for number, unit in re.findall(r"(\d+(?:\.\d+)?)([dhms])", text):
        total += float(number) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[unit]
    return total


def read_yambo_report(path) -> RunTiming | None:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    # one such line closes each part of the run; the last one, after "Game Over", the whole
    found = list(re.finditer(r"Timing\s+\[Min/Max/Average\]:\s*(\S+)/(\S+)/(\S+)", text))
    if not found:
        return None
    m = found[-1]
    total = yambo_seconds(m.group(2))
    if total is None:
        return None
    sections = []
    overview = re.search(r"Timing Overview.*?Clock: global(.*?)(?:\n\s*Clock:|\[\d+\] Memory Overview|\Z)",
                         text, re.S)
    for line in (overview.group(1).splitlines() if overview else []):
        # one task: "name : 25m-32s CPU"; several: "name : 6m-12s P2 [MAX] ... P1 [min]", the max first
        sm = re.match(r"\s*(.+?)\s*:\s*(\S+)\s+(?:CPU|P\d+)", line)
        if not sm or sm.group(1) in UMBRELLAS:
            continue
        seconds = yambo_seconds(sm.group(2))
        if seconds is not None:
            name = sm.group(1)
            if name not in YAMBO_SECTIONS and name.endswith("(REDUX)"):
                # the tasks' pieces gathered over MPI, within the section named: the
                # slowest task's time, so waits for the others (a locked write) count
                name = f"gathering {name.removesuffix('(REDUX)').strip()} across the MPI tasks (waits included)"
            sections.append((YAMBO_SECTIONS.get(name, name), seconds))
    merged: dict[str, float] = {}
    for name, seconds in sections:                       # two names for one thing
        merged[name] = merged.get(name, 0.0) + seconds
    return RunTiming("yambo", path, total, sorted(merged.items(), key=lambda x: -x[1]))


PW_SECTIONS = {"electrons": "the self-consistent loop", "c_bands": "the bands (diagonalisation)",
               "init_run": "starting up", "forces": "forces", "stress": "stress",
               "wfcinit": "the starting wave functions"}


def read_pw_output(path) -> RunTiming | None:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r"^\s*PWSCF\s*:.*?([\d.]+)s WALL", text, re.M)
    if not m:
        return None
    total = float(m.group(1))
    sections = []
    for name in ("electrons", "c_bands", "init_run", "forces", "stress"):
        sm = re.search(rf"^\s*{name}\s*:.*?([\d.]+)s WALL", text, re.M)
        if sm:
            sections.append((PW_SECTIONS[name], float(sm.group(1))))
    # c_bands is inside electrons for an scf; alone for nscf and bands
    names = [n for n, _ in sections]
    if PW_SECTIONS["electrons"] in names and PW_SECTIONS["c_bands"] in names:
        e = dict(sections)[PW_SECTIONS["electrons"]]
        c = dict(sections)[PW_SECTIONS["c_bands"]]
        if c <= e + 0.01:
            sections = [x for x in sections if x[0] != PW_SECTIONS["c_bands"]]
    return RunTiming("pw.x", path, total, sorted(sections, key=lambda x: -x[1]))


# A report counts as the latest job's when written between its start and end
# (downloads keep the cluster's file times), within this slack
CLOCK_SLACK = 120


def _of_latest_job(step, path: Path) -> bool:
    j = step.latest
    if j is None or j.started is None or j.ended is None:
        return True                              # nothing to tell by: take it
    t = path.stat().st_mtime
    return j.started.timestamp() - CLOCK_SLACK <= t <= j.ended.timestamp() + CLOCK_SLACK


def step_timings(step) -> list[RunTiming]:
    """The timings of a step's runs, from its downloaded outputs: each yambo
    run's report, each pw.x run's output file, written by the step's latest
    job (an earlier job's, still there, would tell another run's time). When
    the latest job's are not downloaded: its run time from its record, the
    sections unknown."""
    from .project import OUTPUTS_DIR
    outputs = step.folder / OUTPUTS_DIR
    if step.job is None or not outputs.is_dir():
        return []
    found = []
    missing = False
    for run in step.job.runs:
        if run.program == "qe" and run.executable == "pw":
            out = run.output_file or (Path(run.input).stem + ".out" if run.input else "")
            candidates = [outputs / out] if out else []
            candidates += sorted(outputs.glob("*.out"), key=lambda p: p.stat().st_mtime, reverse=True)
            for c in candidates:
                t = read_pw_output(c) if c.is_file() and _of_latest_job(step, c) else None
                if t is not None:
                    found.append(t)
                    break
            else:
                missing = missing or bool(candidates)
        elif run.yambo_style and run.executable == "yambo":
            stem = f"r-{Path(run.jobs[0]).name}_" if run.jobs else "r_"
            reports = sorted(outputs.glob(f"{stem}*"), key=lambda p: p.stat().st_mtime, reverse=True)
            for r in reports:
                t = read_yambo_report(r) if _of_latest_job(step, r) else None
                if t is not None:
                    found.append(t)
                    break
            else:
                missing = missing or bool(reports)
    if missing and not found and job_seconds(step) is not None:
        found.append(RunTiming("the job", outputs, job_seconds(step), [],
                               note="its report not downloaded (Get results brings it)"))
    return found


def job_seconds(step) -> float | None:
    """The latest job's time from start to end, as recorded."""
    j = step.latest
    if j is None or j.started is None or j.ended is None:
        return None
    return (j.ended - j.started).total_seconds()
