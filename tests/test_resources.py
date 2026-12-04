"""A job's resources set on several steps at once, and resource presets in
the cluster's profile (core/resources.py)."""

from datetime import datetime, timezone

import pytest

from test_results import chain
from visual_workflows.core.profile import ClusterProfile, ConnectionSettings
from visual_workflows.core.project import JobRecord
from visual_workflows.core.resources import (ResourcesError, applied, checked, current, describe,
                                             preset, presets, remove_preset, save_preset,
                                             set_resources)
from visual_workflows.core.scheduler import JobState

NOVAS = {"partition": "novas", "tasks_per_node": 4, "cpus_per_task": 6, "memory": "32G",
         "nodelist": ["novas03"]}


def test_checked_values():
    assert checked({"nodes": "2", "nodelist": "novas03, novas04", "memory": " 32G "}) == \
        {"nodes": 2, "nodelist": ["novas03", "novas04"], "memory": "32G"}
    assert checked({"time": "UNLIMITED", "qos": ""}) == {"time": "UNLIMITED", "qos": ""}
    for bad, message in (({"cores": 4}, "not a job resource"), ({"nodes": 0}, "at least 1"),
                         ({"tasks_per_node": "four"}, "whole number"), ({"cpus_per_task": True}, "at least"),
                         ({"memory": "lots"}, "size Slurm reads"), ({"time": "soon"}, "duration")):
        with pytest.raises(ResourcesError, match=message):
            checked(bad)


def test_set_on_several_steps(tmp_path):
    p = chain(tmp_path, gw=True, bse="gw")
    gw, bse = p.step("k6-04-gw"), p.step("k6-05-bse")
    bse.job = applied(bse.job, {"memory": "48G"})
    bse.save()
    before = {s.id: s.job for s in (gw, bse)}
    assert current([gw, bse])["memory"] == [gw.job.memory, "48G"]
    set_resources(p, [gw, bse], {"tasks_per_node": 4, "cpus_per_task": 6, "nodelist": ["novas03"]})
    for s in (gw, bse):
        assert (s.job.tasks_per_node, s.job.cpus_per_task, s.job.nodelist) == (4, 6, ["novas03"])
        assert s.job.memory == before[s.id].memory and s.job.runs == before[s.id].runs   # the rest kept
    assert current([gw, bse])["tasks_per_node"] == [4]
    from visual_workflows.core.project import Project
    again = Project.load(p.path)
    assert again.step("k6-05-bse").job.cpus_per_task == 6 and again.step("k6-05-bse").job.memory == "48G"
    with pytest.raises(ResourcesError, match="nothing to change"):
        set_resources(p, [gw], {})


def test_refused_before_any_change(tmp_path):
    p = chain(tmp_path, gw=True, bse="gw")
    gw, bse = p.step("k6-04-gw"), p.step("k6-05-bse")
    bse.jobs.append(JobRecord("9", datetime.now(timezone.utc), JobState.RUNNING))
    with pytest.raises(ResourcesError, match="k6-05-bse are queued or running"):
        set_resources(p, [gw, bse], {"memory": "64G"})
    assert gw.job.memory != "64G"                                    # nothing changed
    bse.jobs.clear()
    (bse.folder / bse.script).write_text("#!/bin/bash\necho by hand\n")
    bse.script_hash = "sha256:other"
    with pytest.raises(ResourcesError, match="edited by hand"):
        set_resources(p, [gw, bse], {"memory": "64G"})


def test_presets_in_the_profile():
    profile = ClusterProfile(name="Lynx", connection=ConnectionSettings(host="lynx"))
    save_preset(profile, "BSE on novas03", NOVAS)
    save_preset(profile, "short", {"time": "1:00:00"})
    assert list(presets(profile)) == ["BSE on novas03", "short"]
    data = profile.to_dict()
    assert data["presets"]["BSE on novas03"]["nodelist"] == ["novas03"]
    back = ClusterProfile.from_dict(data)
    assert back.presets == profile.presets and preset(back, "short") == {"time": "1:00:00"}
    assert describe(preset(back, "BSE on novas03")) == "novas, 4 tasks × 6 threads, 32G, on novas03"
    remove_preset(back, "short")
    assert list(back.presets) == ["BSE on novas03"]
    with pytest.raises(ResourcesError, match="No preset 'short'"):
        preset(back, "short")
    with pytest.raises(ResourcesError, match="at least one"):
        save_preset(back, "empty", {})
    data["presets"]["broken"] = {"memory": "lots"}                  # a bad one: left out, said
    read = ClusterProfile.from_dict(data)
    assert "broken" not in read.presets and any("preset 'broken' left out" in w for w in read.warnings)
    profile.presets = {}
    assert "presets" not in profile.to_dict()


def test_command_line(tmp_path, capsys):
    from visual_workflows import cli
    from visual_workflows.core.project import Project

    def vwf(*argv):
        code = cli.main(["--profiles", str(tmp_path / "clusters"), *argv])
        out, err = capsys.readouterr()
        return code, out + err

    vwf("clusters", "add", "Local", "--host", "localhost")
    p = chain(tmp_path, gw=True, bse="gw")
    where = ["-C", str(p.path)]
    code, out = vwf("project", "set-resources", "k6-04-gw", "k6-05-bse", "--tasks-per-node", "4",
                    "--cpus-per-task", "6", "--nodelist", "novas03", "--save-preset", "BSE on novas03", *where)
    assert code == 0, out
    assert "Set on k6-04-gw, k6-05-bse: 4 tasks × 6 threads, on novas03" in out
    assert "Saved the preset 'BSE on novas03' for Local" in out
    code, out = vwf("clusters", "presets", "Local")
    assert out.strip() == "BSE on novas03: 4 tasks × 6 threads, on novas03"
    code, out = vwf("project", "set-resources", "k6-01-scf", "--preset", "BSE on novas03",
                    "--cpus-per-task", "2", *where)                                 # given wins
    job = Project.load(p.path).step("k6-01-scf").job
    assert code == 0 and (job.tasks_per_node, job.cpus_per_task, job.nodelist) == (4, 2, ["novas03"])
    code, out = vwf("project", "set-resources", "k6-01-scf", "--memory", "lots", *where)
    assert code != 0 and "size Slurm reads" in out
    code, out = vwf("project", "set-resources", "--memory", "4G", *where)
    assert code != 0 and "the steps to change" in out
    code, out = vwf("clusters", "presets", "Local", "--remove", "BSE on novas03")
    assert code == 0 and "has no presets yet" in vwf("clusters", "presets", "Local")[1]
