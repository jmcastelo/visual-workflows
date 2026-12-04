"""The cluster's nodes as they are now (core/nodes.py): their states in
words, how available each is, per partition, with the user's jobs on them.
From sinfo as recorded on Lynx and Tirant."""

from pathlib import Path

from visual_workflows.core.nodes import jobs_on, nodes_table, partitions, state, summary
from visual_workflows.core.scheduler import Job, JobState, Node
from visual_workflows.core.scheduler.slurm import parse_nodes

DATA = Path(__file__).parent / "data"


def recorded(cluster):
    return parse_nodes((DATA / cluster / "sinfo-nodes.txt").read_text())


def test_states():
    words = {w: state(Node("n", state=w)) for w in ("idle", "mix", "alloc", "drain", "mix-", "idle~",
                                                    "down*", "drng", "weird")}
    assert words["idle"] == ("idle", "free") and words["mix"] == ("partly used", "partly")
    assert words["alloc"] == ("full", "full") and words["drain"] == ("drained", "out")
    assert words["mix-"] == ("partly used (planned for a job)", "partly")
    assert words["idle~"] == ("idle (powered off)", "out")             # takes no job until powered up
    assert words["down*"] == ("down (not responding)", "out") and words["drng"][1] == "out"
    assert words["weird"] == ("weird", "out")                          # unknown: not counted on


def test_partitions_summed():
    lynx = recorded("lynx")
    assert partitions(lynx) == ["total", "magma", "novas", "arqus"]
    assert summary(lynx, "novas") == "novas: 2 of 4 nodes free, 2 partly used; 288 of 384 CPUs free"
    tirant = recorded("tirant")
    assert summary(tirant, "main").endswith("; 54 out of service")    # their idle CPUs not counted free
    assert summary(lynx, "gpu") == "gpu: no nodes"


def test_table_with_the_users_jobs():
    lynx = recorded("lynx")
    jobs = [Job("2001", state=JobState.RUNNING, nodes="novas[03-04]"),
            Job("2002", state=JobState.RUNNING, nodes="novas04"),
            Job("2003", state=JobState.PENDING, nodes="novas02")]               # not there yet
    assert jobs_on(jobs) == {"novas03": ["2001"], "novas04": ["2001", "2002"]}
    t = nodes_table(lynx, jobs, "novas", own_disk=["novas03"])
    titles = [c.title for c in t.columns]
    assert titles[-2:] == ["Your jobs", "Own disk"] and "GPUs" not in titles
    rows = {row[0]: dict(zip(titles, row)) for row in t.rows}
    assert list(rows) == ["novas01", "novas02", "novas03", "novas04"]
    assert rows["novas04"]["Your jobs"] == "2001, 2002" and rows["novas04"]["Partitions"] == "arqus, novas"
    assert rows["novas03"]["Own disk"] == "yes" and rows["novas02"]["Own disk"] is None
    assert rows["novas01"]["Free CPUs"] == 48 and t.text(0, titles.index("Memory (GB)")) == "119"
    assert t.tones == ["waiting", "completed", "completed", "waiting"] and t.columns[2].toned
    assert len(nodes_table(lynx).rows) == 10 and "Own disk" not in [c.name for c in nodes_table(lynx).columns]
