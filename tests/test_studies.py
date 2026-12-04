"""Convergence studies: a step per value copied from a GW or BSE step with
one yambo variable changed in place, and a result read back from each."""

import pytest

from test_results import CONDUCTION, VALENCE, chain, outputs, si_qp, write_bse, write_save
from visual_workflows import cli
from visual_workflows.core.project import Project
from visual_workflows.core.studies import (StudyError, add_study, kind_of, next_in_order, report,
                                           set_in_text, studies, study, study_results, tolerance_of)
from visual_workflows.yambopy_ext.io.yambo_input import read_yambo_input

INPUT = """#  Yambo's header
optics                           # [R] Linear Response optical properties
NGsBlkXs= 3.000000         Ry    # [Xs] Response block size
% BSEBands
 3 | 6 |                             # [BSK] Bands range
%
"""


def test_one_line_changed():
    out = set_in_text(INPUT, "NGsBlkXs", "5")
    assert "NGsBlkXs= 5 Ry" in out and "# [Xs] Response block size" in out
    assert out.count("\n") == INPUT.count("\n")
    assert out.index("# [Xs]") - out.rindex("\n", 0, out.index("# [Xs]")) == \
        INPUT.index("# [Xs]") - INPUT.rindex("\n", 0, INPUT.index("# [Xs]"))   # its column kept
    assert read_yambo_input(set_in_text(INPUT, "BSEBands", "8")).block("BSEBands").rows == [[3, 8]]
    assert read_yambo_input(set_in_text(INPUT, "BSEBands", "2:7")).block("BSEBands").rows == [[2, 7]]
    added = read_yambo_input(set_in_text(INPUT, "BSENGexx", "15", "Ry"))
    assert added.variable("BSENGexx").value == 15 and added.variable("BSENGexx").unit == "Ry"
    assert read_yambo_input(set_in_text(INPUT, "BndsRnXs", "40")).block("BndsRnXs").rows == [[1, 40]]


def test_add_study(tmp_path):
    p = chain(tmp_path, gw=True, bse="gw")
    s = add_study(p, "k6-05-bse", "ngsblkxs", ["2", "3", "4"])
    assert s.variable == "NGsBlkXs" and s.unit == "Ry" and s.name == "k6-bse-NGsBlkXs"
    n = len(p.steps) - 3
    assert s.steps == [f"k6-{n + i:02d}-bse-NGsBlkXs-{v}" for i, v in enumerate((2, 3, 4), 1)]
    again = Project.load(p.path)
    assert study(again, "k6-bse-NGsBlkXs").steps == s.steps
    copy = again.step(s.steps[2])
    assert copy.after == again.step("k6-05-bse").after and copy.job.links == again.step("k6-05-bse").job.links
    inp = read_yambo_input((copy.folder / "bse.in").read_text())
    assert inp.get("NGsBlkXs") == 4 and inp.get("KfnQPdb") == read_yambo_input(
        (again.step("k6-05-bse").folder / "bse.in").read_text()).get("KfnQPdb")
    b = add_study(again, "k6-04-gw", "BndsRnXp", ["20", "1:24"], name="gw-bands")
    assert read_yambo_input((again.step(b.steps[1]).folder / "gw.in").read_text()).block("BndsRnXp").rows == [[1, 24]]
    assert [x.name for x in studies(again)] == ["k6-bse-NGsBlkXs", "k6-gw-bands"]
    for args, message in [(("k6-01-scf", "NGsBlkXs", ["2", "3"]), "no yambo run"),
                          (("k6-05-bse", "NoSuchVar", ["2", "3"]), "reads no variable"),
                          (("k6-05-bse", "BSENGexx", ["2"]), "at least two"),
                          (("k6-05-bse", "NGsBlkXs", ["2", "2"]), "repeat"),
                          (("k6-05-bse", "BSEBands", ["2", "x"]), "not a value"),
                          (("k6-05-bse", "NGsBlkXs", ["2", "3"]), "has 2, 3 already"),
                          (("k6-05-bse", "BSENGexx", ["2", "3"], "k6-bse-NGsBlkXs"), "exists already")]:
        with pytest.raises(StudyError, match=message):
            add_study(again, *args)
    assert len(Project.load(p.path).steps) == len(again.steps)          # nothing half made


def test_more_values_join_the_study(tmp_path):
    p = chain(tmp_path, gw=True, bse="gw")
    first = add_study(p, "k6-04-gw", "NGsBlkXp", ["1", "2", "6"])
    more = add_study(p, "k6-04-gw", "NGsBlkXp", ["8", "4"])
    assert more.name == first.name and more.values == ["1", "2", "4", "6", "8"]
    assert set(more.added) == set(more.steps) - set(first.steps) and len(more.added) == 2
    assert more.steps[2].endswith("NGsBlkXp-4")                    # 4 in its place
    assert [x.name for x in studies(p)] == ["k6-gw-NGsBlkXp"] and study(Project.load(p.path), "k6-gw-NGsBlkXp") == more
    assert read_yambo_input((p.step(more.steps[4]).folder / "gw.in").read_text()).get("NGsBlkXp") == 8
    # the base edited since: the new copies would differ in more than the variable
    gw = p.step("k6-04-gw").folder / "gw.in"
    gw.write_text(set_in_text(gw.read_text(), "EXXRLvcs", "20", "Ry"))
    with pytest.raises(StudyError, match="edited since"):
        add_study(p, "k6-04-gw", "NGsBlkXp", ["10"], name="k6-gw-NGsBlkXp")
    assert len(study(p, "k6-gw-NGsBlkXp").steps) == 5
    again = add_study(p, "k6-04-gw", "NGsBlkXp", ["8", "10"])        # unnamed: a new study then
    assert again.name == "k6-gw-NGsBlkXp-2" and again.values == ["8", "10"]
    assert add_study(p, "k6-04-gw", "NGsBlkXp", ["12"]).name == "k6-gw-NGsBlkXp-2"   # which takes more


def test_results(tmp_path):
    p = chain(tmp_path, gw=True, bse="gw")
    s = add_study(p, "k6-05-bse", "NGsBlkXs", ["1", "2", "3", "4"])
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    si_qp(outputs(p, "k6-04-gw") / "gw" / "ndb.QP")
    for step_id, bright in zip(s.steps[:3], (2.0, 2.2, 2.23)):
        write_bse(outputs(p, step_id) / "bse" / "ndb.BS_diago_Q1", [(bright - 0.1, 0.0), (bright, 1.0)])
    sr = study_results(p, s)
    assert sr.quantity == "bse-bright"
    assert [round(x.result, 2) if x.result else None for x in sr.points] == [2.0, 2.2, 2.23, None]
    assert [round(x.change, 2) if x.change is not None else None for x in sr.points] == [None, 0.2, 0.03, None]
    assert sr.converged_at == "2" and sr.points[3].state == "not run"
    text = "\n".join(report(sr))
    assert "Within 0.05 eV of the last result from NGsBlkXs = 2 on" in text
    assert study_results(p, s, tolerance=0.01).converged_at is None
    assert study_results(p, s, "bse-lowest").points[0].result == pytest.approx(1.9, abs=1e-4)
    with pytest.raises(StudyError, match="no quantity"):
        study_results(p, s, "nope")


def test_converged_against_the_last_result():
    """Small steps are not enough: GbndRnge on Si's 6×6×6 grid crept up by
    0.028, 0.015, 0.006, 0.002 eV, and 20 bands is 0.052 eV off the last."""
    from visual_workflows.core.studies import Point, converged_from
    points = lambda ys: [Point(str(v), v, f"s{v}", "completed", y)     # noqa: E731
                         for v, y in zip((20, 40, 60, 80, 100), ys)]
    assert converged_from(points([1.040, 1.068, 1.083, 1.089, 1.092]), 0.05) == "40"
    # small values that go up and down: only from where they settle
    assert converged_from(points([1.016, 0.966, 1.092, 1.092, 1.200]), 0.05) is None
    assert converged_from(points([1.0, None, 1.02, 1.03, 1.03]), 0.05) == "20"
    assert converged_from(points([1.0, None, None, None, None]), 0.05) is None


def test_tolerance_by_quantity_and_the_order(tmp_path):
    """Decision 7: 0.05 eV on energies, 0.1 eV on a peak's position; the
    variables in Yambo's tutorials' order, the next one for a step."""
    assert tolerance_of("gw-gap") == tolerance_of("bse-bright") == 0.05 and tolerance_of("bse-peak") == 0.1
    p = chain(tmp_path, gw=True, bse="gw")
    assert kind_of(p.step("k6-04-gw")) == "gw" and kind_of(p.step("k6-05-bse")) == "bse"
    assert kind_of(p.step("k6-01-scf")) is None and next_in_order(p, "k6-01-scf") is None
    assert next_in_order(p, "k6-04-gw")[0] == "EXXRLvcs" and next_in_order(p, "k6-05-bse")[0] == "BSENGexx"
    add_study(p, "k6-04-gw", "EXXRLvcs", ["10", "20"])
    assert next_in_order(p, "k6-04-gw")[0] == "NGsBlkXp"
    s = add_study(p, "k6-05-bse", "NGsBlkXs", ["1", "2"])
    assert next_in_order(p, "k6-05-bse")[0] == "BSENGexx"            # its predecessor first
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    si_qp(outputs(p, "k6-04-gw") / "gw" / "ndb.QP")
    for step_id, peak in zip(s.steps, (3.0, 3.08)):
        write_bse(outputs(p, step_id) / "bse" / "ndb.BS_diago_Q1", [(peak, 1.0)])
    assert study_results(p, s, "bse-peak").converged_at == "1"     # 0.08 eV: within a peak's 0.1
    assert study_results(p, s, "bse-bright").converged_at is None  # not within an energy's 0.05


def test_command_line(tmp_path, capsys):
    p = chain(tmp_path, gw=True, bse="gw")
    assert cli.main(["project", "studies", "-C", str(p.path)]) == 0
    out = capsys.readouterr().out
    assert "No study yet" in out and "bse-peak: the strongest absorption peak (eV), 0.1 eV" in out
    assert " 1. EXXRLvcs" in out and " 1. k-grid" in out
    assert cli.main(["project", "add-study", "k6-04-gw", "NGsBlkXp", "2", "4", "--name", "screening",
                     "-C", str(p.path)]) == 0
    out = capsys.readouterr().out
    assert "Study k6-screening: NGsBlkXp = 2, 4 Ry, copied from k6-04-gw" in out and "vwf project submit k6-06-screening-2 k6-07-screening-4" in out
    assert "next comes EXXRLvcs, once NGsBlkXp is converged" in out
    assert cli.main(["project", "studies", "-C", str(p.path)]) == 0
    assert "k6-screening: NGsBlkXp over 2, 4 Ry, from k6-04-gw (2 steps)" in capsys.readouterr().out
    csv = tmp_path / "s.csv"
    # without its chain's tag too
    assert cli.main(["project", "studies", "screening", "--csv", str(csv), "-C", str(p.path)]) == 0
    out = capsys.readouterr().out
    assert "the GW gap on the grid" in out and "Not enough results yet" in out
    assert csv.read_text().splitlines()[0] == "screening_value,step,state,gw-gap"
    assert cli.main(["project", "add-study", "k6-04-gw", "Nope", "2", "4", "-C", str(p.path)]) == 1


def test_add_study_with_the_clusters_yambo_version(tmp_path):
    # the version as the command line has it, from the profile's module (yambo/gpl/5.2.4-...)
    p = chain(tmp_path, gw=True, bse="gw")
    assert add_study(p, "k6-05-bse", "NGsBlkXs", ["2", "4"], version="5.2.4").variable == "NGsBlkXs"


def test_changing_and_removing_a_study(tmp_path, capsys):
    from visual_workflows.core.project import JobRecord
    from visual_workflows.core.scheduler import JobState
    from visual_workflows.core.studies import change_study, remove_study
    p = chain(tmp_path, gw=True, bse="gw")
    a = add_study(p, "k6-04-gw", "EXXRLvcs", ["5", "10"])
    wrong = add_study(p, "k6-04-gw", "NGsBlkXp", ["1", "2", "3"])
    # new values while none has run: the copies made again, the same name
    fixed = change_study(p, wrong.name, ["2", "4", "6", "8"])
    assert fixed.name == wrong.name and fixed.values == ["2", "4", "6", "8"]
    assert fixed.steps == ["k6-08-gw-NGsBlkXp-2", "k6-09-gw-NGsBlkXp-4", "k6-10-gw-NGsBlkXp-6",
                           "k6-11-gw-NGsBlkXp-8"]
    assert not (p.path / "k6-10-gw-NGsBlkXp-3").exists()
    assert read_yambo_input((p.step(fixed.steps[3]).folder / "gw.in").read_text()).get("NGsBlkXp") == 8
    # bad values: the study kept as it was
    with pytest.raises(StudyError, match="not a value"):
        change_study(p, fixed.name, ["2", "x"])
    assert study(Project.load(p.path), fixed.name).values == ["2", "4", "6", "8"]
    # once a copy has run: no changing, removing yes; never while running
    copy = p.step(a.steps[0])
    copy.jobs.append(JobRecord("1001", None, JobState.RUNNING))
    copy.save()
    with pytest.raises(StudyError, match="has run"):
        change_study(p, a.name, ["20", "40"])
    with pytest.raises(StudyError, match="queued or running"):
        remove_study(p, a.name)
    copy.jobs[-1].state, copy.jobs[-1].final = JobState.COMPLETED, True
    copy.save()
    assert remove_study(p, a.name) == [a.steps[0]]
    q = Project.load(p.path)
    assert [x.name for x in studies(q)] == [fixed.name] and not any(s.id in a.steps for s in q.steps)
    assert not any(i in a.steps for i in q.chain("k6").steps) and not (p.path / a.steps[0]).exists()
    # the command line
    assert cli.main(["project", "change-study", fixed.name, "3", "5", "-C", str(p.path)]) == 0
    assert "copied again from k6-04-gw" in capsys.readouterr().out
    assert cli.main(["project", "remove-study", fixed.name, "-C", str(p.path)]) == 0
    assert "Removed the study k6-gw-NGsBlkXp" in capsys.readouterr().out
    assert studies(Project.load(p.path)) == []
    assert cli.main(["project", "remove-study", "nope", "-C", str(p.path)]) == 1


def test_a_bse_studys_quantity_before_anything_is_downloaded(tmp_path):
    """It read "the GW gap" for a BSE study with nothing downloaded yet."""
    p = chain(tmp_path, gw=True, bse="gw")
    s = add_study(p, "k6-05-bse", "BSEBands", ["2:7", "1:8"])
    sr = study_results(p, s)
    assert sr.quantity == "bse-bright" and "lowest bright exciton" in report(sr)[0]
    assert study_results(p, add_study(p, "k6-04-gw", "GbndRnge", ["20", "40"])).quantity == "gw-gap"


def test_the_first_strong_peak_does_not_swap(tmp_path):
    """Si's E1 and E2 about as high: the strongest swaps between them (a jump
    of 0.8 eV that is no change); the first strong one stays on E1."""
    p = chain(tmp_path, gw=True, bse="gw")
    s = add_study(p, "k6-05-bse", "NGsBlkXs", ["2", "3"])
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    for step_id, (e1, e2) in zip(s.steps, ((1.0, 0.99), (0.99, 1.0))):
        write_bse(outputs(p, step_id) / "bse" / "ndb.BS_diago_Q1", [(3.14, e1), (3.93, e2)])
    strongest = study_results(p, s, "bse-peak")
    assert [round(x.result, 2) for x in strongest.points] == [3.14, 3.93]
    first = study_results(p, s, "bse-first-peak")
    assert [round(x.result, 2) for x in first.points] == [3.14, 3.14] and first.converged_at == "2"
    assert first.tolerance == pytest.approx(0.1)


def test_a_resources_study(tmp_path, capsys):
    """Copies that differ only in threads; their run times from the jobs'
    records, the speed-ups, and from where more cores gain little."""
    from datetime import datetime, timedelta, timezone

    from visual_workflows.core.project import JobRecord
    from visual_workflows.core.scheduler import JobState
    from visual_workflows.core.studies import RESOURCES, speed_lines
    p = chain(tmp_path, gw=True, bse="gw")
    s = add_study(p, "k6-05-bse", "threads", ["8", "16", "24", "48"])
    assert s.name == "k6-bse-threads" and s.variable == "threads" and set(RESOURCES) == {"threads", "tasks", "layout"}
    base = p.step("k6-05-bse")
    copies = [p.step(i) for i in s.steps]
    assert [c.job.cpus_per_task for c in copies] == [8, 16, 24, 48]
    assert all(c.job.tasks_per_node == base.job.tasks_per_node and c.job.runs == base.job.runs for c in copies)
    assert all((c.folder / "bse.in").read_text() == (base.folder / "bse.in").read_text() for c in copies)
    with pytest.raises(StudyError, match="not a number of OpenMP threads"):
        add_study(p, "k6-05-bse", "threads", ["4", "x"], name="other")
    assert add_study(p, "k6-01-scf", "tasks", ["4", "8"]).name == "k6-scf-tasks"    # any step with a job
    sr = study_results(p, s)
    assert sr.quantity == "time" and "Not enough run times" in "\n".join(report(sr))
    start = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
    for copy, minutes in zip(copies[:3] + copies[3:], (20, 11, 9, 8.5)):
        copy.jobs.append(JobRecord("1", start, JobState.COMPLETED, final=True, started=start,
                                   ended=start + timedelta(minutes=minutes)))
        copy.save()
    sr = study_results(Project.load(p.path), s)
    assert [round(x.result) for x in sr.points] == [1200, 660, 540, 510] and sr.converged_at is None
    lines = speed_lines(sr)
    assert "threads = 16: 1.82× as fast as 8, 91 %" in lines[0]
    assert "threads = 48: 2.35× as fast as 8, 39 %" in lines[2]
    assert "Fastest: threads = 48, 8 min 30 s; within 10 % of it from threads = 24 on" in lines[3]
    wide = speed_lines(study_results(Project.load(p.path), s, tolerance=0.5))   # a share of the fastest
    assert "within 50 % of it from threads = 16 on" in wide[-1]
    # edited since: new values make another study
    (base.folder / "bse.in").write_text((base.folder / "bse.in").read_text() + "\n# edited\n")
    assert add_study(p, "k6-05-bse", "threads", ["32", "40"]).name == "k6-bse-threads-2"
    assert cli.main(["project", "studies", "k6-bse-threads", "-C", str(p.path)]) == 0
    out = capsys.readouterr().out
    assert "Fastest: threads = 48" in out and "20 min 00 s" in out


def test_a_layout_study_shares_the_same_cores_out(tmp_path):
    from datetime import datetime, timedelta, timezone

    from visual_workflows.core.project import JobRecord
    from visual_workflows.core.scheduler import JobState
    from visual_workflows.core.studies import speed_lines
    p = chain(tmp_path, gw=True, bse="gw")
    s = add_study(p, "k6-04-gw", "layout", ["1x16", "4x4", "16x1"])
    assert [(p.step(i).job.tasks_per_node, p.step(i).job.cpus_per_task) for i in s.steps] == \
        [(1, 16), (4, 4), (16, 1)]
    with pytest.raises(StudyError, match="not TASKSxTHREADS"):
        add_study(p, "k6-04-gw", "layout", ["4", "2x8"], name="x")
    start = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
    for sid, minutes in zip(s.steps, (7.5, 3, 4)):
        step = p.step(sid)
        step.jobs.append(JobRecord("1", start, JobState.COMPLETED, final=True, started=start,
                                   ended=start + timedelta(minutes=minutes)))
        step.save()
    lines = speed_lines(study_results(Project.load(p.path), s))
    assert lines[0] == "  layout = 4x4: 2.50× as fast as 1x16"
    assert lines[-1] == "  Fastest: layout = 4x4 (MPI tasks × threads), 3 min 00 s."


def test_a_studys_own_name(tmp_path):
    """A name given: the chain's tag in front (the default names have it),
    unless it has it already; a name that cannot be part of a folder refused."""
    from test_results import chain
    from visual_workflows.core.studies import StudyError, add_study, study_for
    p = chain(tmp_path, gw=True, bse="gw")
    s = add_study(p, "k6-05-bse", "BSENGexx", ["2", "4"], name="exchange")
    assert s.name == "k6-exchange" and [p.step(i).name for i in s.steps] == ["exchange-2", "exchange-4"]
    assert study_for(p, "k6-05-bse", "BSENGexx", "k6-exchange")[0] == "k6-exchange"   # given with it
    s = add_study(p, "k6-05-bse", "BSENGexx", ["6"], name="exchange")        # joins it
    assert s.name == "k6-exchange" and s.values == ["2", "4", "6"]
    for bad in ("two words", "-x", "a/b", ""):
        with pytest.raises(StudyError, match="not a study's name"):
            add_study(p, "k6-05-bse", "BSENGexx", ["8"], name=bad)
