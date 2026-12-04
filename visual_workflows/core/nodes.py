"""The cluster's nodes as they are now (sinfo): which are free, partly
used, full or out of service, per partition, with the user's own jobs on
them; for choosing where to run (a node list, a partition) before
submitting."""

from __future__ import annotations

from .jobspec import node_names
from .scheduler import JobState
from .tables import Column, Table

# Slurm's node states (sinfo %t, short forms), in words, and how available
# each leaves the node: "free" (no job), "partly" (some CPUs free), "full",
# "out" (takes no new jobs)
STATES = {
    "idle": ("idle", "free"), "mix": ("partly used", "partly"), "alloc": ("full", "full"),
    "comp": ("completing jobs", "full"), "plnd": ("planned for a job", "full"),
    "drain": ("drained", "out"), "drng": ("draining", "out"), "down": ("down", "out"),
    "fail": ("failed", "out"), "failg": ("failing", "out"), "maint": ("maintenance", "out"),
    "resv": ("reserved", "out"), "boot": ("booting", "out"), "futr": ("not yet in service", "out"),
    "inval": ("invalid", "out"), "unk": ("unknown", "out"), "npc": ("not responding", "out"),
    "pow_dn": ("powering down", "out"), "pow_up": ("powering up", "out"), "blocked": ("blocked", "out"),
}
# sinfo's suffixes to a state
FLAGS = {"*": "not responding", "~": "powered off", "#": "powering up", "!": "to power down",
         "%": "powering down", "$": "in a maintenance reservation", "@": "to reboot", "^": "rebooting",
         "-": "planned for a job"}
OUT_FLAGS = set("*~#%$^")


def state(node) -> tuple[str, str]:
    """(the state in words, how available: free, partly, full or out)."""
    word = node.state.strip().lower()
    base = word.rstrip("".join(FLAGS))
    flags = word[len(base):]
    text, available = STATES.get(base, (base or "unknown", "out"))
    if any(f in OUT_FLAGS for f in flags):
        available = "out"
    if flags:
        text += " (" + ", ".join(FLAGS[f] for f in flags) + ")"
    return text, available


# how a state is coloured (gui/theme.py's names): free green, partly amber,
# out red; full in the text's own colour
TONES = {"free": "completed", "partly": "waiting", "full": None, "out": "failed"}


def partitions(nodes) -> list[str]:
    """The partitions the nodes are in, in order of appearance."""
    return list(dict.fromkeys(p for n in nodes for p in n.partitions))


def in_partition(nodes, partition: str | None):
    return [n for n in nodes if not partition or partition in n.partitions]


def summary(nodes, partition: str) -> str:
    """One partition in a line: its free nodes and CPUs, out of all."""
    mine = in_partition(nodes, partition)
    if not mine:
        return f"{partition}: no nodes"
    kinds = [state(n)[1] for n in mine]
    usable = [n for n, k in zip(mine, kinds) if k != "out"]
    free_cpus = sum(n.cpus_idle for n in usable)
    text = (f"{partition}: {kinds.count('free')} of {len(mine)} nodes free, "
            f"{kinds.count('partly')} partly used; {free_cpus} of {sum(n.cpus for n in mine)} CPUs free")
    out = kinds.count("out")
    return text + (f"; {out} out of service" if out else "")


def jobs_on(jobs) -> dict[str, list[str]]:
    """Each node's running jobs (their ids), from their node lists."""
    on: dict[str, list[str]] = {}
    for j in jobs:
        if j.state is not JobState.RUNNING or not j.nodes:
            continue
        for name in node_names(j.nodes):
            on.setdefault(name, []).append(j.id)
    return on


def nodes_table(nodes, jobs=(), partition: str | None = None, own_disk=()) -> Table:
    """The nodes (of `partition`, else all) as a table; `jobs`: the user's,
    named on the nodes they run on; `own_disk`: the nodes with a disk of
    their own for yambo's databases (the profile's node scratch)."""
    on = jobs_on(jobs)
    hyper = any(n.threads_per_core > 1 for n in nodes)
    gpus = any(n.gres for n in nodes)
    columns = [Column("Node"), Column("Partitions"),
               Column("State", tip="Slurm's state, in words: free (no job), partly used, full, or out "
                                   "of service (drained, down…: takes no jobs)"),
               Column("Free CPUs", tip="CPUs no job holds, as Slurm counts them"
                                       + (" (hardware threads: two per core)" if hyper else "")),
               Column("CPUs"),
               Column("Load", "", 1, "The node's load average: about how many CPUs are busy, by anyone"),
               Column("Memory", "GB", 0),
               Column("Free memory", "GB", 0, "As the node's system reports it, whatever jobs hold"),
               Column("Your jobs", tip="Your jobs running on it")]
    if own_disk:
        columns.append(Column("Own disk", tip="Has a disk of its own for yambo's databases "
                                              "(the profile's node scratch)"))
    if gpus:
        columns.append(Column("GPUs", tip="Slurm's generic resources (GRES)"))
    columns[2].toned = True
    table = Table("Nodes", columns)
    for n in in_partition(nodes, partition):
        text, available = state(n)
        row = [n.name, ", ".join(n.partitions), text, n.cpus_idle if available != "out" else 0, n.cpus,
               n.cpu_load, n.memory_mb / 1024 if n.memory_mb else None,
               n.free_memory_mb / 1024 if n.free_memory_mb is not None else None,
               ", ".join(on.get(n.name, [])) or None]
        if own_disk:
            row.append("yes" if n.name in own_disk else None)
        if gpus:
            row.append(n.gres or None)
        table.rows.append(row)
        table.tones.append(TONES[available])
    return table
