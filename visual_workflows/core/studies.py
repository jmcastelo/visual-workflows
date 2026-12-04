"""Convergence studies: one yambo variable over several values, a step for
each value (a copy of a base step, its input changed in that one place), and
a result read back from each (task 1's reader) against the value.

The order to study the variables in and the tolerances are decision 7
(docs/expert-questions.md): Yambo's tutorials' order, and 0.05 eV on gaps
and exciton energies, 0.1 eV on peak positions. Studies are yambo's for
now (GW and BSE steps, which share a SAVE): a study of the k-grid or the
nscf's bands would copy the whole chain below its value.

A study is kept in project.toml (`[[studies]]`: name, base step, variable,
values, unit, steps), its steps as any other: submitted, followed and
downloaded with the rest (`vwf project submit`, `get --for-excitons`).
"""

from __future__ import annotations

import itertools
import re
from dataclasses import asdict, dataclass, field

from .project import ProjectError
from .results import ResultsError, project_results

# Band ranges given as their last band ("30") or both ("1:30")
BAND_BLOCKS = {"bndsrnxp": "BndsRnXp", "gbndrnge": "GbndRnge", "bndsrnxs": "BndsRnXs",
               "bsebands": "BSEBands", "bndsrnxd": "BndsRnXd"}
# Variables worth scanning, with the unit a value takes when the input has none
SUGGESTED = {"NGsBlkXp": "Ry", "NGsBlkXs": "Ry", "BSENGexx": "Ry", "BSENGBlk": "Ry",
             "EXXRLvcs": "Ry", "BndsRnXp": "", "GbndRnge": "", "BndsRnXs": "", "BSEBands": ""}

# What is read back from each step: (description, from a StepResults)
QUANTITIES = {
    "gw-gap": ("the GW gap on the grid (eV)",
               lambda r: r.qp.indirect[1].value if r.qp and r.qp.indirect else None),
    "gw-direct": ("the GW lowest direct transition (eV)",
                  lambda r: r.qp.direct[1].value if r.qp and r.qp.direct else None),
    "bse-lowest": ("the lowest exciton (eV)", lambda r: r.bse[0].lowest if r.bse else None),
    "bse-bright": ("the lowest bright exciton (eV)", lambda r: r.bse[0].lowest_bright if r.bse else None),
    "bse-peak": ("the strongest absorption peak (eV)",
                 lambda r: max(r.bse[0].peaks, key=lambda p: p.height).energy
                 if r.bse and r.bse[0].peaks else None),
    # The strongest can swap between two peaks of about the same height (Si's E1
    # and E2), a jump that is no change; the first strong one follows one peak
    "bse-first-peak": ("the first strong absorption peak (eV): the lowest at least half the highest",
                       lambda r: _first_strong_peak(r.bse[0].peaks) if r.bse else None),
    # From the job's record, not from downloaded results: any study's cost, a
    # resources study's answer
    "time": ("the run time (s)", None),
}
# A resources study's variables: the job's, not the input's; its copies
# differ in them only, and the time each took is read back
RESOURCES = {"threads": ("cpus_per_task", "OpenMP threads per MPI task"),
             "tasks": ("tasks_per_node", "MPI tasks per node"),
             # the same cores shared out differently: TASKSxTHREADS (4x4)
             "layout": (None, "MPI tasks per node × threads per task (TASKSxTHREADS)")}
# Within this of the fastest, more cores are not worth taking from other jobs
SPEED_TOLERANCE = 0.10
FIRST_PEAK_SHARE = 0.5


def _first_strong_peak(peaks) -> float | None:
    strong = [p for p in peaks if p.height >= FIRST_PEAK_SHARE]
    return min(strong, key=lambda p: p.energy).energy if strong else None



# Changes this small count as converged, by quantity (decision 7): energies to
# 0.05 eV, a peak's position, which its broadening blurs, to 0.1 eV
TOLERANCES_EV = {"time": SPEED_TOLERANCE, "gw-gap": 0.05, "gw-direct": 0.05, "bse-lowest": 0.05, "bse-bright": 0.05, "bse-peak": 0.1,
                 "bse-first-peak": 0.1}
TOLERANCE_EV = 0.05                  # for a quantity not listed

# The order to converge the variables in (decision 7, Yambo's tutorials): each
# study made with the variables before it already converged. (variable, why)
ORDER = {
    "gw": [
        ("EXXRLvcs", "the exchange's G-vectors (Hartree–Fock): cheap, converged first"),
        ("NGsBlkXp", "the screening's size; its bands (BndsRnXp) go with it: raise one, "
                     "then check the other again"),
        ("BndsRnXp", "the screening's bands, with NGsBlkXp"),
        ("GbndRnge", "the self-energy's bands: the slowest to converge; the terminator "
                     "(GTermKind = \"BG\") makes it faster"),
    ],
    "bse": [
        ("k-grid", "the k-grid first, the BSE's largest effect: the nscf's grid, a new chain per "
                   "grid (not a study)"),
        ("BSENGexx", "the exchange's G-vectors"),
        ("NGsBlkXs", "the static screening's size (BSENGBlk follows it); its bands BndsRnXs with it"),
        ("BSEBands", "the bands: enough for the excitons you look at, whole degenerate sets at "
                     "the gap's edges (vwf project bands --fit)"),
    ],
}


class StudyError(ProjectError):
    pass


@dataclass
class Study:
    name: str
    base: str                        # the step copied
    variable: str                    # as yambo spells it
    values: list                     # as given: "3", "1:30"
    unit: str = ""
    steps: list = field(default_factory=list)
    added: list = field(default_factory=list, compare=False)   # the steps this call made

    def to_table(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v != "" and k != "added"}


def tolerance_of(quantity: str) -> float:
    return TOLERANCES_EV.get(quantity, TOLERANCE_EV)


def kind_of(step) -> str | None:
    """"gw" or "bse" for a GW or BSE step (by its yambo run's runlevels)."""
    from ..yambopy_ext.io.yambo_input import read_yambo_input
    try:
        _, run = _yambo_run(step)
        flags = {f.lower() for f in read_yambo_input(
            (step.folder / run.input).read_text(encoding="utf-8")).flags}
    except (StudyError, OSError, ValueError):
        return None
    if "gw0" in flags:
        return "gw"
    if flags & {"bse", "bss"}:
        return "bse"
    return None


def next_in_order(project, base: str) -> tuple[str, str] | None:
    """The first variable of the recommended order not studied yet from
    `base` (or a copy of it), as (variable, why); None when all are."""
    step = project.step(base)
    kind = kind_of(step)
    if kind is None:
        return None
    done = {s.variable.lower() for s in studies(project) if s.base == base or base in s.steps}
    for variable, why in ORDER[kind]:
        if variable != "k-grid" and variable.lower() not in done:
            return variable, why
    return None


def order_lines(kind: str) -> list[str]:
    return [f"  {i}. {v}: {why}" for i, (v, why) in enumerate(ORDER[kind], 1)]


def studies(project) -> list[Study]:
    return [Study(**{k: d[k] for k in ("name", "base", "variable", "values", "unit", "steps") if k in d})
            for d in project._raw.get("studies", [])]


def study(project, name: str) -> Study:
    """The study so named, or named so after its chain's tag (screening for
    k6-screening) when only one is."""
    found = studies(project)
    for s in found:
        if s.name == name:
            return s
    tags = {c.tag for c in project.chains()}
    short = [s for s in found if any(s.name == f"{t}-{name}" for t in tags)]
    if len(short) == 1:
        return short[0]
    if short:
        raise StudyError(f"Several studies are named {name!r} after their chain's tag: "
                         f"{', '.join(s.name for s in short)} (give the one meant)")
    raise StudyError(f"No study {name!r} in {project.name} (studies: "
                     f"{', '.join(s.name for s in studies(project)) or 'none'})")


# -- changing an input in one place ------------------------------------------------------

def _number(text: str):
    value = float(text)
    return int(value) if value.is_integer() and "." not in text else value


def set_in_text(text: str, name: str, value: str, unit: str = "") -> str:
    """The input `text` with `name` set to `value`, its other lines (yambo's
    descriptions) as they were. A band range block takes "LAST" (its first
    row's last band) or "FIRST:LAST"; a variable a number, its unit kept
    (else `unit`). Added at the end when the input lacks it."""
    lines = text.splitlines()
    lower = name.lower()
    if lower in BAND_BLOCKS:
        parts = re.split(r"[:\-]", value.strip()) if re.fullmatch(r"\s*\d+\s*[:\-]\s*\d+\s*", value) else [value]
        for i, line in enumerate(lines):
            m = re.match(r"\s*%\s*(\w+)", line)
            if m and m.group(1).lower() == lower and i + 1 < len(lines):
                row = lines[i + 1]
                cells = [c.strip() for c in row.split("#", 1)[0].split("|")]
                cells = [c for c in cells if c]
                if len(parts) == 2:
                    cells[:2] = [str(int(parts[0])), str(int(parts[1]))]
                else:
                    cells[-1] = str(int(parts[0]))
                lines[i + 1] = " " + " | ".join(cells) + " |"
                return "\n".join(lines) + "\n"
        first, last = (parts if len(parts) == 2 else ("1", parts[0]))
        return "\n".join(lines + [f"% {BAND_BLOCKS[lower]}", f" {int(first)} | {int(last)} |", "%"]) + "\n"
    number = _number(value)
    for i, line in enumerate(lines):
        m = re.match(r"(\s*)(\w+)(\s*=\s*)([^#]*?)(\s*)(#.*)?$", line)
        if m and m.group(2).lower() == lower:
            old = m.group(4).split()
            kept = old[1] if len(old) > 1 else unit
            new = f"{m.group(1)}{m.group(2)}{m.group(3)}{f'{number} {kept}'.strip()}"
            if m.group(6):                           # yambo's description, kept in its column
                column = len(line) - len(m.group(6))
                new = new + " " * max(1, column - len(new)) + m.group(6)
            lines[i] = new
            return "\n".join(lines) + "\n"
    return "\n".join(lines + [f"{name}= {f'{number} {unit}'.strip()}"]) + "\n"


# -- making a study ----------------------------------------------------------------------

def _yambo_run(step):
    for i, run in enumerate(step.job.runs if step.job else [], 1):
        if run.program == "yambo" and run.executable == "yambo" and run.input:
            return i, run
    raise StudyError(f"{step.id} has no yambo run with an input to change (a GW or BSE step)")


def _label(value: str) -> str:
    return re.sub(r"[^\w.]+", "-", value.strip()).strip("-")


def add_study(project, base: str, variable: str, values: list[str], name: str | None = None,
              unit: str | None = None, profile=None, version=None) -> Study:
    """A study: a step per value, copied from `base` with `variable` set.
    A study of the same step and variable (by name) takes the new values
    instead, its steps kept in the values' order, if the step has not been
    edited since its copies were made (they would differ in more than the
    variable)."""
    from ..yambopy_ext.io.yambo_input import read_yambo_input
    from ..yambopy_ext.io.yambo_variables import canonical_name
    step = project.step(base)
    if step.job is None:
        raise StudyError(f"{step.id} runs its own script: a study copies a job description")
    if variable.strip().lower() in RESOURCES:
        return _add_resources_study(project, step, variable.strip().lower(), values, name, profile)
    _, run = _yambo_run(step)
    spelled = canonical_name(variable, version)
    if spelled is None:
        raise StudyError(f"yambo{f' {version}' if version else ''} reads no variable {variable!r}")
    values = [str(v).strip() for v in values if str(v).strip()]
    named = name is not None
    name, existing = study_for(project, step.id, spelled, name)
    if len(values) < (1 if existing else 2):
        raise StudyError("a study needs at least two values" if not existing else "no values")
    if len(set(values)) != len(values):
        raise StudyError("the values repeat")
    is_block = spelled.lower() in BAND_BLOCKS
    for v in values:
        ok = re.fullmatch(r"\d+(\s*[:\-]\s*\d+)?", v) if is_block else re.fullmatch(r"[0-9.eE+-]+", v)
        if not ok:
            raise StudyError(f"{v!r} is not a value for {spelled}"
                             + (" (a last band, or FIRST:LAST)" if is_block else " (a number)"))
        if not is_block:
            try:
                float(v)
            except ValueError:
                raise StudyError(f"{v!r} is not a number") from None
    text = (step.folder / run.input).read_text(encoding="utf-8")
    inp = read_yambo_input(text)
    if not is_block:
        old = inp.variable(spelled)
        unit = unit if unit is not None else (old.unit if old is not None and old.unit else
                                              SUGGESTED.get(spelled, ""))
    if existing is not None:
        if existing.base != step.id or existing.variable != spelled:
            raise StudyError(f"a study {name!r} exists already, of {existing.variable} on "
                             f"{existing.base} (--name)")
        again = [v for v in values if v in existing.values]
        if again:
            raise StudyError(f"the study {name!r} has {', '.join(again)} already")
        if named and edited_since(project, existing):
            raise StudyError(f"{existing.base} has been edited since the study {name!r} was made: new "
                             f"copies would differ from its steps in more than {spelled}. Make a new "
                             "study with all the values (another name)")
        unit = existing.unit
    in_chain = project.chain_of(step.id)
    chain = in_chain.tag if in_chain else None
    made = []
    try:
        for v in values:
            copy = project.add_job_step(f"{_unprefixed(name, chain)}-{_label(v)}", step.job,
                                        [step.folder / f for f in step.inputs()], after=list(step.after),
                                        chain=chain)
            path = copy.folder / run.input
            path.write_text(set_in_text(text, spelled, v, unit or ""), encoding="utf-8")
            if profile is not None:
                copy.write_script(profile)
            made.append(copy.id)
    except Exception:
        _remove_steps(project, made)
        raise
    if existing is None:
        s = Study(name, step.id, spelled, values, unit or "", made)
        project._raw.setdefault("studies", []).append(s.to_table())
    else:
        pairs = sorted(zip(existing.values + values, existing.steps + made), key=lambda p: _x(p[0]))
        s = Study(name, step.id, spelled, [v for v, _ in pairs], unit or "", [i for _, i in pairs])
        table = next(d for d in project._raw["studies"] if d.get("name") == name)
        table.update(values=s.values, steps=s.steps)
    project.save()
    s.added = made
    return s


STUDY_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+_-]*")


def study_for(project, base: str, variable: str, name: str | None = None) -> tuple[str, Study | None]:
    """The study new values of `variable` on step `base` go to: (its name,
    the study they join, or None for a new one). Given a name, that study
    (with the chain's tag in front, for a step in a chain);
    else STEP-VARIABLE, or -2, -3… past studies of another step or made
    before the step was edited (their copies would differ in more)."""
    by_name = {s.name: s for s in studies(project)}
    step = project.step(base)
    in_chain = project.chain_of(step.id)
    if name is not None:
        name = name.strip()
        if not STUDY_NAME.fullmatch(name):
            raise StudyError(f"{name!r} is not a study's name: letters, digits and . + _ -, "
                             "starting with a letter or digit (it is part of its copies' folders)")
        # in a chain, with its tag in front as the default names have it (k12b-bse-layout):
        # unique across the project; a name given with it, or of a study so named, as it is
        if in_chain and not name.startswith(f"{in_chain.tag}-") and name not in by_name:
            name = f"{in_chain.tag}-{name}"
        return name, by_name.get(name)
    first = (f"{in_chain.tag}-" if in_chain else "") + f"{step.name}-{variable}"
    for n in itertools.count(1):
        candidate = first if n == 1 else f"{first}-{n}"
        s = by_name.get(candidate)
        if s is None:
            return candidate, None
        if s.base == step.id and s.variable == variable and not edited_since(project, s):
            return candidate, s


def _add_resources_study(project, step, variable: str, values, name, profile) -> Study:
    """Copies of a step that differ only in their job's threads or tasks."""
    from dataclasses import replace
    values = [str(v).strip() for v in values if str(v).strip()]
    named = name is not None
    name, existing = study_for(project, step.id, variable, name)
    if len(values) < (1 if existing else 2):
        raise StudyError("a study needs at least two values" if not existing else "no values")
    if len(set(values)) != len(values):
        raise StudyError("the values repeat")
    for v in values:
        pattern = r"[1-9]\d*x[1-9]\d*" if variable == "layout" else r"[1-9]\d*"
        if not re.fullmatch(pattern, v):
            raise StudyError(f"{v!r} is not a number of {RESOURCES[variable][1]}"
                             if variable != "layout" else f"{v!r} is not TASKSxTHREADS (4x4)")
    if existing is not None:
        again = [v for v in values if v in existing.values]
        if again:
            raise StudyError(f"the study {name!r} has {', '.join(again)} already")
        if named and edited_since(project, existing):
            raise StudyError(f"{existing.base} has been edited since the study {name!r} was made "
                             "(another name)")
    in_chain = project.chain_of(step.id)
    chain = in_chain.tag if in_chain else None
    field_name = RESOURCES[variable][0]
    made = []
    try:
        for v in values:
            if variable == "layout":
                tasks, threads = (int(x) for x in v.split("x"))
                job = replace(step.job, tasks_per_node=tasks, cpus_per_task=threads)
            else:
                job = replace(step.job, **{field_name: int(v)})
            copy = project.add_job_step(f"{_unprefixed(name, chain)}-{v}", job,
                                        [step.folder / f for f in step.inputs() if f.as_posix() != step.script],
                                        after=list(step.after), chain=chain)
            if profile is not None:
                copy.write_script(profile)
            made.append(copy.id)
    except Exception:
        _remove_steps(project, made)
        raise
    if existing is None:
        s = Study(name, step.id, variable, values, "", made)
        project._raw.setdefault("studies", []).append(s.to_table())
    else:
        pairs = sorted(zip(existing.values + values, existing.steps + made), key=lambda p: _x(p[0]))
        s = Study(name, step.id, variable, [v for v, _ in pairs], "", [i for _, i in pairs])
        table = next(d for d in project._raw["studies"] if d.get("name") == name)
        table.update(values=s.values, steps=s.steps)
    project.save()
    s.added = made
    return s


def edited_since(project, s: Study) -> bool:
    """Whether the study's base has been edited since its copies were made:
    a copy's input is no longer the base's with the variable set (copies
    since removed are skipped); for a resources study, no longer the base's."""
    if s.variable in RESOURCES:
        try:
            base = project.step(s.base)
        except ProjectError:
            return True
        for sid in s.steps:
            try:
                copy = project.step(sid)
            except ProjectError:
                continue
            names = [f for f in base.inputs() if f.as_posix() != base.script]
            return any(not (copy.folder / f).is_file()
                       or (copy.folder / f).read_bytes() != (base.folder / f).read_bytes() for f in names)
        return False
    try:
        base = project.step(s.base)
        _, run = _yambo_run(base)
        text = (base.folder / run.input).read_text(encoding="utf-8")
    except (ProjectError, OSError):
        return True
    for value, sid in zip(s.values, s.steps):
        try:
            copy = (project.step(sid).folder / run.input).read_text(encoding="utf-8")
        except (ProjectError, OSError):
            continue
        return copy != set_in_text(text, s.variable, value, s.unit)
    return False


def remove_study(project, name: str) -> list[str]:
    """A study taken out: its copies' folders deleted here and the steps out
    of the project. Refused while a copy is queued or running, or when
    another step runs after a copy. Returns the copies that had run: their
    folders on the cluster are left as they are."""
    s = study(project, name)
    known = {st.id: st for st in project.steps}
    copies = [known[i] for i in s.steps if i in known]
    active = [c.id for c in copies if c.active]
    if active:
        raise StudyError(f"{', '.join(active)} {'is' if len(active) == 1 else 'are'} queued or running: "
                         "cancel first")
    needing = [st.id for st in project.steps if st.id not in s.steps and set(st.after) & set(s.steps)]
    if needing:
        raise StudyError(f"{', '.join(needing)} run after the study's copies: remove them first")
    ran = [c.id for c in copies if c.jobs]
    _remove_steps(project, [c.id for c in copies])
    project._raw["studies"] = [d for d in project._raw.get("studies", []) if d.get("name") != s.name]
    project.save()
    return ran


def change_study(project, name: str, values: list[str], profile=None, version=None) -> Study:
    """A study's values changed, while none of its copies has run: its copies
    made again from its step as it is now, under the same name."""
    s = study(project, name)
    ran = [i for i in s.steps if any(st.id == i and st.jobs for st in project.steps)]
    if ran:
        raise StudyError(f"{', '.join(ran)} {'has' if len(ran) == 1 else 'have'} run: changing the "
                         "values would lose their results. Add values instead, or remove the study")
    remove_study(project, s.name)
    try:
        return add_study(project, s.base, s.variable, values, name=s.name, unit=s.unit or None,
                         profile=profile, version=version)
    except StudyError:
        add_study(project, s.base, s.variable, s.values, name=s.name, unit=s.unit or None,
                  profile=profile, version=version)                 # as it was
        raise


def _unprefixed(name: str, tag: str | None) -> str:
    """A study's name without its chain's tag (the copies' folders have it already)."""
    return name[len(tag) + 1:] if tag and name.startswith(f"{tag}-") else name


def _remove_steps(project, ids):
    import shutil
    for sid in ids:
        shutil.rmtree(project.step(sid).folder, ignore_errors=True)
    project.forget_steps(ids)


# -- reading it back ---------------------------------------------------------------------

@dataclass
class Point:
    value: str                       # as given
    x: float                         # for plotting: the number, or a band range's last band
    step: str
    state: str                       # its latest job's state, or "not run"
    result: float | None             # None: not downloaded, or not in its results
    change: float | None = None      # from the previous point with a result


@dataclass
class StudyResults:
    study: Study
    quantity: str
    points: list
    converged_at: str | None         # the first value after which every change is within tolerance
    tolerance: float
    errors: list


def default_quantity(results_by_step: dict) -> str:
    if any(r.bse for r in results_by_step.values()):
        return "bse-bright"
    return "gw-gap"


def _x(value: str) -> float:
    if re.fullmatch(r"\d+x\d+", value.strip()):        # a layout, TASKSxTHREADS: by its tasks
        return float(value.split("x")[0])
    numbers = re.findall(r"[0-9.eE+-]+", value)
    try:
        return float(numbers[-1]) if numbers else float("nan")
    except ValueError:
        return float("nan")


def study_results(project, s: Study, quantity: str | None = None,
                  tolerance: float | None = None) -> StudyResults:
    """The quantity read back from each step, against the values; converged
    from the first value whose results, and every later one's, are within
    `tolerance` of the last result (default: the quantity's,
    TOLERANCES_EV)."""
    steps = [project.step(i) for i in s.steps]
    try:
        found = {r.step: r for r in project_results(project, steps)}
    except ResultsError as e:
        found, errors = {}, [str(e)]
    else:
        errors = [e for r in found.values() for e in r.errors]
    if quantity is None and s.variable in RESOURCES:
        quantity = "time"
    if quantity is None:                                # by the step copied, not by what is downloaded
        try:
            kind = kind_of(project.step(s.base))
        except ProjectError:
            kind = None
        quantity = {"bse": "bse-bright", "gw": "gw-gap"}.get(kind) or default_quantity(found)
    if quantity not in QUANTITIES:
        raise StudyError(f"no quantity {quantity!r} (one of {', '.join(QUANTITIES)})")
    read = QUANTITIES[quantity][1]
    if tolerance is None:
        tolerance = tolerance_of(quantity)
    points, previous = [], None
    for value, step in zip(s.values, steps):
        r = found.get(step.id)
        if quantity == "time":
            from .timing import job_seconds
            done = step.latest is not None and step.latest.state.value == "completed"
            y = job_seconds(step) if done else None
        else:
            y = read(r) if r is not None else None
        state = step.latest.state.value if step.latest else "not run"
        p = Point(value, _x(value), step.id, state, y)
        if y is not None and previous is not None:
            p.change = y - previous
        if y is not None:
            previous = y
        points.append(p)
    converged = None if quantity == "time" else converged_from(points, tolerance)
    return StudyResults(s, quantity, points, converged, tolerance, errors)


def speed_lines(sr: StudyResults) -> list[str]:
    """For run times: each value's speed-up over the first and its
    efficiency (the speed-up per core added), the fastest, and from which
    value more cores gain little: within the study's tolerance of the
    fastest, for run times a share (0.1: 10 %, SPEED_TOLERANCE)."""
    timed = [p for p in sr.points if p.result]
    if len(timed) < 2:
        return []
    from .timing import duration
    first, fastest = timed[0], min(timed, key=lambda p: p.result)
    lines = []
    for p in timed[1:]:
        speedup = first.result / p.result
        if sr.study.variable == "layout":            # the same cores: the speed-up says it all
            lines.append(f"  {sr.study.variable} = {p.value}: {speedup:.2f}× as fast as {first.value}")
            continue
        efficiency = speedup / (p.x / first.x) if first.x else float("nan")
        lines.append(f"  {sr.study.variable} = {p.value}: {speedup:.2f}× as fast as {first.value}, "
                     f"{100 * efficiency:.0f} % of what its cores would give")
    if sr.study.variable == "layout":
        lines.append(f"  Fastest: {sr.study.variable} = {fastest.value} (MPI tasks × threads), "
                     f"{duration(fastest.result)}.")
        return lines
    share = sr.tolerance if sr.tolerance > 0 else SPEED_TOLERANCE
    enough = next(p for p in timed if p.result <= fastest.result * (1 + share))
    lines.append(f"  Fastest: {sr.study.variable} = {fastest.value}, {duration(fastest.result)}; within "
                 f"{100 * share:.0f} % of it from {sr.study.variable} = {enough.value} on: "
                 "more cores gain little there, and are free for other jobs.")
    return lines


def converged_from(points, tolerance: float) -> str | None:
    """The first value from which every result is within `tolerance` of the
    last one, the best estimate (what the study's plot shades). Small steps
    are not enough: a sum creeping up by 0.02 eV a step can still end far
    from where it started."""
    with_result = [p for p in points if p.result is not None]
    if len(with_result) < 2:
        return None
    last = with_result[-1].result
    for i, p in enumerate(with_result[:-1]):
        if all(abs(q.result - last) <= tolerance for q in with_result[i:]):
            return p.value
    return None


def report(sr: StudyResults) -> list[str]:
    s = sr.study
    unit = f" ({s.unit})" if s.unit else ""
    lines = [f"{s.name}: {s.variable}{unit} over {', '.join(s.values)}, from {s.base}; "
             f"{QUANTITIES[sr.quantity][0]}"]
    lines.append(f"  {'value':>8}  {'step':<28} {'state':<12} {'result':>9} {'change':>8}")
    from .timing import duration
    for p in sr.points:
        if sr.quantity == "time":                       # run times as times, not seconds to 3 decimals
            result = f"{duration(p.result):>13}" if p.result is not None else f"{'-':>13}"
            change = f"{p.change:+6.0f} s" if p.change is not None else ""
        else:
            result = f"{p.result:9.3f}" if p.result is not None else "        -"
            change = f"{p.change:+8.3f}" if p.change is not None else ""
        lines.append(f"  {p.value:>8}  {p.step:<28} {p.state:<12} {result} {change}")
    have = sum(p.result is not None for p in sr.points)
    if sr.quantity == "time":
        if have < 2:
            lines.append("  Not enough run times yet: submit the steps, and let them complete.")
        lines += speed_lines(sr)
    elif have < 2:
        lines.append("  Not enough results yet: submit the steps, then vwf project get --for-excitons.")
    elif sr.converged_at is not None:
        lines.append(f"  Within {sr.tolerance:g} eV of the last result from {s.variable} = "
                     f"{sr.converged_at} on: converged there.")
    else:
        lines.append(f"  Only the last result is within {sr.tolerance:g} eV of itself: not converged "
                     "over these values (try larger ones).")
    lines += [f"  Not read: {e}" for e in sr.errors]
    return lines
