"""Where a run's time went (core/timing.py), from yambo's report and pw.x's output."""

import pytest

from visual_workflows.core.timing import duration, read_pw_output, read_yambo_report, yambo_seconds

YAMBO_REPORT = """\
 [07.01] BSE
 Timing   [Min/Max/Average]: 21s/21s/21s

 [08] Timing Overview
 ====================

 Clock: global
                                           io_BS :      2.0725s CPU (2628 calls,   0.001 sec avg)
                               T_space CORR Osc. :     16.7391s CPU (2628 calls,   0.006 sec avg)
                                  Xo (procedure) :     20.9071s CPU (  72 calls,   0.290 sec avg)
                                X T_space Kernel :     42.9733s CPU
                SERIAL_HERMITIAN_diagonalization :      25m-32s CPU
                                  LINEAR ALGEBRA :      25m-32s CPU (  73 calls,  20.989 sec avg)
                                    Diago Solver :      25m-36s CPU

 [09] Memory Overview
 ====================

 [10] Game Over & Game summary

 Timing   [Min/Max/Average]: 26m-43s/26m-43s/26m-43s
"""

PW_OUTPUT = """\
     init_run     :      0.03s CPU      0.07s WALL (       1 calls)
     electrons    :      4.30s CPU      4.44s WALL (       1 calls)
     c_bands      :      4.30s CPU      4.44s WALL (       1 calls)
     PWSCF        :      4.43s CPU      4.75s WALL
"""


@pytest.mark.parametrize("text, seconds", [("0.0102s", 0.0102), ("433.0633s", 433.0633), ("25m-32s", 1532),
                                           ("1h-02m-03s", 3723), ("1d-02h", 93600), ("CPU", None)])
def test_yambo_times(text, seconds):
    assert yambo_seconds(text) == (pytest.approx(seconds) if seconds is not None else None)


def test_a_yambo_report(tmp_path):
    report = tmp_path / "r-bse_optics_bse"
    report.write_text(YAMBO_REPORT)
    t = read_yambo_report(report)
    assert t.total == 26 * 60 + 43                         # the last total, not a part's
    assert t.sections[0] == ("diagonalising the BSE matrix", 25 * 60 + 32)   # not counted twice
    assert "LINEAR ALGEBRA" not in dict(t.sections) and "Diago Solver" not in dict(t.sections)
    assert t.text() == "yambo ran 26 min 43 s: 96 % diagonalising the BSE matrix (25 min 32 s)"
    (tmp_path / "unfinished").write_text("[07.01] BSE\n")
    assert read_yambo_report(tmp_path / "unfinished") is None


def test_a_pw_output(tmp_path):
    out = tmp_path / "nscf.out"
    out.write_text(PW_OUTPUT)
    t = read_pw_output(out)
    assert t.total == pytest.approx(4.75) and [n for n, _ in t.sections][:1] == ["the self-consistent loop"]
    assert "the bands (diagonalisation)" not in dict(t.sections)   # inside the loop: not twice
    assert t.text().startswith("pw.x ran 4.8 s: 93 % the self-consistent loop")


def test_durations():
    assert [duration(x) for x in (4.75, 22, 433, 1603, 7500)] == ["4.8 s", "22 s", "7 min 13 s",
                                                               "26 min 43 s", "2 h 05 min"]


def test_only_the_latest_jobs_report_counts(tmp_path):
    """A report left by an earlier job told another run's time (7 s for a
    16-Q BSE that took 49 s): only one written during the latest job counts."""
    import os
    from datetime import datetime, timedelta, timezone

    from test_results import chain
    from visual_workflows.core.project import JobRecord
    from visual_workflows.core.scheduler import JobState
    from visual_workflows.core.timing import step_timings
    p = chain(tmp_path, gw=True, bse="gw")
    step = p.step("k6-05-bse")
    out = step.folder / "outputs"
    out.mkdir(parents=True)
    report = out / "r-bse_optics_bse"
    report.write_text(YAMBO_REPORT)
    start = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
    os.utime(report, (start.timestamp() - 7200,) * 2)                     # two hours before the job
    step.jobs.append(JobRecord("2", start, JobState.COMPLETED, final=True, started=start,
                               ended=start + timedelta(seconds=49)))
    [t] = step_timings(step)
    assert t.text() == "the job ran 49 s; its report not downloaded (Get results brings it)"
    os.utime(report, (start.timestamp() + 40,) * 2)                       # written during it
    [t] = step_timings(step)
    assert t.program == "yambo" and t.total == 26 * 60 + 43


def test_a_report_of_several_mpi_tasks(tmp_path):
    """Several tasks: each section's max and min over them ("P2 [MAX]"):
    the max read, the gathering over MPI named."""
    report = tmp_path / "r-gw_ppa"
    report.write_text("""\
 [08] Timing Overview
 ====================

 Clock: global (MAX - min (if any spread is present) clocks)
                                       GW(REDUX) :      44.1312s P2 [MAX]      0.0000s P1 [min]
                                  Xo (procedure) :     11.2000s P1 ( 16 calls,   0.700 sec avg) [MAX]     10.9000s P2 [min]
                                         GW(ppa) :      3m-19s P3 [MAX]      3m-10s P1 [min]

 [09] Memory Overview

 Timing   [Min/Max/Average]: 03m-45s/03m-47s/03m-46s
""")
    t = read_yambo_report(report)
    assert t.total == 3 * 60 + 47
    assert t.sections[0] == ("the GW self-energy (plasmon pole)", 199)
    assert ("gathering GW across the MPI tasks (waits included)", pytest.approx(44.1312)) in t.sections
