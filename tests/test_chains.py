"""Chains: steps made together, their folders TAG-NN-kind, numbered within
the chain (core/project.py, core/qe_chain.py)."""

import pytest

from fakes import pw_input, upf
from visual_workflows import cli
from visual_workflows.core.jobspec import JobSpec
from visual_workflows.core.kpoints import Grid
from visual_workflows.core.project import Project, ProjectError, states_summary
from visual_workflows.core.qe_chain import QeChain, add_qe_chain, default_tag, default_title
from visual_workflows.core.studies import add_study

JOB = JobSpec("cpu", 1, 4, 1, "8G", "01:00:00")


def project(tmp_path):
    p = Project.create(tmp_path / "Si", cluster="Local")
    (p.path / "pseudos").mkdir()
    (p.path / "pseudos" / "Si.upf").write_text(upf())
    return p


def chain(grid=(6, 6, 6), **kw):
    return QeChain(pw_input(control=""), JOB, nscf_grid=Grid(grid), nscf_nbnd=24, **kw)


def test_defaults_from_what_the_chain_computes():
    assert default_tag(chain()) == "k6" and default_tag(chain((8, 8, 1))) == "k8x8x1"
    assert default_tag(QeChain("", JOB)) == "dft"
    assert default_title(chain(gw=True, bse="gw")) == "6×6×6 · GW + BSE"
    assert default_title(chain((8, 8, 8), bse="scissor", scissor_ev=0.5)) == "8×8×8 · BSE with a scissor"
    assert default_title(chain()) == "6×6×6 · SAVE" and default_title(QeChain("", JOB)) == "DFT"


def test_two_chains_and_a_step_on_its_own(tmp_path):
    p = project(tmp_path)
    first = add_qe_chain(p, chain(gw=True, bse="gw"), yambo_version=(5, 3))
    assert [s.id for s in first] == ["k6-01-scf", "k6-02-nscf", "k6-03-p2y", "k6-04-gw", "k6-05-bse"]
    # the same grid again: a letter added; its inputs point into its own folders
    second = add_qe_chain(p, chain(bse="scissor", scissor_ev=0.5), yambo_version=(5, 3))
    assert [s.id for s in second] == ["k6b-01-scf", "k6b-02-nscf", "k6b-03-p2y", "k6b-04-bse"]
    assert "'../k6b-01-scf/out'" in (second[1].folder / "nscf.in").read_text()
    assert second[3].job.links == {"SAVE": "../k6b-03-p2y/SAVE"}
    named = add_qe_chain(p, chain((8, 8, 8), tag="dense", title="the dense one"))
    assert named[0].id == "dense-01-scf"
    p = Project.load(p.path)
    assert [(c.tag, c.name, len(c.steps)) for c in p.chains()] == [
        ("k6", "6×6×6 · GW + BSE", 5), ("k6b", "6×6×6 · BSE with a scissor", 4), ("dense", "the dense one", 3)]
    assert p.chain_of("k6b-03-p2y").tag == "k6b"
    # a step after a chain's step joins it, numbered on; one on its own, numbered apart
    script = tmp_path / "run.sh"
    script.write_text("#!/bin/bash\n")
    assert p.add_step("ypp", script, after=["k6-05-bse"]).id == "k6-06-ypp"
    assert p.chain_of("k6-06-ypp").tag == "k6"
    assert p.add_step("relax", script).id == "01-relax" and p.chain_of("01-relax") is None
    assert p.add_step("other", script).id == "02-other"
    assert p.next_folder_name("x", after=["k6-01-scf", "01-relax"]) == "03-x"    # two chains: none
    assert p.next_folder_name("x", chain="dense") == "dense-04-x"
    # names: one step's, or several (say which)
    assert p.step("ypp").id == "k6-06-ypp"
    with pytest.raises(ProjectError, match="Several steps are named 'scf'"):
        p.step("scf")
    # tags
    for bad in ("6k", "k-6", ""):
        with pytest.raises(ProjectError, match="not a chain's tag"):
            p.add_chain(bad)
    with pytest.raises(ProjectError, match="tagged 'k6' already"):
        add_qe_chain(p, chain(tag="k6"))
    assert p.free_tag("k6") == "k6c" and p.free_tag("k12") == "k12"
    p.rename_chain("k6", "first try")
    assert Project.load(p.path).chain("k6").name == "first try"
    with pytest.raises(ProjectError, match="No chain 'zz'"):
        p.rename_chain("zz", "x")


def test_a_studys_copies_in_its_steps_chain(tmp_path):
    p = project(tmp_path)
    add_qe_chain(p, chain(gw=True, bse="gw"), yambo_version=(5, 3))
    add_qe_chain(p, chain((8, 8, 8), gw=True), yambo_version=(5, 3))
    a = add_study(p, "k6-04-gw", "NGsBlkXp", ["2", "4"])
    b = add_study(p, "k8-04-gw", "NGsBlkXp", ["2", "4"])
    assert a.name == "k6-gw-NGsBlkXp" and b.name == "k8-gw-NGsBlkXp"
    assert a.steps == ["k6-06-gw-NGsBlkXp-2", "k6-07-gw-NGsBlkXp-4"]
    assert b.steps == ["k8-05-gw-NGsBlkXp-2", "k8-06-gw-NGsBlkXp-4"]
    assert Project.load(p.path).chain("k8").steps[-2:] == b.steps


def test_states_summary(tmp_path):
    p = project(tmp_path)
    steps = add_qe_chain(p, chain())
    assert states_summary(steps) == "3 steps · none run yet" and states_summary(steps[:1]) == "1 step · not run"
    assert states_summary([]) == "0 steps"


def test_command_line(tmp_path, capsys):
    p = project(tmp_path)
    (tmp_path / "scf.in").write_text(pw_input(control=""))
    common = ["project", "add-qe-chain", str(tmp_path / "scf.in"), "-C", str(p.path), "--nscf-grid", "4", "4", "4",
              "--nscf-nbnd", "24", "--no-bands"]
    assert cli.main(common + ["--name", "coarse"]) == 0
    assert "Added step k4-01-scf" in capsys.readouterr().out
    assert cli.main(common + ["--tag", "k4"]) == 1
    assert "tagged 'k4' already" in capsys.readouterr().err
    assert cli.main(common + ["--tag", "fine"]) == 0
    capsys.readouterr()
    assert cli.main(["project", "chains", "-C", str(p.path)]) == 0
    out = capsys.readouterr().out
    assert "k4 · coarse · 3 steps · none run yet" in out and "fine · 4×4×4 · SAVE" in out
    assert "  k4-02-nscf" in out
    assert cli.main(["project", "rename-chain", "fine", "the second", "-C", str(p.path)]) == 0
    assert Project.load(p.path).chain("fine").name == "the second"
