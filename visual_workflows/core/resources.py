"""A job's resources changed on several steps at once, and resource presets:
named sets of them kept in the cluster's profile (BSE on novas03: 4 tasks ×
6 threads, 32G, that node). A preset holds only the fields it sets; applied,
the others stay as each step has them."""

from __future__ import annotations

from dataclasses import replace

from .jobspec import JobSpec, memory_mb, node_names, parse_duration, UNLIMITED

# The job's fields a preset or a change of several steps can set, in the
# order the windows show them
FIELDS = ("partition", "nodes", "tasks_per_node", "cpus_per_task", "memory", "time", "nodelist",
          "qos", "account")
LABELS = {"partition": "Partition", "nodes": "Nodes", "tasks_per_node": "MPI tasks per node",
          "cpus_per_task": "Threads per task", "memory": "Memory", "time": "Time",
          "nodelist": "Nodes to use", "qos": "QOS", "account": "Account"}
INTEGERS = ("nodes", "tasks_per_node", "cpus_per_task")


class ResourcesError(ValueError):
    """A change or a preset that cannot be applied as given."""


def checked(values: dict) -> dict:
    """The values, checked and in their types: integers ≥ 1, a memory and a
    time Slurm reads, the node list as a list of names. Raises ResourcesError."""
    out = {}
    for key, value in values.items():
        if key not in FIELDS:
            raise ResourcesError(f"{key!r} is not a job resource (one of {', '.join(FIELDS)})")
        if key in INTEGERS:
            try:
                number = int(value)
            except (TypeError, ValueError):
                raise ResourcesError(f"{LABELS[key]}: {value!r} is not a whole number") from None
            if isinstance(value, bool) or number < 1:
                raise ResourcesError(f"{LABELS[key]}: at least 1")
            out[key] = number
        elif key == "nodelist":
            words = value.replace(",", " ").split() if isinstance(value, str) else list(value)
            if not all(isinstance(w, str) for w in words):
                raise ResourcesError("Nodes to use: names")
            node_names(words)                       # Slurm's ranges readable
            out[key] = words
        else:
            if not isinstance(value, str):
                raise ResourcesError(f"{LABELS[key]}: {value!r} is not text")
            value = value.strip()
            if key == "memory" and value and memory_mb(value) is None:
                raise ResourcesError(f"Memory: {value!r} is not a size Slurm reads (60G, 4000M)")
            if key == "time" and value and value.upper() not in UNLIMITED:
                try:
                    parse_duration(value)
                except ValueError:
                    raise ResourcesError(f"Time: {value!r} is not a duration Slurm reads "
                                         "(12:00:00, 2-00:00:00)") from None
            out[key] = value
    return out


def applied(job: JobSpec, values: dict) -> JobSpec:
    """The job with these resources set, the rest as it was."""
    return replace(job, **{k: (list(v) if k == "nodelist" else v) for k, v in checked(values).items()})


def current(steps) -> dict[str, list]:
    """Each field's values over the steps with a job description, each once,
    in the steps' order (one value: they all share it)."""
    out = {key: [] for key in FIELDS}
    for step in steps:
        if step.job is None:
            continue
        for key in FIELDS:
            value = getattr(step.job, key)
            value = list(value) if key == "nodelist" else value
            if value not in out[key]:
                out[key].append(value)
    return out


def set_resources(project, steps, values: dict, profile=None) -> list:
    """These resources set on each step (others as they were), its script
    written again if the profile is given. Refused, before any change, for a
    step without a job description or with a hand-edited script, or a queued
    or running one (its job keeps what it was submitted with). Returns the
    steps changed."""
    values = checked(values)
    if not values:
        raise ResourcesError("nothing to change")
    own = [s.id for s in steps if s.job is None]
    edited = [s.id for s in steps if s.job is not None and s.script_edited]
    active = [s.id for s in steps if s.active]
    for ids, why in ((own, "run their own script: edit it"),
                     (edited, "have a script edited by hand: Edit… each, to keep or drop the edits"),
                     (active, "are queued or running: cancel first, or change them after")):
        if ids:
            raise ResourcesError(f"{', '.join(ids)} {why}")
    for step in steps:
        project.update_job_step(step, applied(step.job, values), profile=profile)
    return list(steps)


# -- presets ------------------------------------------------------------------------------

def presets(profile) -> dict[str, dict]:
    """The profile's presets, by name: each the fields it sets."""
    return dict(getattr(profile, "presets", {}) or {})


def save_preset(profile, name: str, values: dict) -> dict:
    """A preset added or replaced in the profile (saved by the caller)."""
    name = name.strip()
    if not name:
        raise ResourcesError("a preset needs a name")
    values = checked(values)
    if not values:
        raise ResourcesError("a preset sets at least one resource")
    profile.presets = {**presets(profile), name: values}
    return values


def remove_preset(profile, name: str):
    if name not in presets(profile):
        raise ResourcesError(f"No preset {name!r} for {profile.name}")
    profile.presets = {k: v for k, v in presets(profile).items() if k != name}


def preset(profile, name: str) -> dict:
    found = presets(profile)
    if name not in found:
        raise ResourcesError(f"No preset {name!r} for {profile.name or 'the cluster'} (presets: "
                             f"{', '.join(found) or 'none'})")
    return found[name]


def describe(values: dict) -> str:
    """A preset or change in a line: 4 tasks × 6 threads, 32G, on novas03."""
    parts = []
    if "partition" in values:
        parts.append(values["partition"] or "the default partition")
    if "nodes" in values:
        parts.append(f"{values['nodes']} node{'s' if values['nodes'] != 1 else ''}")
    t, c = values.get("tasks_per_node"), values.get("cpus_per_task")
    if t is not None and c is not None:
        parts.append(f"{t} task{'s' if t != 1 else ''} × {c} thread{'s' if c != 1 else ''}")
    elif t is not None:
        parts.append(f"{t} task{'s' if t != 1 else ''} per node")
    elif c is not None:
        parts.append(f"{c} thread{'s' if c != 1 else ''} per task")
    if values.get("memory"):
        parts.append(values["memory"])
    if "time" in values:
        parts.append(values["time"] or "the partition's time")
    if "nodelist" in values:
        parts.append(f"on {' '.join(values['nodelist'])}" if values["nodelist"] else "on any node")
    for key in ("qos", "account"):
        if key in values:
            parts.append(f"{LABELS[key]} {values[key] or 'the profile’s'}")
    return ", ".join(parts)
