"""The GUI on Qt's offscreen platform, with qasync's event loop: the cluster
is the recorded Lynx (FakeTransport) or bash jobs on this PC (LocalSlurm)."""

import asyncio
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
import qasync  # noqa: E402
from PySide6.QtCore import QItemSelectionModel, QPointF, QSettings, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from fakes import FakeTransport, LocalSlurm, recorded, recorded_cluster  # noqa: E402
from visual_workflows.core.credentials import CredentialStore, MemoryKeyring  # noqa: E402
from visual_workflows.core.profile import ClusterProfile, ProfileStore  # noqa: E402
from visual_workflows.core.scheduler import JobState, Slurm  # noqa: E402
from visual_workflows.core.ssh import ConnectionSettings  # noqa: E402
from visual_workflows.core.transport import FileInfo, LocalTransport  # noqa: E402
from visual_workflows.gui import session as session_module  # noqa: E402
from visual_workflows.gui.asyncqt import GuiPrompter  # noqa: E402
from visual_workflows.gui.main_window import MainWindow  # noqa: E402


def lynx(name):
    return recorded("lynx", name)


# The recorded Lynx (tests/data/lynx/cluster.toml)
LYNX = recorded_cluster("lynx")[0]

SPACK = "/apps/spack/share/spack/modules"


class Lynx(FakeTransport):
    """The recorded Lynx, with the Spack module folder of the real one."""

    async def listdir(self, path):
        if path == SPACK:
            return [FileInfo(f"{SPACK}/linux-arch-x86_64", "linux-arch-x86_64", 0, 0, True)]
        raise NotImplementedError

    async def home(self):
        return "/home/alice"


@pytest.fixture
def loop(qapp, tmp_path):
    QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, str(tmp_path / "qsettings"))
    loop = qasync.QEventLoop(qapp, already_running=False)
    asyncio.set_event_loop(loop)
    yield loop
    asyncio.set_event_loop(None)
    loop.close()          # now, while Qt is still there


@pytest.fixture
def window(loop, tmp_path, qtbot):
    w = MainWindow(profiles_dir=tmp_path / "clusters")
    qtbot.addWidget(w)
    return w


def run(loop, coro):
    return loop.run_until_complete(coro)


def boxes(widget):
    return [b for b in widget.findChildren(QMessageBox) if b.isVisible()]


def add_lynx(window, host="lynx.example.org"):
    window.new_cluster()
    e = window.editor
    e.name.setText("Lynx")
    e.host.setText(host)
    e.username.setText("alice")
    assert e.save()
    return window.current_profile()


def test_new_cluster_is_saved(window, tmp_path):
    assert "no clusters yet" in window.state_label.text()
    profile = add_lynx(window)
    assert window.cluster_box.currentText() == "Lynx"
    assert [p.name for p in ProfileStore(tmp_path / "clusters").load_all()[0]] == ["Lynx"]
    assert profile.programs["qe"].executables["pw"] == "pw.x"     # defaults filled in
    assert "not connected" in window.state_label.text()


def test_invalid_profile_is_not_saved(window, tmp_path):
    add_lynx(window)
    window.editor.host.setText("")
    assert not window.editor.save()
    assert any("No host" in b.text() for b in boxes(window.editor))
    assert ProfileStore(tmp_path / "clusters").load_all()[0][0].connection.host == "lynx.example.org"


def test_test_connection_and_discover(window, loop, monkeypatch):
    monkeypatch.setattr(session_module, "make_transport", lambda profile, parent: Lynx(dict(LYNX)))
    add_lynx(window)
    e = window.editor
    run(loop, e.test())
    assert "Slurm 26.05.4" in e.report.text()
    assert "Accounting: no (Slurm accounting storage is disabled)" in e.report.text()
    assert "environment-modules 5.3.1" in e.report.text()
    assert window.connect_action.text() == "Disconnect"
    e.module_use.setPlainText(SPACK)
    run(loop, e.discover())
    names = [e.partitions.item(r, 0).text() for r in range(e.partitions.rowCount())]
    assert names == ["total", "arqus", "magma", "novas"]
    row = names.index("arqus")
    assert e.partitions.item(row, 2).text() == "96" and e.partitions.item(row, 3).text() == "371.0"
    # what an empty value means, said (the user's comment): no limit, no GPUs, no job limit
    assert [e.partitions.item(row, c).text() for c in (1, 4, 7)] == ["unlimited", "0", "none"]
    assert e.module_use.toPlainText() == f"{SPACK}/linux-arch-x86_64"
    assert e.save()
    magma = window.current_profile().partitions["magma"]
    assert magma.memory_per_node_gb == 178.1 and magma.min_memory_per_node_gb == 119.2
    assert magma.max_walltime == "" and magma.gpus_per_node == 0 and magma.memory_limit_per_node_gb == 0
    e.partitions.item(row, 7).setText("100")                      # a limit typed in
    e.partitions.item(row, 1).setText("2-00:00:00")
    assert e.save()
    arqus = window.current_profile().partitions["arqus"]
    assert arqus.memory_limit_per_node_gb == 100 and arqus.max_walltime == "2-00:00:00"


def test_jobs_view(window, loop, monkeypatch):
    monkeypatch.setattr(session_module, "make_transport", lambda profile, parent: Lynx(dict(LYNX)))
    add_lynx(window)
    run(loop, window.jobs.refresh())
    t = window.jobs.table
    rows = {t.item(r, 1).text(): [t.item(r, c).text() for c in range(t.columnCount())]
            for r in range(t.rowCount())}
    assert rows["vw-failed"][3] == "failed" and rows["vw-failed"][8] == "exit 3"
    assert rows["vw-held"][4] == "JobHeldUser"
    # the nodes, with the user's running jobs on them, of a partition chosen
    jobs = window.jobs
    page = jobs.nodes_page
    assert len(page.table.rows) == 10 and "novas: " in jobs.nodes_label.text()
    page.view.sortByColumn(3, Qt.DescendingOrder)                         # free CPUs: most first
    jobs.partition.setCurrentText("novas")
    assert [row[0] for row in page.table.rows] == ["novas01", "novas02", "novas03", "novas04"]
    assert jobs.nodes_label.text() == "novas: 2 of 4 nodes free, 2 partly used; 288 of 384 CPUs free"
    top = page.sorter.index(0, 3).data()
    assert top == "96" and page.view.horizontalHeader().sortIndicatorSection() == 3   # sorting kept
    run(loop, window.jobs.refresh())
    assert jobs.partition.currentText() == "novas" and len(page.table.rows) == 4


def test_jobs_listed_once_connected(window, loop, monkeypatch):
    """The Jobs tab lists the jobs as soon as the cluster is connected and the
    tab is in view, without a Refresh, and never connects by itself."""
    monkeypatch.setattr(session_module, "make_transport", lambda profile, parent: Lynx(dict(LYNX)))
    add_lynx(window)
    window.show()
    window.tabs.setCurrentWidget(window.jobs)
    session = window.sessions["Lynx"]
    assert not session.connected and "Not connected" in window.jobs.status.text()
    run(loop, session.ready())
    run(loop, asyncio.sleep(0.2))                          # the listing launched on connecting
    assert window.jobs.table.rowCount() > 0 and "jobs ·" in window.jobs.status.text()


@pytest.fixture
def local_cluster(window, monkeypatch, tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    slurm = LocalSlurm(home)
    monkeypatch.setattr(session_module, "make_transport",
                        lambda profile, parent: LocalTransport(home))
    monkeypatch.setattr(session_module, "make_scheduler", lambda profile, t: slurm)
    add_lynx(window, host="localhost")
    return home, slurm


def test_files_view(window, loop, local_cluster, tmp_path):
    home, _ = local_cluster
    (home / "calc" / "SAVE").mkdir(parents=True)
    (home / "calc" / "run.log").write_text("iteration 1\n")
    (home / "calc" / "SAVE" / "ns.db1").write_bytes(b"db")
    f = window.files
    run(loop, f.go_home())
    assert f.path.text() == str(home)          # where we are, on its own line
    run(loop, f.list_dir(str(home / "calc")))
    assert f.path.text() == str(home / "calc")
    names = [f.tree.topLevelItem(i).text(0) for i in range(f.tree.topLevelItemCount())]
    assert names == ["SAVE/", "run.log"]
    import getpass
    assert f.tree.topLevelItem(1).text(3) == getpass.getuser()          # the owner column
    # someone else's folder: said, as the filesystem let the account read it
    me = f.session.profile.connection.username
    f.owners[str(home / "calc")] = "bob" if me != "bob" else "carol"
    run(loop, f.list_dir(str(home / "calc")))
    assert "this folder belongs to" in f.status.text() and "read-only" in f.status.text()
    f.owners[str(home / "calc")] = me
    run(loop, f.list_dir(str(home / "calc")))
    assert f.status.text() == "2 entries"
    f.tree.topLevelItem(1).setSelected(True)
    run(loop, f.show_file(str(home / "calc" / "run.log")))
    assert f.preview.toPlainText() == "iteration 1\n"
    assert f.file_label.text() == str(home / "calc" / "run.log")
    with open(home / "calc" / "run.log", "a") as fh:
        fh.write("iteration 2\n")
    run(loop, f._read_more())
    assert f.preview.toPlainText().endswith("iteration 2\n")
    f.tree.topLevelItem(0).setSelected(True)
    run(loop, f.download(str(tmp_path / "down")))
    assert (tmp_path / "down" / "SAVE" / "ns.db1").read_bytes() == b"db"
    assert (tmp_path / "down" / "run.log").exists()


def test_get_results_shows_progress_within_a_big_file(window, loop, local_cluster, tmp_path, monkeypatch):
    """A file of hundreds of MB (a BSE's eigenvectors) left the status line
    unchanged until it ended: the window looked frozen."""
    from itertools import count

    from visual_workflows.gui import project_view
    from visual_workflows.gui.project_view import NewProjectDialog
    home, slurm = local_cluster
    (tmp_path / "bse.sh").write_text("#!/bin/bash\nhead -c 3000000 /dev/zero > big.bin\n")
    pv = window.project
    d = NewProjectDialog(pv, pv.profiles(), "Lynx", str(tmp_path))
    d.name.setText("Si")
    run(loop, pv.new_project(d))
    pv.project.add_step("bse", tmp_path / "bse.sh")
    ticks = count()
    monkeypatch.setattr(project_view.time, "monotonic", lambda: float(next(ticks)))
    texts = []
    show = pv.status.setText
    monkeypatch.setattr(pv.status, "setText", lambda t: (texts.append(t), show(t)))

    async def scenario():
        await pv.submit()
        await slurm.wait(pv.project.step("bse").latest.id)
        await pv.refresh()
        pv.get_mode = "default"
        await pv.get_results(ask_first=False)
    run(loop, asyncio.wait_for(scenario(), 20))
    within = [t for t in texts if "big.bin (" in t and " of 2.9 MB)" in t]
    assert len(within) >= 2 and within[0] != within[-1]          # it moved during the file
    assert (pv.project.step("bse").folder / "outputs" / "big.bin").stat().st_size == 3_000_000


def test_project_view(window, loop, local_cluster, tmp_path):
    home, slurm = local_cluster
    (tmp_path / "scf.sh").write_text("#!/bin/bash\nmkdir -p SAVE\necho db > SAVE/ns.db1\n"
                                     "echo wf > SAVE/ns.wf\necho scf done\n")
    pv = window.project
    from visual_workflows.gui.project_view import NewProjectDialog
    d = NewProjectDialog(pv, pv.profiles(), "Lynx", str(tmp_path))
    d.name.setText("WSe2")
    run(loop, pv.new_project(d))
    assert pv.project is not None and pv.project.cluster == "Lynx"
    assert window.tabs.currentWidget() is pv
    pv.project.add_step("scf", tmp_path / "scf.sh")
    pv._update()

    # One coroutine for the whole run: jobs need the loop running, as in the app
    async def scenario():
        await pv.submit()
        await slurm.wait(pv.project.step("scf").latest.id)
        await pv.refresh()
        assert pv.step_states()[pv.project.step("scf").id] == "completed"
        pv.select_steps(["scf"])
        await pv._open_log("scf")
        pv.get_mode = "default"                   # default: no wave functions
        assert pv.bands_button.isHidden() and pv.step_results_button.isHidden()
        await pv.get_results(ask_first=False)
        # what it offers now shows at once, the step still selected (a SAVE: Bands)
        assert not pv.bands_button.isHidden() and not pv.step_results_button.isHidden()
        # A second time: nothing new, and it says so without asking
        await pv.get_results(ask_first=True)
        assert pv.status.text().startswith("Nothing new to get: 3 files already in")
        assert not boxes(pv)

    run(loop, asyncio.wait_for(scenario(), 20))
    assert pv.project.step("scf").latest.state is JobState.COMPLETED
    assert "scf done" in pv.log.toPlainText()
    out = pv.project.step("scf").folder / "outputs"
    assert (out / "SAVE" / "ns.db1").exists() and not (out / "SAVE" / "ns.wf").exists()
    # Remembered as a recent project
    assert str(tmp_path / "WSe2") in [a.text() for a in window.recent_menu.actions()]


def test_import_export_and_remove(window, loop, tmp_path):
    add_lynx(window)
    window.export_profile(str(tmp_path / "shared.cluster.toml"))
    assert 'username = ""' in (tmp_path / "shared.cluster.toml").read_text()
    run(loop, window.remove_cluster(ask_first=False))
    assert window.cluster_box.count() == 0
    window.import_profile(str(tmp_path / "shared.cluster.toml"))
    assert window.cluster_box.currentText() == "Lynx"
    assert "Fill in your username" in window.editor.report.text()


def test_password_dialog(loop, qapp):
    prompter = GuiPrompter(None, CredentialStore(MemoryKeyring()))

    def answer():
        d = next(w for w in qapp.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible())
        d.edit.setText("secret")
        d.remember.setChecked(True)
        d.accept()

    QTimer.singleShot(50, answer)
    secret = run(loop, prompter.password("alice", "lynx", retry=False))
    assert (secret.value, secret.remember) == ("secret", True)

    def cancel():
        next(w for w in qapp.topLevelWidgets() if isinstance(w, QDialog) and w.isVisible()).reject()

    QTimer.singleShot(50, cancel)
    assert run(loop, prompter.password("alice", "lynx", retry=True)) is None


def test_discover_on_tirant_fills_account_and_qos(window, loop, monkeypatch):
    answers = recorded_cluster("tirant")[0]
    monkeypatch.setattr(session_module, "make_transport", lambda profile, parent: Lynx(answers))
    add_lynx(window)
    e = window.editor
    run(loop, e.discover())
    names = [e.partitions.item(r, 0).text() for r in range(e.partitions.rowCount())]
    assert names == ["interactive", "main"]
    main = names.index("main")
    assert e.partitions.item(main, 1).text() == "3-00:00:00"       # class_t's limit
    assert e.partitions.item(main, 2).text() == "48"
    assert [e.partitions.item(main, c).text() for c in (5, 6, 7)] == ["1", "94.0", "89.8"]
    assert (e.account.text(), e.qos.text()) == ("lv00", "class_t")
    assert "lmod 8.7.55" in e.report.text() and "main: class_t" in e.report.text()
    assert e.save()                                   # what the table does not show is kept
    assert window.current_profile().partitions["main"].qos == {"class_t": "3-00:00:00"}


def test_new_project_dialog(window, tmp_path):
    from visual_workflows.gui.project_view import NewProjectDialog
    from PySide6.QtWidgets import QDialogButtonBox
    add_lynx(window)
    d = NewProjectDialog(window.project, window.project.profiles(), "Lynx", str(tmp_path))
    create = d.buttons.button(QDialogButtonBox.Ok)
    assert not create.isEnabled() and "name" in d.where.text()
    d.name.setText("WSe2 monolayer BSE")
    assert create.isEnabled()
    assert d.remote.text() == "WSe2-monolayer-BSE"
    assert d.where.text() == (f"Here: {tmp_path / 'WSe2-monolayer-BSE'}\n"
                              "On Lynx: $HOME/visual-workflows/WSe2-monolayer-BSE")
    d.remote.setText("/storage/scratch/g/u/wse2")
    d.remote.textEdited.emit("x")                       # typed by the user: kept
    (tmp_path / "Other").mkdir()
    (tmp_path / "Other" / "x").write_text("x")
    d.name.setText("Other")
    assert d.remote_dir() == "/storage/scratch/g/u/wse2"
    assert not create.isEnabled() and "exists already" in d.where.text()
    d.name.setText("Other 2")
    assert d.where.text().endswith("On Lynx: /storage/scratch/g/u/wse2")
    d.location.setText(str(tmp_path / "nowhere"))
    assert "is not a folder" in d.where.text()


def test_files_view_places(window, loop, local_cluster):
    home, _ = local_cluster
    f = window.files
    assert not f.scratch_button.isEnabled()              # no scratch in the profile
    window.editor.scratch.setText("$HOME/scratch/grp/$USER")
    assert window.editor.save()
    f.set_session(window.sessions["Lynx"])
    assert f.scratch_button.isEnabled()
    user = __import__("getpass").getuser()
    (home / "scratch" / "grp" / user).mkdir(parents=True)
    (home / "visual-workflows").mkdir()
    run(loop, f.go_profile_folder("scratch"))
    assert f.path.text() == str(home / "scratch" / "grp" / user)
    run(loop, f.go_profile_folder("work_root"))
    assert f.path.text() == str(home / "visual-workflows")


def test_step_editor(window, loop, tmp_path, monkeypatch):
    """New step… and Edit step…: the job description, with the partition's limits,
    the script and the checks shown as it is filled in."""
    from fakes import pw_input, upf
    from visual_workflows.core.profile import Partition, Program
    from visual_workflows.gui import project_view
    from visual_workflows.gui.project_view import NewProjectDialog
    from visual_workflows.gui.step_editor import StepEditor

    async def answered(dialog):              # message boxes: answered at once
        return QDialog.Accepted
    monkeypatch.setattr(project_view, "ask", answered)
    profile = add_lynx(window)
    profile.partitions = {"magma": Partition("", 96, 178.1, threads_per_core=2,
                                             min_memory_per_node_gb=119.2)}
    profile.programs = {"qe": Program([], executables={"pw": "pw.x"})}
    pv = window.project
    d = NewProjectDialog(pv, pv.profiles(), "Lynx", str(tmp_path))
    d.name.setText("Si")
    run(loop, pv.new_project(d))
    (pv.project.path / "pseudos").mkdir()
    (pv.project.path / "pseudos" / "Si.upf").write_text(upf())
    (tmp_path / "pw.scf.in").write_text(pw_input(control="max_seconds = 3000"))

    e = StepEditor(pv, pv.project, profile)
    assert e.partition.currentText() == "magma"
    # the runs table as tall as its runs (and one more row): the resources below show without scrolling
    one = e.runs.height()
    e.add_run(None), e.add_run(None)
    assert e.runs.height() > one
    e.runs.selectAll()
    e._remove_run()
    e.add_run(None)
    assert e.runs.height() == one
    assert "48 cores per node (96 CPUs: 2 threads per core); nodes of 119.2–178.1 GB" in e.limits.text()
    e.name.setText("scf")
    e.tasks.setValue(48)
    e.memory.setText("200G")
    e.time.setText("2:00:00")
    e.add_input(str(tmp_path / "pw.scf.in"))
    e.runs.cellWidget(0, 1).setCurrentText("pw.scf.in")
    e.runs.cellWidget(0, 2).setText("-nk 4")
    e.update_preview()
    problems = [e.problems.item(i).text() for i in range(e.problems.count())]
    assert any("more than any magma node has" in p for p in problems) and e.errors == 1
    assert "This job: 48 of the 48 cores" in e.limits.text()
    # one tab per group: a new step opens on Step, and the tab with the error is marked
    from visual_workflows.gui.step_editor import TAB_RESOURCES, TAB_RUNS, TAB_STEP
    assert e.left_tabs.currentIndex() == TAB_STEP
    assert e.left_tabs.tabText(TAB_RESOURCES) == "Resources ✗" and "more than any magma node" in \
        e.left_tabs.tabToolTip(TAB_RESOURCES)
    assert "✗" not in e.left_tabs.tabText(TAB_RUNS)                    # its warnings only
    e.memory.setText("100G")
    e.update_preview()
    assert e.left_tabs.tabText(TAB_RESOURCES) == "Resources"
    assert e.errors == 0 and "#SBATCH --cpus-per-task=2" in e.preview.toPlainText()
    assert "srun pw.x -nk 4 -inp pw.scf.in" in e.preview.toPlainText()
    assert 'ESPRESSO_PSEUDO="$SLURM_SUBMIT_DIR/../pseudos"' in e.preview.toPlainText()
    e.unlimited.setChecked(True)
    e.update_preview()
    assert "#SBATCH --time=0" in e.preview.toPlainText() and not e.time.isEnabled()
    e.unlimited.setChecked(False)
    assert e.qos.lineEdit().placeholderText().startswith("none")      # the profile has none
    e.qos.setCurrentText("debug")
    e.update_preview()
    assert "#SBATCH --qos=debug" in e.preview.toPlainText()
    e.qos.setCurrentText("")
    # The nodes to use: typed, or ticked among the partition's (Discover's)
    from visual_workflows.gui.node_list import NodeChooser
    profile.partitions["magma"].nodes = ["compute01", "compute02"]
    e.node_list.text.setText("compute02")
    e.update_preview()
    assert "#SBATCH --nodelist=compute02" in e.preview.toPlainText() and e.errors == 0
    chooser = NodeChooser("magma", e.node_list.available(), ["compute02"])
    assert [chooser.list.item(i).checkState() == Qt.Checked
            for i in range(chooser.list.count())] == [False, True]
    chooser.list.item(0).setCheckState(Qt.Checked)
    assert chooser.chosen() == ["compute01", "compute02"]
    e.node_list.text.setText("compute01 compute02")
    e.update_preview()
    assert e.errors == 0 and "the job asks for 1" in "\n".join(   # 2 listed, 1 asked for
        e.problems.item(i).text() for i in range(e.problems.count()))
    e.node_list.text.setText("")
    e._accept()
    run(loop, pv.new_step(e))
    step = pv.project.step("scf")
    assert step.described and step.job.memory == "100G" and step.job.runs[0].args == "-nk 4"
    assert (step.folder / "pw.scf.in").exists() and (step.folder / "job.sh").exists()

    # Edit: only for one step with a description
    assert not pv.edit_button.isVisibleTo(pv)
    pv.select_steps(["scf"])
    assert pv.edit_button.isVisibleTo(pv)
    e = StepEditor(pv, pv.project, profile, step)
    assert e.left_tabs.currentIndex() == TAB_RESOURCES                # a step edited: its resources
    assert not e.name.isEnabled() and e.memory.text() == "100G" and e.tasks.value() == 48
    assert [e.inputs.item(i).text() for i in range(e.inputs.count())] == ["pw.scf.in"]
    e.tasks.setValue(24)
    e._accept()
    run(loop, pv.edit_step(e))
    assert pv.project.step("scf").job.tasks_per_node == 24
    assert "#SBATCH --ntasks-per-node=24" in (step.folder / "job.sh").read_text()

    # A hand-edited script: saving asks first (here: no)
    (step.folder / "job.sh").write_text("#!/bin/bash\necho mine\n")

    async def no(*args):
        return False
    monkeypatch.setattr(project_view, "confirm", no)
    e = StepEditor(pv, pv.project, profile, step)
    e.tasks.setValue(12)
    e._accept()
    run(loop, pv.edit_step(e))
    assert pv.project.step("scf").job.tasks_per_node == 24
    assert "echo mine" in (step.folder / "job.sh").read_text()

    # Another program (the command line) records a job meanwhile: the window
    # follows, and saving an edit does not undo it
    import os
    from datetime import datetime, timezone
    from visual_workflows.core.project import JobRecord, Project as ProjectFiles
    e = StepEditor(pv, pv.project, profile, pv.project.step("scf"))
    cli_side = ProjectFiles.load(pv.project.path)
    cli_side.step("scf").jobs.append(JobRecord("4242", datetime.now(timezone.utc)))
    cli_side.step("scf").save()
    step_file = cli_side.step("scf").folder / "step.toml"
    t = step_file.stat().st_mtime_ns + 10**9
    os.utime(step_file, ns=(t, t))
    e.tasks.setValue(16)
    e._accept()
    async def yes(*args):
        return True
    monkeypatch.setattr(project_view, "confirm", yes)
    pv.select_steps(["scf"])
    run(loop, pv.edit_step(e))
    again = ProjectFiles.load(pv.project.path).step("scf")
    assert again.job.tasks_per_node == 16 and [j.id for j in again.jobs] == ["4242"]
    assert next(i for i in pv._all_items()
                if i.data(0, Qt.UserRole) == pv.project.step("scf").id).text(2) == "4242"   # shown

    # Check, without the cluster
    errors, warnings = run(loop, pv.check())
    assert errors == {} and "Checked 1 step(s) (connect to also test" in pv.status.text()


def test_step_editor_suggests_the_qos(window, tmp_path):
    """On a partition that does not take the profile's QOS, its only QOS is chosen."""
    from visual_workflows.core.profile import ClusterProfile, Partition, Program
    from visual_workflows.core.project import Project
    from visual_workflows.gui.step_editor import StepEditor
    profile = ClusterProfile(
        name="Tirant", connection=ConnectionSettings(host="h"), qos="class_t",
        partitions={"main": Partition("3-00:00:00", 48, 94.0, qos={"class_t": "3-00:00:00"}),
                    "interactive": Partition("01:00:00", 48, 94.0,
                                             qos={"interactive": "01:00:00"})},
        programs={"qe": Program([], executables={"pw": "pw.x"})})
    e = StepEditor(window, Project.create(tmp_path / "P", cluster="Tirant"), profile)
    assert e.partition.currentText() == "main" and e.qos.currentText() == ""
    e.partition.setCurrentText("interactive")
    assert e.qos.currentText() == "interactive"
    e.update_preview()
    assert "#SBATCH --qos=interactive" in e.preview.toPlainText()
    assert not any("QOS" in e.problems.item(i).text() for i in range(e.problems.count()))
    e.partition.setCurrentText("main")               # back: the profile's fits again
    assert e.qos.currentText() == ""
    # No input yet: one error for it, not a second about the output
    texts = [e.problems.item(i).text() for i in range(e.problems.count())]
    assert any("no input file" in t for t in texts) and not any("overwrite" in t for t in texts)


def test_pseudo_picker(loop, qtbot, tmp_path):
    """Choose a table, see the hints and the suggestion, get the files into pseudos/."""
    from PySide6.QtWidgets import QDialogButtonBox
    from test_pseudodojo import FakeWeb
    from visual_workflows.core.pseudodojo import Library, read_sources
    from visual_workflows.gui.pseudo_picker import PseudoPicker
    web = FakeWeb()
    folder = tmp_path / "project" / "pseudos"
    d = PseudoPicker(None, ["Mo", "Si", "Mo"], folder, Library(tmp_path / "lib", web))
    qtbot.addWidget(d)
    get = d.buttons.button(QDialogButtonBox.Ok)
    run(loop, d._loading)
    assert d.table.rowCount() == 2 and d.table.item(0, 2).text() == "72"
    assert d.table.item(0, 5).text() == "to download"
    assert "ecutwfc = 80 Ry, ecutrho = 320 Ry" in d.suggestion.text() and get.isEnabled()
    d.level.setCurrentIndex(2)
    assert "ecutwfc = 92 Ry" in d.suggestion.text()
    d.accuracy.setCurrentIndex(1)                       # stringent: its own table file
    run(loop, d._loading)
    assert d.chosen_table().accuracy == "stringent"
    get.click()
    run(loop, d._getting)
    assert d.result() == QDialog.Accepted
    assert d.files == {"Mo": "Mo.nc-sr-04_pbe_stringent.upf", "Si": "Si.nc-sr-04_pbe_stringent.upf"}
    assert set(read_sources(folder)) == set(d.files.values()) and d.cutoffs.ecutwfc == 92.0


def test_pseudo_picker_missing_element(loop, qtbot, tmp_path):
    from PySide6.QtWidgets import QDialogButtonBox
    from test_pseudodojo import FakeWeb
    from visual_workflows.core.pseudodojo import Library
    from visual_workflows.gui.pseudo_picker import PseudoPicker
    d = PseudoPicker(None, ["Si", "Og"], tmp_path / "pseudos", Library(tmp_path / "lib", FakeWeb()))
    qtbot.addWidget(d)
    run(loop, d._loading)
    assert "Og: not in" in d.status.text()
    assert not d.buttons.button(QDialogButtonBox.Ok).isEnabled()


def _editor_profile():
    from visual_workflows.core.profile import ClusterProfile, Partition, Program
    return ClusterProfile(name="Tirant", connection=ConnectionSettings(host="h"),
                          partitions={"main": Partition("3-00:00:00", 48, 94.0)},
                          programs={"qe": Program([], executables={"pw": "pw.x"})})


def test_pw_editor_new_input_from_a_structure(loop, qtbot, tmp_path):
    """A new input: a structure imported (its own ibrav), k-points from a spacing,
    pseudopotentials and the cutoffs they suggest; the input and checks follow."""
    import ase.io
    from ase.build import mx2
    from visual_workflows.core.pseudodojo import Cutoffs
    from visual_workflows.gui.pw_editor import PwEditor
    from visual_workflows.yambopy_ext.qepy.pw_input import read_pw_input
    project = tmp_path / "proj"
    (project / "pseudos").mkdir(parents=True)
    from fakes import upf
    (project / "pseudos" / "Mo.upf").write_text(upf("Mo", 14.0))
    (project / "pseudos" / "S.upf").write_text(upf("S", 6.0))
    ase.io.write(tmp_path / "MoS2.cif", mx2("MoS2", "2H", a=3.18, vacuum=10))
    e = PwEditor(None, None, project / "01-scf")
    qtbot.addWidget(e)
    assert "No structure yet" in e.structure_info.text()
    e.import_structure(tmp_path / "MoS2.cif")
    e.refresh()
    pw = read_pw_input(e.text())
    assert pw.get("system", "ibrav") == 4 and "CELL_PARAMETERS" not in pw.cards
    assert "P-6m2 (187)" in e.structure_info.text() and "pw.x finds 12 of its 12" in e.structure_info.text()
    # from the spacing: a CIF does not say the layer is not periodic along c, its vacuum does
    assert pw.k_points().grid[2] == 1 and pw.k_points().grid[0] > 1
    assert e.species.rowCount() == 2 and "pw.x will compute" in e.k_info.text()
    e.apply_pseudos({"Mo": "Mo.upf", "S": "S.upf"}, Cutoffs(80.0, 320.0, []))
    e.refresh()
    pw = read_pw_input(e.text())
    assert [line.split()[2] for line in pw.cards["ATOMIC_SPECIES"].lines] == ["Mo.upf", "S.upf"]
    assert pw.get("system", "ecutwfc") == 80.0 and pw.get("system", "ecutrho") == 320.0
    e.fields[("system", "nbnd")].setValue(40)
    e.fields[("control", "calculation")].setCurrentText("nscf")
    e.fields[("system", "force_symmorphic")].setChecked(True)
    e.refresh()
    pw = read_pw_input(e.text())
    assert (pw.get("system", "nbnd"), pw.get("control", "calculation"),
            pw.get("system", "force_symmorphic")) == (40, "nscf", True)
    errors = [e.problems.item(i).text() for i in range(e.problems.count())
              if e.problems.item(i).text().startswith("Error")]
    assert errors == []
    # ibrav = 0 instead
    e.ibrav.setCurrentIndex(1)
    e.refresh()
    assert read_pw_input(e.text()).get("system", "ibrav") == 0 and "CELL_PARAMETERS" in e.text()


def test_pw_editor_existing_input(qtbot, tmp_path):
    from fakes import pw_input
    from visual_workflows.gui.pw_editor import PwEditor
    from visual_workflows.yambopy_ext.qepy.pw_input import read_pw_input
    text = pw_input(system="noinv = .true.") + "! a comment pw.x ignores\n"
    e = PwEditor(None, text, tmp_path / "proj" / "01-scf")
    qtbot.addWidget(e)
    assert e.fields[("control", "calculation")].currentText() == "scf"
    assert e.fields[("system", "ecutwfc")].value() == 30.0 and e.grid[0].value() == 4
    assert "Si2: space group Fd-3m (227)" in e.structure_info.text()
    assert "24 with fractional translations" in e.structure_info.text()
    assert "pw.x will compute 8 k-points" in e.k_info.text()   # noinv: the crystal has inversion anyway
    assert read_pw_input(e.text()).get("system", "noinv") is True     # kept, not in the form
    e.k_mode.setCurrentIndex(2)                                        # a band path
    e.path.setText("GXL")
    e._kpoints_changed()
    e.refresh()
    assert read_pw_input(e.text()).cards["K_POINTS"].option == "crystal_b"
    e.fields[("system", "ecutwfc")].setValue(e.fields[("system", "ecutwfc")].minimum())   # unset
    assert read_pw_input(e.text()).get("system", "ecutwfc") is None


HBN_SCF = """&control
    calculation = 'scf'
    prefix      = 'hbn'
/
&system
    ibrav     = 4
    celldm(1) = 4.731874216
    celldm(3) = 7.987220447
    nat       = 2
    ntyp      = 2
    ecutwfc   = 84.0
/
&electrons
/
ATOMIC_SPECIES
  B 10.8100 B.upf
  N 14.0070 N.upf
ATOMIC_POSITIONS crystal
  B     0.3333333333    0.6666666667    0.5000000000
  N     0.6666666667    0.3333333333    0.5000000000
K_POINTS automatic
  15 15 1 0 0 0
"""


def test_pw_editor_changes_the_cell_and_atoms(qtbot, tmp_path):
    """hBN given by ibrav 4: its height (the vacuum alone), its lattice constant
    (a and b together) and its atoms changed in the form, written with ibrav 4
    again; what cannot be done said in the notes, the input left as it was."""
    from visual_workflows.core.structure import Structure
    from visual_workflows.gui.pw_editor import PwEditor
    from visual_workflows.yambopy_ext.qepy.pw_input import read_pw_input
    e = PwEditor(None, HBN_SCF, tmp_path / "proj" / "v15-01-scf")
    qtbot.addWidget(e)
    a, b, c = e.lengths
    assert (a.value(), b.value(), c.value()) == pytest.approx((2.504, 2.504, 20.0), abs=1e-6)
    assert "A layer 0.00 Å thick, with 20.00 Å of vacuum along c" in e.cell_info.text()
    assert "γ = 120.00°" in e.cell_info.text() and "height" in c.toolTip()

    def structure():
        return Structure.from_pw_input(e.text())

    c.setValue(15.0)
    c.editingFinished.emit()
    pw = read_pw_input(e.text())
    assert pw.get("system", "ibrav") == 4 and "CELL_PARAMETERS" not in pw.cards
    assert structure().lengths == pytest.approx([2.504, 2.504, 15.0], abs=1e-6)
    assert structure().positions[:, 2] == pytest.approx([0.5, 0.5])
    assert e.structure_notes.text().startswith("c set to 15 Å: the cell's height, the layer kept")
    assert "CELL_PARAMETERS" not in e.structure_notes.text()          # written with ibrav 4 again
    assert "15.00 Å of vacuum" in e.cell_info.text()
    assert tuple(pw.k_points().grid) == (15, 15, 1)

    a.setValue(2.509)
    a.editingFinished.emit()
    assert structure().lengths == pytest.approx([2.509, 2.509, 15.0], abs=1e-6)
    assert b.value() == pytest.approx(2.509)
    assert e.structure_notes.text().startswith("a = b set to 2.509 Å, the atoms' crystal coordinates kept")
    assert "P-6m2 (187)" in e.structure_info.text()

    c.setValue(5.0)                                       # too little vacuum: refused, said
    c.editingFinished.emit()
    assert "Not changed: a height of 5 Å leaves 5.00 Å of vacuum" in e.structure_notes.text()
    assert c.value() == pytest.approx(15.0) and structure().lengths[2] == pytest.approx(15.0)

    e.atoms.item(1, 0).setText("C")                       # an atom changed: BC, its own symmetry
    pw = read_pw_input(e.text())
    assert [line.split()[0] for line in pw.cards["ATOMIC_SPECIES"].lines] == ["B", "C"]
    assert "C: no pseudopotential chosen yet" in e.structure_notes.text()
    e.atoms.item(1, 0).setText("N")
    e._add_atom()                                         # a row to fill in: nothing changes until then
    assert e.atoms.rowCount() == 3 and "Fill in the new atom" in e.structure_notes.text()
    for col, text in enumerate(["N", "0.3333", "0.6667", "0.5"]):   # on top of B: refused
        e.atoms.item(2, col).setText(text)
    assert "Not changed: atoms 1 (B) and 3 (N) are 0.00 Å apart" in e.structure_notes.text()
    assert e.atoms.rowCount() == 2 and read_pw_input(e.text()).get("system", "nat") == 2   # as it was
    e._add_atom()
    for col, text in enumerate(["N", "0.0", "0.0", "0.7"]):
        e.atoms.item(2, col).setText(text)
    assert read_pw_input(e.text()).get("system", "nat") == 3
    e.atoms.selectRow(2)
    e._remove_atoms()
    assert read_pw_input(e.text()).get("system", "nat") == 2 and e.atoms.rowCount() == 2


def test_step_editor_edits_a_pw_input(loop, qtbot, tmp_path):
    """Edit pw.x input…: the text is kept aside and copied into the step on save."""
    from fakes import pw_input
    from visual_workflows.core.project import Project
    from visual_workflows.gui.pw_editor import PwEditor
    from visual_workflows.gui.step_editor import StepEditor
    from visual_workflows.yambopy_ext.qepy.pw_input import read_pw_input
    project = Project.create(tmp_path / "P", cluster="Tirant")
    e = StepEditor(None, project, _editor_profile())
    qtbot.addWidget(e)
    e.name.setText("scf")
    editor = PwEditor(e, pw_input(), e.folder())
    editor.fields[("system", "ecutwfc")].setValue(45.0)
    editor.accept()
    run(loop, e._edit_pw(0, "scf.in", editor))
    assert e.runs.cellWidget(0, 1).currentText() == "scf.in"
    ecut = lambda text: read_pw_input(text).get("system", "ecutwfc")   # noqa: E731
    assert ecut(e.input_text("scf.in")) == 45.0
    step = project.add_job_step("scf", e.spec(), e.new_inputs())
    assert ecut((step.folder / "scf.in").read_text()) == 45.0
    # editing it again: the step's file, then a new text replacing it on save
    e2 = StepEditor(None, project, _editor_profile(), step)
    qtbot.addWidget(e2)
    editor = PwEditor(e2, e2.input_text("scf.in"), e2.folder())
    assert editor.fields[("system", "ecutwfc")].value() == 45.0
    editor.fields[("system", "ecutwfc")].setValue(60.0)
    editor.accept()
    run(loop, e2._edit_pw(0, "scf.in", editor))
    project.update_job_step(step, e2.spec(), e2.after_steps(), e2.new_inputs())
    assert ecut((step.folder / "scf.in").read_text()) == 60.0


def test_new_qe_chain(window, loop, qtbot, tmp_path, monkeypatch):
    """New QE chain…: the scf input made in the editor, the defaults it gives
    (grid, nbnd from the occupied bands), and the steps made."""
    from fakes import pw_input, upf
    from visual_workflows.core.chain import check_chain
    from visual_workflows.core.profile import Partition, Program
    from visual_workflows.gui import project_view
    from visual_workflows.gui.project_view import NewProjectDialog
    from visual_workflows.gui.pw_editor import PwEditor
    from visual_workflows.gui.qe_chain_dialog import QeChainDialog
    from visual_workflows.yambopy_ext.qepy.pw_input import read_pw_input
    profile = add_lynx(window)
    profile.partitions = {"magma": Partition("", 96, 178.1, threads_per_core=2)}
    profile.programs = {"qe": Program([], executables={"pw": "pw.x"})}
    pv = window.project
    d = NewProjectDialog(pv, pv.profiles(), "Lynx", str(tmp_path))
    d.name.setText("Si")
    run(loop, pv.new_project(d))
    (pv.project.path / "pseudos").mkdir()
    (pv.project.path / "pseudos" / "Si.upf").write_text(upf())

    c = QeChainDialog(pv, pv.project, profile)
    qtbot.addWidget(c)
    assert c.tasks.value() == 48                       # physical cores, not hardware threads
    c._accept()
    assert "Make the scf input first" in c.summary.text() and c.result() != QDialog.Accepted
    editor = PwEditor(c, pw_input(), c.scf_folder())
    editor.accept()
    run(loop, c.edit_scf_input(editor))
    assert [b.value() for b in c.grid] == [4, 4, 4]   # the scf's grid
    assert c.nscf_nbnd.value() == 24 and c.bands_nbnd.value() == 12   # 4 occupied bands
    assert "Si2, Fd-3m; prefix 'si'; 4 occupied bands" in c.scf_info.text()
    assert "k4-01-scf → k4-02-nscf → k4-03-p2y → k4-04-bands" in c.summary.text()      # all, by default
    assert "computes 8 k-points, with force_symmorphic" in c.summary.text()
    assert "it runs after p2y" in c.summary.text()
    c.bands.setChecked(False)
    assert "k4-04-bands" not in c.summary.text()
    c.bands.setChecked(True)
    c.time.setText("02:00:00")
    c._accept()
    assert c.result() == QDialog.Accepted

    async def answered(dialog):
        return QDialog.Accepted
    monkeypatch.setattr(project_view, "ask", answered)
    run(loop, pv.new_qe_chain(c))
    p = pv.project
    assert [s.id for s in p.steps] == ["k4-01-scf", "k4-02-nscf", "k4-03-p2y", "k4-04-bands"]
    nscf = read_pw_input((p.steps[1].folder / "nscf.in").read_text())
    assert nscf.get("system", "nbnd") == 24 and nscf.get("system", "force_symmorphic") is True
    assert p.steps[0].job.time == "02:00:00" and (p.steps[0].folder / "job.sh").exists()
    assert check_chain(p) == {} and "Added steps k4-01-scf, k4-02-nscf, k4-03-p2y, k4-04-bands." in pv.status.text()


def test_log_of_a_run(window, loop, local_cluster, tmp_path):
    """The log panel: the job's log, or a run's own output (pw.x's file, p2y's l_p2y)."""
    from datetime import datetime, timezone
    from pathlib import Path
    from visual_workflows.core.jobspec import JobSpec, Run
    from visual_workflows.core.project import JobRecord
    from visual_workflows.gui.project_view import NewProjectDialog
    home, _ = local_cluster
    pv = window.project
    d = NewProjectDialog(pv, pv.profiles(), "Lynx", str(tmp_path))
    d.name.setText("Si")
    run(loop, pv.new_project(d))
    step = pv.project.add_job_step("chain", JobSpec(runs=[
        Run("qe", "pw", "scf.in"), Run("yambo", "p2y", args="-I out/si.save -O .", mpi=False)]))
    step.jobs.append(JobRecord("7", datetime.now(timezone.utc), JobState.COMPLETED, output="slurm-7.out",
                               final=True))
    step.save()
    remote = Path(run(loop, _remote_dir(pv, step)))
    remote.mkdir(parents=True)
    (remote / "slurm-7.out").write_text("job log\n")
    (remote / "scf.out").write_text("     number of k points=    16\n")
    (remote / "l_p2y").write_text(" <--->  == P2Y completed ==\n")
    pv._update()
    run(loop, pv._open_log(step.id))
    assert pv.log.toPlainText() == "job log\n"
    assert [pv.log_source.itemText(i) for i in range(pv.log_source.count())] == [
        "Job log", "Run 1: pw scf.in", "Run 2: p2y -I out/si.save -O ."]
    run(loop, pv._open_log(step.id, 1))
    assert "number of k points=    16" in pv.log.toPlainText()
    run(loop, pv._open_log(step.id, 2))
    assert "P2Y completed" in pv.log.toPlainText()


async def _remote_dir(pv, step):
    return await (await pv.runner()).remote_dir(step)


def test_closing_the_window_stops_the_tabs_timers(window):
    """A log followed or a project watched must not go on firing after the
    window closes (with no event loop to run what they start)."""
    pv = window.project
    for timer in (pv.log_timer, pv.watch_timer, window.files.timer):
        timer.start()
    window.close()
    assert not any(t.isActive() for t in (pv.log_timer, pv.watch_timer, window.files.timer))


def test_closing_waits_for_a_submission(window, loop):
    """Closed while jobs are being submitted: cut short, a job could run on
    the cluster unrecorded. The window waits for it, then closes."""
    from visual_workflows.gui.asyncqt import launch, ongoing
    app = QApplication.instance()
    app.setQuitOnLastWindowClosed(False)                 # as main() does: the loop goes on
    window.show()
    closed = []
    window.closed.connect(lambda: closed.append(True))
    release = asyncio.Event()

    async def submitting():
        with ongoing("finish", "Submitting k6-04-gw"):
            await release.wait()

    async def scenario():
        task = launch(window, submitting(), "Submit")
        await asyncio.sleep(0)
        window.close()
        await asyncio.sleep(0.05)
        assert window.isVisible() and not closed
        assert "Submitting k6-04-gw… the program closes when it is done" in window.statusBar().currentMessage()
        window.close()                                   # closed again meanwhile: still waiting
        release.set()
        await task
        for _ in range(20):
            await asyncio.sleep(0.02)
            if closed:
                break
    run(loop, scenario())
    app.setQuitOnLastWindowClosed(True)
    assert closed and not window.isVisible()


@pytest.mark.parametrize("answer, closes", [("Close now", True), ("Cancel", False)])
def test_closing_during_a_download_asks(window, loop, monkeypatch, answer, closes):
    from visual_workflows.gui import asyncqt
    from visual_workflows.gui.asyncqt import launch, ongoing
    app = QApplication.instance()
    app.setQuitOnLastWindowClosed(False)                 # as main() does: the loop goes on
    window.show()
    closed = []
    window.closed.connect(lambda: closed.append(True))

    async def click(box):
        assert "Downloading: Getting results (2.0 GB)" in box.text()
        next(b for b in box.buttons() if b.text().replace("&", "") == answer).click()
    monkeypatch.setattr(asyncqt, "ask", click)

    async def downloading():
        with ongoing("download", "Getting results (2.0 GB)"):
            await asyncio.sleep(3600)

    async def scenario():
        task = launch(window, downloading(), "Get results")
        await asyncio.sleep(0)
        window.close()
        for _ in range(20):
            await asyncio.sleep(0.02)
            if closed:
                break
        return task
    task = run(loop, scenario())
    app.setQuitOnLastWindowClosed(True)
    assert bool(closed) == closes and window.isVisible() != closes
    assert task.cancelled() == closes
    if not closes:
        task.cancel()


def test_yambo_editor(loop, qtbot):
    """A yambo input: presets, the form, the table, the checks, the refresh."""
    from visual_workflows.core.yambo_refresh import compare
    from visual_workflows.gui.yambo_editor import YamboEditor
    from visual_workflows.yambopy_ext.io.yambo_input import read_yambo_input
    from test_yambo_refresh import TIRANT
    seen = []

    async def refresher(inp):
        seen.append(inp)
        return compare(inp, TIRANT["gw_all"], "5.3")
    e = YamboEditor(None, None, (5, 3), tasks=8, refresher=refresher)
    qtbot.addWidget(e)
    assert read_yambo_input(e.text()).flags[:3] == ["HF_and_locXC", "gw0", "ppa"]   # a new GW
    e.fields["NGsBlkXp"][1].setValue(3.0)
    bands = e.fields["GbndRnge"][1].boxes
    bands[0].setValue(1)
    bands[1].setValue(24)
    e.refresh_view()
    inp = read_yambo_input(e.text())
    assert (inp.get("NGsBlkXp"), inp.variable("NGsBlkXp").unit) == (3.0, "Ry")
    assert inp.block("GbndRnge").rows == [[1, 24]]
    # the table: every variable these runlevels read, with yambo's descriptions
    rows = {e.table.item(r, 0).text(): r for r in range(e.table.rowCount())}
    assert "EXXRLvcs" in rows and "Exchange" in e.table.item(rows["EXXRLvcs"], 2).text()
    e.table.item(rows["EXXRLvcs"], 1).setText("40 Ry")
    e.refresh_view()
    assert read_yambo_input(e.text()).variable("EXXRLvcs").unit == "Ry"
    e.set_text_value("NGsBlkXq", "3 Ry")                 # misspelt: marked, and the refresh says so
    e.refresh_view()
    rows = {e.table.item(r, 0).text(): r for r in range(e.table.rowCount())}
    assert "not read by this yambo" in e.table.item(rows["NGsBlkXq"], 2).text()
    run(loop, e.refresh_from_cluster())
    assert "Not read by this yambo" in e.refresh_report.text() and "NGsBlkXq" in e.refresh_report.text()
    assert e.complete_button.isEnabled()
    e.complete_button.click()
    assert read_yambo_input(e.text()).variable("VXCRLvcs").value == 7799      # yambo's value
    assert read_yambo_input(e.text()).variable("EXXRLvcs").value == 40        # ours kept
    # the BSE preset, for Visual Excitons
    e.set_runlevels(["em1s", "optics", "bss", "bse", "dipoles"])
    e.fields["BSSmod"][1].setCurrentText("h")
    e.refresh_view()
    problems = [e.problems.item(i).text() for i in range(e.problems.count())]
    assert any("Visual Excitons" in p or "diagonal" in p.lower() for p in problems)
    e.fields["BSSmod"][1].setCurrentText("d")
    e.fields["WRbsWF"][1].setChecked(True)
    e.refresh_view()
    assert not any("Visual Excitons" in e.problems.item(i).text() for i in range(e.problems.count()))
    # the form shows what the runlevels read, and what the input sets
    from visual_workflows.gui.yambo_editor import FORM
    row = {n: i for i, (n, _, _) in enumerate(FORM)}
    assert e.form.isRowVisible(row["DysSolver"])          # set by Complete above: shown, to remove
    bse = YamboEditor(None, "em1s\noptics\nbss\nbse\ndipoles\n", (5, 3))
    qtbot.addWidget(bse)
    assert bse.form.isRowVisible(row["BSEBands"]) and not bse.form.isRowVisible(row["DysSolver"])


def test_step_editor_edits_a_yambo_input(loop, qtbot, tmp_path):
    from visual_workflows.core.jobspec import Run
    from visual_workflows.core.profile import ClusterProfile, Partition, Program
    from visual_workflows.core.project import Project
    from visual_workflows.gui.step_editor import StepEditor
    from visual_workflows.gui.yambo_editor import YamboEditor
    from visual_workflows.yambopy_ext.io.yambo_input import read_yambo_input
    profile = ClusterProfile(name="T", connection=ConnectionSettings(host="h"),
                             partitions={"main": Partition("1-00:00:00", 48, 94.0)},
                             programs={"yambo": Program(["yambo/5.3-single-omp"],
                                                        executables={"yambo": "yambo"})})
    project = Project.create(tmp_path / "P", cluster="T")
    e = StepEditor(None, project, profile)
    qtbot.addWidget(e)
    e.name.setText("gw")
    e.runs.removeRow(0)
    e.add_run(Run("yambo", "yambo", "", jobs=["gw"]))
    e.runs.selectRow(0)
    editor = YamboEditor(e, None, (5, 3))
    editor.accept()
    run(loop, e._edit_yambo(0, "gw.in", editor))
    assert e.runs.cellWidget(0, 1).currentText() == "gw.in"
    assert read_yambo_input(e.input_text("gw.in")).has_flag("gw0")
    assert e._input_row() == 0 and e.edit_input.text() == "Edit input…"


def test_new_qe_chain_to_the_bse(window, loop, qtbot, tmp_path, monkeypatch):
    from fakes import pw_input, upf
    from visual_workflows.core.chain import check_chain
    from visual_workflows.core.profile import Partition, Program
    from visual_workflows.gui import project_view
    from visual_workflows.gui.project_view import NewProjectDialog
    from visual_workflows.gui.qe_chain_dialog import QeChainDialog
    from visual_workflows.yambopy_ext.io.yambo_input import read_yambo_input
    profile = add_lynx(window)
    profile.partitions = {"magma": Partition("", 96, 178.1, threads_per_core=2)}
    profile.programs = {"qe": Program([], executables={"pw": "pw.x"}),
                        "yambo": Program(["yambo/5.3-single-omp"], executables={"p2y": "p2y", "yambo": "yambo"})}
    pv = window.project
    d = NewProjectDialog(pv, pv.profiles(), "Lynx", str(tmp_path))
    d.name.setText("Si")
    run(loop, pv.new_project(d))
    (pv.project.path / "pseudos").mkdir()
    (pv.project.path / "pseudos" / "Si.upf").write_text(upf())
    c = QeChainDialog(pv, pv.project, profile)
    qtbot.addWidget(c)
    c.set_scf(pw_input())
    assert c.path_info.text().startswith("G X W K G L U W L K U X (the lattice's standard")   # fcc's
    first = c.density_info.text()
    assert first.startswith("<b>") and "k-points</b> along the path" in first
    c.density.setValue(40.0)
    assert int(c.density_info.text()[3:].split()[0]) > int(first[3:].split()[0])           # beside it
    c.density.setValue(20.0)
    c.path.setText("GXL")
    assert c.path_info.text() == "G X L"
    c.path.setText("")
    assert c.nscf_bands_info.text().startswith("4 occupied + 20 empty")
    assert c.bands_bands_info.text().startswith("4 occupied + 8 empty")
    c.bands.setChecked(False)
    assert not c.yambo.isChecked()
    c.yambo.setChecked(True)
    assert [b.value() for b in c.window] == [3, 6]                 # 4 occupied bands
    note = c.window_note.text()
    assert "1–4 are occupied (<b>valence</b>)" in note and "valence 3–4 (the 2 highest)" in note
    assert "conduction 5–6 (the 2 lowest)" in note
    c.window[0].setValue(2), c.window[1].setValue(7)
    assert "valence 2–4 (the 3 highest), conduction 5–7 (the 3 lowest)" in c.window_note.text()
    c.window[0].setValue(5)
    assert "do not straddle the gap" in c.window_note.text()
    c.window[0].setValue(3), c.window[1].setValue(6)
    assert "k4-03-p2y → k4-04-gw → k4-05-bse" in c.summary.text()
    c.gw.setChecked(False)
    c._accept()
    assert "needs the GW step" in c.summary.text() and c.result() != QDialog.Accepted
    c.bse.setCurrentIndex(2)                                       # scissor
    assert c.scissor.isEnabled() and "k4-04-bse" in c.summary.text()
    assert c._yambo_choices()["scissor_ev"] == 0.5 and c._yambo_choices()["scissor_from"] is None
    c.choose_scissor_from("/x/ndb.QP")                             # fitted when the chain is made
    assert not c.scissor.isEnabled() and "fitted to /x/ndb.QP" in c.scissor_from_label.text()
    assert c._yambo_choices()["scissor_from"] == "/x/ndb.QP" and c._yambo_choices()["scissor_ev"] is None
    c.choose_scissor_from("")
    assert c.scissor.isEnabled() and c._yambo_choices()["scissor_from"] is None
    assert c._yambo_choices()["bse_rim_w"] is True and c.bse_rim_w.isEnabled()     # as the GW
    c.bse_rim_w.setChecked(False)
    assert c._yambo_choices()["bse_rim_w"] is False
    c.bse_rim_w.setChecked(True)
    assert c._yambo_choices()["bse_solver"] == "full" and c.bse_solver.isEnabled()
    assert not c.bse_excitons.isEnabled() and c._yambo_choices()["bse_excitons"] is None
    c.bse_solver.setCurrentIndex(c.bse_solver.findData("fast"))
    assert c._yambo_choices()["bse_solver"] == "fast" and c.chain().bse_solver == "fast"
    assert c.bse_excitons.isEnabled() and c.bse_excitons.value() == 50
    c.bse_excitons.setValue(120)
    assert c.chain().bse_excitons == 120
    c.bse_solver.setCurrentIndex(c.bse_solver.findData("full"))
    assert c._yambo_choices()["bse_all_q"] is False
    c.bse_all_q.setChecked(True)
    assert c._yambo_choices()["bse_all_q"] is True
    c.bse_all_q.setChecked(False)
    c.gw.setChecked(True)
    c.bse.setCurrentIndex(1)
    assert c.gw_rim.isEnabled() and c._yambo_choices()["gw_rim"] is False         # bulk silicon
    c.gw_rim.setChecked(True)
    assert c.chain().gw_rim is True
    c.gw_rim.setChecked(False)
    assert c.yambo_resources.isEnabled() and c.chain().yambo_job is None   # as the pw.x steps
    c.yambo_tasks.setValue(1)
    c.yambo_threads.setValue(16)
    c._accept()
    assert c.result() == QDialog.Accepted

    async def answered(dialog):
        return QDialog.Accepted
    monkeypatch.setattr(project_view, "ask", answered)
    run(loop, pv.new_qe_chain(c))
    p = pv.project
    assert [s.id for s in p.steps] == ["k4-01-scf", "k4-02-nscf", "k4-03-p2y", "k4-04-gw", "k4-05-bse"]
    bse = read_yambo_input((p.steps[4].folder / "bse.in").read_text())
    assert bse.get("KfnQPdb") == "E < ../k4-04-gw/gw/ndb.QP" and bse.has_flag("WRbsWF")
    assert check_chain(p) == {}
    # The GW and BSE steps on 1 task × 16 threads, the pw.x steps as chosen
    assert (p.steps[3].job.tasks_per_node, p.steps[3].job.cpus_per_task) == (1, 16)
    assert (p.steps[4].job.tasks_per_node, p.steps[4].job.cpus_per_task) == (1, 16)
    assert p.steps[0].job.cpus_per_task == 1 and p.steps[0].job.tasks_per_node > 1
    # another chain, on another grid, from the same scf input
    from visual_workflows.core.project import Project
    from visual_workflows.yambopy_ext.qepy.pw_input import read_pw_input
    again = QeChainDialog(pv, p, profile)
    qtbot.addWidget(again)
    assert not again.scf_from.isHidden() and list(again.scf_steps()) == ["k4-01-scf"]
    again.scf_from_step("k4-01-scf")
    scf = read_pw_input(again.scf_text)
    first = read_pw_input((p.steps[0].folder / "scf.in").read_text())
    assert first.get("control", "max_seconds") is not None and scf.get("control", "max_seconds") is None
    assert scf.get("system", "ecutwfc") == first.get("system", "ecutwfc")
    assert again.scf_info.text().startswith("From k4-01-scf.") and again.nscf_bands_info.text().startswith("4 occupied")
    assert QeChainDialog(pv, Project.create(tmp_path / "empty", cluster="Lynx"), profile).scf_from.isHidden()


def test_results_window(window, tmp_path):
    from test_results import CONDUCTION, VALENCE, chain, outputs, write_save
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    pv.open_project(p.path)
    assert pv.results_button.isEnabled()
    from PySide6.QtWidgets import QPlainTextEdit
    pv.show_results()
    assert "No results downloaded yet" in pv.results_dialog.findChild(QPlainTextEdit).toPlainText()
    pv.results_dialog.close()
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    pv.show_results()
    tabs = pv.results_dialog.tabs
    assert [tabs.tabText(i) for i in range(tabs.count())] == ["Summary", "Report"]   # a SAVE only
    text = pv.results_dialog.findChild(QPlainTextEdit).toPlainText()
    assert "k6-03-p2y:" in text and "DFT gap 0.70 eV" in text
    page = tabs.widget(0)
    assert page.copied().split("\n")[1].startswith("k6-03-p2y\tSAVE\t0.700")
    page.view.sortByColumn(0, Qt.DescendingOrder)
    page.view.selectionModel().select(page.sorter.index(0, 0), QItemSelectionModel.Select)
    assert page.copied() == "Step\nk6-03-p2y"
    path = page.save_csv(str(tmp_path / "summary.csv"))
    assert path and (tmp_path / "summary.csv").read_text(encoding="utf-8").startswith('Step,Kind,"Gap, DFT (eV)"')
    pv.results_dialog.close()
    # excitons 0.1 meV apart: one set at 0.2 meV, two at 0.05 meV (and so the next time)
    from test_results import write_bse
    write_bse(outputs(p, "k6-05-bse") / "bse" / "ndb.BS_diago_Q1", [(2.0, 1.0), (2.0001, 1.0), (2.5, 0.5)])
    pv.show_results()
    d = pv.results_dialog
    assert d.degenerate.value() == pytest.approx(0.2)
    excitons = lambda: next(d.tabs.widget(i).table for i in range(d.tabs.count())     # noqa: E731
                            if d.tabs.tabText(i) == "Excitons")
    assert [row[3] for row in excitons().rows] == [2, 1]
    d.degenerate.setValue(0.05)
    d.regroup()
    assert [row[3] for row in excitons().rows] == [1, 1, 1]
    assert "within 0.05 meV" in d.findChild(QPlainTextEdit).toPlainText()
    d.close()
    pv.show_results()
    assert pv.results_dialog.degenerate.value() == pytest.approx(0.05)
    pv.results_dialog.close()


def test_diagnose_window(window, loop, local_cluster, tmp_path):
    from PySide6.QtWidgets import QPlainTextEdit
    from test_diagnosis import QE_STOP
    from visual_workflows.gui.project_view import NewProjectDialog
    home, slurm = local_cluster
    (tmp_path / "scf.sh").write_text("#!/bin/bash\ncat <<'EOF'\n" + QE_STOP + "EOF\nexit 1\n")
    pv = window.project
    d = NewProjectDialog(pv, pv.profiles(), "Lynx", str(tmp_path))
    d.name.setText("Si")
    run(loop, pv.new_project(d))
    pv.project.add_step("scf", tmp_path / "scf.sh")
    pv._update()

    assert not pv.diagnose_all_button.isVisibleTo(pv)      # nothing ended badly: hidden

    async def scenario():
        await pv.diagnose()                       # nothing ended badly yet
        assert "No step's latest job ended badly" in pv.status.text()
        await pv.submit()
        await slurm.wait(pv.project.step("scf").latest.id)
        # Diagnose all: the states refreshed first, so the failed job is found
        # without a Refresh
        await pv.diagnose(everything=True)

    run(loop, asyncio.wait_for(scenario(), 20))
    text = pv.diagnosis_dialog.findChild(QPlainTextEdit).toPlainText()
    assert "01-scf: job" in text and "A pseudopotential file was not found" in text
    assert pv.diagnose_all_button.isVisibleTo(pv)
    pv.diagnosis_dialog.close()


def test_open_in_excitons(window, loop, tmp_path, monkeypatch):
    from test_excitons import downloaded
    from visual_workflows.core import excitons
    started = []
    monkeypatch.setattr(excitons, "start", lambda args, wait=3.0: started.append(args))
    pv = window.project
    p = downloaded(tmp_path)
    pv.open_project(p.path)
    pv.select_steps(["k6-05-bse"])
    assert pv.step_excitons_button.isVisibleTo(pv)                # a BSE with results
    run(loop, pv.open_in_excitons())
    assert started and "--bse" in started[0] and "Visual Excitons started" in pv.status.text()
    pv.tree.clearSelection()
    run(loop, pv.open_in_excitons())
    assert started[1] == [str(p.path.resolve())]


def test_get_for_excitons_brings_what_a_bse_reads(window, loop, tmp_path, monkeypatch):
    from test_results import chain
    from visual_workflows.gui import project_view
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    pv.open_project(p.path)

    class Runner:
        transport = None

        async def remote_dir(self, step):
            return f"/remote/{step.id}"

    async def runner():
        return Runner()

    async def nothing(transport, folder):
        return []
    monkeypatch.setattr(pv, "runner", runner)
    monkeypatch.setattr(project_view, "scan", nothing)
    run(loop, pv.get_results(steps=[p.step("k6-05-bse")], mode="excitons"))
    assert "k6-03-p2y:" in pv.status.text() and "k6-04-gw:" in pv.status.text()
    run(loop, pv.get_results(steps=[p.step("k6-05-bse")], mode="default"))
    assert "k6-03-p2y:" not in pv.status.text() and "k6-05-bse:" in pv.status.text()


def test_open_in_excitons_without_wavefunctions(window, loop, tmp_path, monkeypatch):
    """A BSE step whose SAVE lacks its wave functions: asked first; got (the
    SAVE's step only, for Visual Excitons), opened without them, or nothing."""
    from test_excitons import downloaded
    from visual_workflows.core import excitons
    started, got, answers = [], [], []
    monkeypatch.setattr(excitons, "start", lambda args, wait=3.0: started.append(args))
    pv = window.project
    p = downloaded(tmp_path)
    save = p.step("k6-03-p2y").folder / "outputs" / "SAVE"
    (save / "ns.wf").unlink()
    pv.open_project(p.path)
    pv.select_steps(["k6-05-bse"])

    async def answer(owner):
        answers.append(owner.id)
        return answers_given.pop(0)

    async def get_results(steps=None, mode=None, **kw):
        got.append(([s.id for s in steps], mode))
        (save / "ns.wf").write_text("wf")

    monkeypatch.setattr(pv, "_ask_wavefunctions", answer)
    monkeypatch.setattr(pv, "get_results", get_results)
    answers_given = ["cancel", "open", "get"]
    run(loop, pv.open_in_excitons())
    assert answers == ["k6-03-p2y"] and not started and not got           # cancelled
    run(loop, pv.open_in_excitons())
    assert len(started) == 1 and not got                               # opened without
    run(loop, pv.open_in_excitons())
    assert got == [(["k6-03-p2y"], "excitons")] and len(started) == 2     # got, then opened
    run(loop, pv.open_in_excitons())                                   # there now: not asked
    assert len(answers) == 3 and len(started) == 3


def test_bands_window(window, tmp_path, monkeypatch):
    import numpy as np
    from test_bands import write
    from test_results import chain, outputs
    from visual_workflows.core import bands as bands_module
    monkeypatch.setattr(bands_module, "_weights", lambda path, nk: (np.array([0.25, 0.75]), 4, []))
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    write(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1")
    pv.open_project(p.path)
    pv.show_bands()
    d = pv.bands_dialog
    assert "8 electrons" in d.text.toPlainText() and "k6-05-bse BSEBands" in d.text.toPlainText()
    assert [page.table.name for page in d.table_pages] == ["Bands", "At the k-points", "Transitions"]
    assert d.table_pages[0].model.rowCount() == 8
    d.energy.setValue(3.0)
    assert "bands 2–6" in d.window_label.text() and "BSE size 3 × 2 × 4 = 24" in d.window_label.text()
    d.energy.setValue(0.5)
    assert d.window_label.text() == "no transition that low"
    d.grab()                                      # paints
    d.close()


def test_studies_window(window, tmp_path):
    from test_results import CONDUCTION, VALENCE, chain, outputs, si_qp, write_bse, write_save
    from visual_workflows.gui.study_view import NewStudyDialog
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    pv.open_project(p.path)
    pv.show_studies()
    d = pv.studies_dialog
    assert "No study yet" in d.verdict.text()
    form = NewStudyDialog(pv.project, "k6-05-bse", d)
    assert form.base.currentText() == "k6-05-bse"
    form.base.setCurrentText("k6-01-scf")                        # a pw.x step: its resources only
    assert [form.variable.itemText(i) for i in range(form.variable.count())] == ["threads", "tasks", "layout"]
    form.base.setCurrentText("k6-05-bse")
    assert form.variable.currentText() == "BSENGexx" and "Next here: <b>BSENGexx</b>" in form.order.text()
    form.base.setCurrentText("k6-04-gw")
    assert form.variable.currentText() == "EXXRLvcs" and "GW step" in form.order.text()
    form.base.setCurrentText("k6-05-bse")
    form.variable.setCurrentText("NGsBlkXs")
    form.values.setText("1, 2 3")
    d.new_study(dialog=form)
    assert d.study.currentText() == "k6-bse-NGsBlkXs" and d.table.rowCount() == 3
    states = pv.step_states()
    assert len(states) == len(pv.project.steps)                  # the view shows the new steps
    group = next(i for i in pv._all_items() if str(i.data(0, Qt.UserRole)).startswith("study:"))
    assert group.parent().data(0, Qt.UserRole) == "k6-05-bse" and group.childCount() == 3   # under its step
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    si_qp(outputs(p, "k6-04-gw") / "gw" / "ndb.QP")
    steps = d.project._raw["studies"][0]["steps"]
    for step_id, bright in zip(steps, (2.0, 2.2, 2.23)):
        write_bse(outputs(d.project, step_id) / "bse" / "ndb.BS_diago_Q1", [(bright, 1.0)])
    d.refresh()
    assert d.table.item(2, 3).text() == "2.230" and "from NGsBlkXs = 2 on" in d.verdict.text()
    # the plot: the quantity and its unit, a tick at each value, its points and rows chosen together
    assert d.plot.getAxis("left").labelText == "the lowest bright exciton (eV)"
    assert d.plot.getAxis("bottom").labelText == "NGsBlkXs (Ry)"
    assert d.plot.getAxis("bottom")._tickLevels[0] == [(1.0, "1"), (2.0, "2"), (3.0, "3")]
    d.table.selectRow(1)
    assert d.plot.chosen == 1
    spot = d.plot.dots.points()[2]
    d.plot._clicked(d.plot.dots, [spot])
    assert d.table.selectionModel().selectedRows()[0].row() == 2 and d.plot.chosen == 2
    d.quantity.setCurrentIndex(d.quantity.findData("bse-peak"))
    assert d.tolerance.value() == pytest.approx(0.1)
    d.quantity.setCurrentIndex(d.quantity.findData("bse-bright"))
    assert d.tolerance.value() == pytest.approx(0.05)
    d.grab()
    form.values.setText("1")
    d.new_study(dialog=form)
    assert d.verdict.text().startswith("Not made:")
    # more values join the study
    more = NewStudyDialog(pv.project, "k6-05-bse", d)
    assert more.variable.currentText() == "BSENGexx" and more.existing.isHidden()
    more.variable.setCurrentText("NGsBlkXs")
    assert not more.existing.isHidden() and "k6-bse-NGsBlkXs has 1, 2, 3" in more.existing.text()
    more.values.setText("5")
    d.new_study(dialog=more)
    assert d.study.count() == 1 and d.table.rowCount() == 4 and d.table.item(3, 0).text() == "5"
    bse = p.step("k6-05-bse").folder / "bse.in"                       # edited: a new study then
    bse.write_text(bse.read_text().replace("BSENGexx", "BSENGexx", 1) + "\n# edited\n")
    more.show_existing()
    assert "a new study, k6-bse-NGsBlkXs-2" in more.existing.text()
    # a name of one's own, the chain's tag in front
    named = NewStudyDialog(pv.project, "k6-05-bse", d)
    named.variable.setCurrentText("BSENGexx")
    assert named.name.placeholderText() == "k6-bse-BSENGexx"
    named.name.setText("bse exchange")
    assert "not a study's name" in named.existing.text()
    named.name.setText("exchange")
    assert named.existing.text() == "A new study, k6-exchange."
    named.name.setText("k6-bse-NGsBlkXs")
    assert "exists already, of NGsBlkXs on k6-05-bse" in named.existing.text()
    named.name.setText("exchange")
    named.values.setText("2 4")
    d.new_study(dialog=named)
    assert d.study.currentText() == "k6-exchange" and d.table.rowCount() == 2
    assert pv.project.step("k6-10-exchange-2").name == "exchange-2"
    d.close()


def test_spectra_window(window, tmp_path):
    from test_results import CONDUCTION, VALENCE, chain, outputs, write_bse, write_save
    from test_spectra import EXCITONS, write_eps
    from visual_workflows.core.studies import add_study
    from visual_workflows.gui.spectra_view import ABSOLUTE, RELATIVE, SpectraDialog
    from visual_workflows.gui.theme import colour
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    s = add_study(p, "k6-05-bse", "NGsBlkXs", [str(v) for v in range(1, 10)])     # 9 more BSE steps
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    for i, sid in enumerate(["k6-05-bse"] + s.steps):
        shifted = [(e + 0.01 * i, w) for e, w in EXCITONS]
        write_bse(outputs(p, sid) / "bse" / "ndb.BS_diago_Q1", shifted)
        if sid != s.steps[0]:
            write_eps(outputs(p, sid) / "o-bse.eps_q1_diago_bse", shifted, scale=1e8)
    pv.open_project(p.path)
    pv.show_spectra()
    d = pv.spectra_dialog
    assert d.list.count() == 10 and d.ticked() == ["k6-05-bse"]             # the study's copies not at first
    assert d.mode() == ABSOLUTE and "Im ε" in d.plot.getAxis("left").labelText
    assert d.table.rowCount() == 1 and d.table.item(0, 2).text() == "2.200 eV"
    d.set_ticked(s.steps[1])
    assert d.colour_of("k6-05-bse") == colour("series1", d) and d.colour_of(s.steps[1]) == colour("series2", d)
    d.set_ticked(s.steps[0])                                             # no ε₂: all relative
    assert d.mode() == RELATIVE and s.steps[0] in d.note.text()
    assert max(c.max() for c in d.drawn.values()) == pytest.approx(1.0)
    d.set_ticked("k6-05-bse", False)
    d.set_ticked(s.steps[2])                                             # the free colour; the others keep theirs
    assert d.colour_of(s.steps[2]) == colour("series1", d) and d.colour_of(s.steps[1]) == colour("series2", d)
    for sid in s.steps[3:]:
        d.set_ticked(sid)
    assert len(d.ticked()) == 8 and "At most 8" in d.note.text()
    lo, hi = d.view_range()
    assert lo == pytest.approx(d.w[0]) and hi < d.w[-1] + 1e-9
    d.save_image(str(tmp_path / "s.png"))
    d.save_image(str(tmp_path / "s.svg"))
    d.save_csv(str(tmp_path / "s.csv"))
    assert (tmp_path / "s.png").stat().st_size > 0 and "<svg" in (tmp_path / "s.svg").read_text()
    assert len((tmp_path / "s.csv").read_text().splitlines()[0].split(",")) == 9
    d.close()
    # chosen steps ticked (the selected ones, from the Project tab), those with no BSE left out
    d2 = SpectraDialog(p, [s.steps[4], "k6-01-scf"])
    assert d2.ticked() == [s.steps[4]]
    d2.close()


def test_changing_and_removing_a_study_in_the_window(window, tmp_path, monkeypatch):
    from test_results import chain
    from visual_workflows.core.studies import add_study
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    add_study(p, "k6-04-gw", "NGsBlkXp", ["1", "2"])
    pv.open_project(p.path)
    pv.show_studies()
    d = pv.studies_dialog
    assert d.change_button.isEnabled() and d.remove_button.isEnabled()
    d.change_values("2, 4 6")
    assert d.study.currentText() == "k6-gw-NGsBlkXp" and d.table.rowCount() == 3
    assert [d.table.item(i, 0).text() for i in range(3)] == ["2", "4", "6"]
    group = next(i for i in pv._all_items() if i.data(0, Qt.UserRole) == "study:k6-gw-NGsBlkXp")
    assert group.childCount() == 3                                     # the tree follows
    d.change_values("2 x")
    assert d.verdict.text().startswith("Not changed:") and d.table.rowCount() == 3
    # from the study's group in the steps, through its right-click menu
    from PySide6.QtWidgets import QInputDialog
    from visual_workflows.gui import study_view
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("2 4 6 8", True))
    def study_group():
        group = next(i for i in pv._all_items() if i.data(0, Qt.UserRole) == "study:k6-gw-NGsBlkXp")
        parent = group.parent()
        while parent is not None:
            parent.setExpanded(True)
            parent = parent.parent()
        return group
    group = study_group()
    pv._context_menu(pv.tree.visualItemRect(group).center())
    labels = {a.text(): a for a in pv.context_menu.actions()}
    labels["Change the study's values…"].trigger()
    d = pv.studies_dialog
    assert d.table.rowCount() == 4 and d.table.item(3, 0).text() == "8"
    pv.context_menu.close()
    monkeypatch.setattr(study_view.QMessageBox, "question", lambda *a, **k: study_view.QMessageBox.Yes)
    group = study_group()
    pv._context_menu(pv.tree.visualItemRect(group).center())
    {a.text(): a for a in pv.context_menu.actions()}["Remove the study…"].trigger()
    d = pv.studies_dialog
    assert d.study.count() == 0 and not d.remove_button.isEnabled()
    assert not any(str(i.data(0, Qt.UserRole)).startswith("study:") for i in pv._all_items())
    assert [s.id for s in pv.project.steps][-1] == "k6-05-bse"
    d.close()


def test_submit_says_again_only_for_steps_that_ran(window, tmp_path):
    """Selecting a completed step, then a study's group (copies not run):
    the label was left at "Submit again"."""
    from datetime import datetime, timezone

    from test_results import chain
    from visual_workflows.core.project import JobRecord
    from visual_workflows.core.scheduler import JobState
    from visual_workflows.core.studies import add_study
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    for sid in ("k6-04-gw", "k6-05-bse"):
        step = p.step(sid)
        step.jobs.append(JobRecord("1001", datetime.now(timezone.utc), JobState.COMPLETED, final=True))
        step.save()
    add_study(p, "k6-04-gw", "NGsBlkXp", ["2", "4"])
    pv.open_project(p.path)
    pv.select_steps(["k6-04-gw"])
    assert pv.submit_button.text() == "Submit again"
    pv.tree.clearSelection()
    group = next(i for i in pv._all_items() if i.data(0, Qt.UserRole) == "study:k6-gw-NGsBlkXp")
    group.setSelected(True)
    assert pv.selected_steps() == ["k6-06-gw-NGsBlkXp-2", "k6-07-gw-NGsBlkXp-4"]
    assert pv.submit_button.text() == "Submit 2"
    pv.select_steps(["k6-04-gw", "k6-05-bse"])
    assert pv.submit_button.text() == "Submit 2 again"
    pv.select_steps(["k6-06-gw-NGsBlkXp-2"])
    assert pv.submit_button.text() == "Submit"


def test_submitting_a_yambo_step_again_asks_whether_afresh(window, loop, tmp_path, monkeypatch):
    from datetime import datetime, timezone

    from test_results import chain
    from visual_workflows.core.project import JobRecord
    from visual_workflows.core.scheduler import JobState
    from visual_workflows.gui import project_view
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    gw = p.step("k6-04-gw")
    gw.jobs.append(JobRecord("1001", datetime.now(timezone.utc), JobState.FAILED, final=True))
    gw.save()
    pv.open_project(p.path)
    asked = []

    class Runner:
        warnings, cleared = {}, {}

        async def stale_databases(self, step):
            return []                                        # the same input as the failed job

        async def submit(self, steps, check=True, fresh=()):
            asked.append(set(fresh))
            self.cleared = {sid: ["gw"] for sid in fresh}
            return [(s, "1002") for s in steps]

    async def runner():
        return Runner()
    monkeypatch.setattr(pv, "runner", runner)
    for answer, expected in (("Start afresh", {"k6-04-gw"}), ("Keep them", set()), ("Cancel", None)):
        async def click(box, answer=answer):
            assert "ended failed" in box.text() and "(gw/)" in box.text()
            next(b for b in box.buttons() if b.text().replace("&", "") == answer).click()
        monkeypatch.setattr(project_view, "ask", click)
        pv.select_steps(["k6-04-gw"])
        before = len(asked)
        run(loop, pv.submit())
        if expected is None:
            assert len(asked) == before                       # nothing submitted
        else:
            assert asked[-1] == expected
    assert "Started afresh" not in pv.status.text()          # the last (kept) submission's
    assert pv.watch.isChecked()                              # Submit starts the 60 s refresh
    pv.watch.setChecked(False)
    # completed with the same input: asked too, yambo would read its results
    # (a timing rerun of 28 s instead of 4 min)
    gw.jobs[-1].state = JobState.COMPLETED
    gw.save()
    pv.reload_if_stale()
    async def click(box):
        assert "ended completed" in box.text() and "compute everything again" in box.informativeText()
        next(b for b in box.buttons() if b.text().replace("&", "") == "Start afresh").click()
    monkeypatch.setattr(project_view, "ask", click)
    pv.select_steps(["k6-04-gw"])
    run(loop, pv.submit())
    assert asked[-1] == {"k6-04-gw"}
    # a pw.x step is not asked about
    async def never(box):
        raise AssertionError("asked")
    monkeypatch.setattr(project_view, "ask", never)
    pv.select_steps(["k6-01-scf"])
    run(loop, pv.submit())
    assert asked[-1] == set()


def test_a_resources_study_in_the_window(window, tmp_path):
    from datetime import datetime, timedelta, timezone

    from test_results import chain
    from visual_workflows.core.project import JobRecord
    from visual_workflows.core.scheduler import JobState
    from visual_workflows.core.studies import add_study
    from visual_workflows.gui.study_view import NewStudyDialog
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    s = add_study(p, "k6-04-gw", "threads", ["8", "16"])
    start = datetime(2026, 12, 1, 10, tzinfo=timezone.utc)
    for sid, minutes in zip(s.steps, (10, 6)):
        step = p.step(sid)
        step.jobs.append(JobRecord("1", start, JobState.COMPLETED, final=True, started=start,
                                   ended=start + timedelta(minutes=minutes)))
        step.save()
    pv.open_project(p.path)
    pv.show_studies()
    d = pv.studies_dialog
    assert d.table.horizontalHeaderItem(3).text() == "Result (s)"
    assert [d.table.item(i, 3).text() for i in range(2)] == ["10 min 00 s", "6 min 00 s"]
    assert "1.67× as fast as 8" in d.verdict.text() and "Fastest: threads = 16" in d.verdict.text()
    # the tolerance: a share of the fastest time, in %, not eV; the band shades it
    assert d.tolerance.suffix() == " %" and d.tolerance.value() == 10
    assert d.plot.band.getRegion() == pytest.approx((360, 396))
    d.tolerance.setValue(80)
    assert "within 80 % of the fastest" in d.verdict.text() and "from threads = 8 on" in d.verdict.text()
    assert d.plot.band.getRegion() == pytest.approx((360, 648))
    add_study(d.project, "k6-04-gw", "NGsBlkXp", ["2", "4"])     # a convergence study: back in eV
    d.reload("k6-gw-NGsBlkXp")
    assert d.tolerance.suffix() == " eV" and d.tolerance.value() == pytest.approx(0.05)
    d.reload("k6-gw-threads")
    assert d.tolerance.suffix() == " %" and d.tolerance.value() == 10
    form = NewStudyDialog(pv.project, "k6-04-gw", d)
    assert "threads" in [form.variable.itemText(i) for i in range(form.variable.count())]
    form.variable.setCurrentText("threads")
    assert "k6-gw-threads has 8, 16" in form.existing.text()
    d.close()


def test_studies_opens_on_the_selected_study(window, tmp_path):
    from test_results import chain
    from visual_workflows.core.studies import add_study
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    add_study(p, "k6-04-gw", "EXXRLvcs", ["5", "10"])
    add_study(p, "k6-04-gw", "NGsBlkXp", ["2", "4"])
    bse = add_study(p, "k6-05-bse", "NGsBlkXs", ["1", "2"])
    pv.open_project(p.path)

    def opened():
        pv.show_studies()
        name = pv.studies_dialog.study.currentText()
        pv.studies_dialog.close()
        return name
    group = next(i for i in pv._all_items() if i.data(0, Qt.UserRole) == "study:k6-gw-EXXRLvcs")
    pv.tree.clearSelection()
    group.setSelected(True)
    assert opened() == "k6-gw-EXXRLvcs"                          # its group
    pv.select_steps([bse.steps[1]])
    assert opened() == "k6-bse-NGsBlkXs"                         # one of its copies
    pv.select_steps(["k6-04-gw"])
    assert opened() == "k6-gw-NGsBlkXp"                          # a step studied: its latest study
    pv.select_steps(["k6-01-scf"])
    assert opened() == "k6-gw-EXXRLvcs"                          # none: the first


def test_chains_in_the_tree(window, tmp_path):
    from test_chains import chain, project
    from visual_workflows.core.qe_chain import add_qe_chain
    from visual_workflows.core.studies import add_study
    from visual_workflows.gui.qe_chain_dialog import QeChainDialog
    pv = window.project
    p = project(tmp_path)
    add_qe_chain(p, chain(gw=True, bse="gw"), yambo_version=(5, 3))
    add_qe_chain(p, chain((8, 8, 8), bse="scissor", scissor_ev=0.5), yambo_version=(5, 3))
    add_study(p, "k6-04-gw", "NGsBlkXp", ["2", "4"])
    script = tmp_path / "run.sh"
    script.write_text("#!/bin/bash\n")
    p.add_step("relax", script)
    pv.open_project(p.path)
    top = [pv.tree.topLevelItem(i) for i in range(pv.tree.topLevelItemCount())]
    assert [i.text(0) for i in top] == ["k6 · 6×6×6 · GW + BSE", "k8 · 8×8×8 · BSE with a scissor", "01-relax"]
    assert top[0].text(1) == "7 steps · none run yet" and top[0].isExpanded()
    k6 = [top[0].child(i).text(0) for i in range(top[0].childCount())]
    assert k6 == ["k6-01-scf", "k6-02-nscf", "k6-03-p2y", "k6-04-gw", "k6-05-bse"]   # the study under k6-04-gw
    # the chain stands for its steps, its study's copies too
    top[1].setSelected(True)
    assert pv.selected_steps() == ["k8-01-scf", "k8-02-nscf", "k8-03-p2y", "k8-04-bse"]
    pv.tree.clearSelection()
    top[0].setSelected(True)
    assert len(pv.selected_steps()) == 7 and "k6-06-gw-NGsBlkXp-2" in pv.selected_steps()
    assert "k6-01-scf" in pv.step_states() and not any(k.startswith("chain:") for k in pv.step_states())
    # closed groups stay closed; renamed, its label only
    top[1].setExpanded(False)
    pv.rename_chain("k8", "dense, scissor")
    top = [pv.tree.topLevelItem(i) for i in range(pv.tree.topLevelItemCount())]
    assert top[1].text(0) == "k8 · dense, scissor" and not top[1].isExpanded()
    assert pv.project.chain("k8").steps[0] == "k8-01-scf"
    # the chain window: its tag and name, by default from what it computes
    d = QeChainDialog(pv, pv.project, add_lynx(window))
    d.set_scf(pw_input_text())
    d.grid[0].setValue(8), d.grid[1].setValue(8), d.grid[2].setValue(8)
    assert d.tag.placeholderText() == "k8b" and d.title.placeholderText().startswith("8×8×8")
    assert "Steps: k8b-01-scf → k8b-02-nscf" in d.summary.text()
    d.tag.setText("dense")
    assert "Steps: dense-01-scf" in d.summary.text() and d.chain().tag == "dense"
    assert d.chain().title == d.title.placeholderText()
    d.tag.setText("k6")
    d._accept()
    assert "tagged k6 already" in d.summary.text()
    d.tag.setText("6x")
    d._accept()
    assert "not a tag" in d.summary.text()
    d.close()


def pw_input_text():
    from fakes import pw_input
    return pw_input(control="")


def test_bands_window_fits_the_windows(window, tmp_path, monkeypatch):
    import numpy as np
    from test_bands import write
    from test_results import chain, outputs
    from visual_workflows.core import bands as bands_module
    from visual_workflows.yambopy_ext.io.yambo_input import read_yambo_input
    monkeypatch.setattr(bands_module, "_weights", lambda path, nk: (np.array([0.25, 0.75]), 4, []))
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    write(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1")
    pv.open_project(p.path)
    pv.show_bands()
    d = pv.bands_dialog
    assert d.fit_button.isEnabled() and "bands 2–6 hold them whole" in d.text.toPlainText()
    d.fit_button.click()
    assert "Fitted 2 windows." in d.text.toPlainText()
    assert read_yambo_input((p.step("k6-05-bse").folder / "bse.in").read_text()).block("BSEBands").rows == [[2, 6]]
    d.close()


def test_yambo_editor_warns_of_a_large_bse(qtbot):
    from visual_workflows.gui.yambo_editor import YamboEditor
    text = 'optics\nbse\nbss\nBSSmod= "d"\nWRbsWF\n% BSEBands\n 1 | 24 |\n%\n'

    def problems(editor):
        editor.refresh_view()
        return " ".join(editor.problems.item(i).text() for i in range(editor.problems.count()))
    e = YamboEditor(None, text, (5, 3), save_numbers=(4, 512))      # 4 × 20 × 512 = 40960
    qtbot.addWidget(e)
    assert "a BSE of 40960 transitions" in problems(e)
    e.fields["BSSmod"][1].setCurrentText("s")
    assert "without BSSNEig" in problems(e)
    unknown = YamboEditor(None, text, (5, 3))                         # no SAVE known: no size
    qtbot.addWidget(unknown)
    assert "transitions" not in problems(unknown)


def test_yambo_editor_fits_a_scissor(qtbot, tmp_path):
    from test_scissor import write_exact
    from visual_workflows.gui.yambo_editor import YamboEditor
    from visual_workflows.yambopy_ext.io.yambo_input import read_yambo_input
    write_exact(tmp_path / "ndb.QP")
    text = 'optics\nbse\nbss\nBSSmod= "d"\nWRbsWF\nKfnQPdb= "E < ../gw/ndb.QP"\n% BSEBands\n 3 | 6 |\n%\n'
    e = YamboEditor(None, text, (5, 3), save_numbers=(4, 8))
    qtbot.addWidget(e)
    e.scissor_from_gw(str(tmp_path / "ndb.QP"))
    inp = read_yambo_input(e.text())
    assert inp.block("KfnQP_E").rows == [[0.6, 1.05, 1.02]] and inp.get("KfnQPdb") is None
    assert "fitted to bands 3–6" in e.refresh_report.text()
    e.fields["KfnQP_E"][1].setValue(0.4)                           # the shift edited: stretches kept
    assert read_yambo_input(e.text()).block("KfnQP_E").rows == [[0.4, 1.05, 1.02]]
    e.scissor_from_gw(str(tmp_path / "none" / "ndb.QP"))
    assert e.refresh_report.text().startswith("No scissor:")


def test_widgets_sized_to_their_contents(window):
    """Spinners, combo boxes and buttons keep their contents' width; text
    fields stretch; a row of fixed widgets keeps its spare room at its end;
    cell editors in tables are left alone (the user's comment, GUI redesign)."""
    from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLineEdit, QSizePolicy,
                                   QSpinBox, QTableWidget)
    d = QDialog(window)
    form = QFormLayout(d)
    spin, text = QSpinBox(), QLineEdit()
    combo = QComboBox(editable=True)
    combo.lineEdit().setPlaceholderText("none (the cluster's default)")
    row = QHBoxLayout()
    grid = [QSpinBox() for _ in range(3)]
    for g in grid:
        row.addWidget(g)
    table = QTableWidget(1, 1)
    cell = QSpinBox()
    table.setCellWidget(0, 0, cell)
    form.addRow("n", spin)
    form.addRow("name", text)
    form.addRow("QOS", combo)
    form.addRow("grid", row)
    form.addRow(table)
    d.show()
    assert spin.sizePolicy().horizontalPolicy() == QSizePolicy.Fixed
    assert text.sizePolicy().horizontalPolicy() != QSizePolicy.Fixed
    assert combo.minimumContentsLength() >= len("none (the cluster's default)")
    assert row.itemAt(row.count() - 1).spacerItem() is not None          # spare room at the end
    assert cell.sizePolicy().horizontalPolicy() != QSizePolicy.Fixed     # a cell editor: untouched
    d.close()


def test_project_tab_around_the_selected_step(window, tmp_path):
    """The GUI redesign's stage 2: the selected step's state and only the
    actions that fit it; a study's group standing for its steps; the context
    menu; the project-wide actions apart; no project, New and Open."""
    from test_results import CONDUCTION, VALENCE, chain, outputs, write_bse, write_save
    from visual_workflows.core.studies import add_study
    pv = window.project
    assert pv.pages.currentIndex() == 0 and pv.new_button.isVisibleTo(pv)       # no project open
    p = chain(tmp_path, gw=True, bse="gw")
    add_study(p, "k6-05-bse", "NGsBlkXs", ["1", "2"])
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    write_bse(outputs(p, "k6-05-bse") / "bse" / "ndb.BS_diago_Q1", [(2.0, 1.0)])
    pv.open_project(p.path)
    assert pv.pages.currentIndex() == 1 and "Select a step" in pv.step_label.text()
    visible = lambda: {b.text() for b in pv.step_buttons if b.isVisibleTo(pv)}
    pv.select_steps(["k6-03-p2y"])
    assert "Bands" in visible() and "Study…" not in visible() and "Cancel job" not in visible()
    pv.select_steps(["k6-05-bse"])
    assert {"Edit…", "Submit", "Study…", "Visual Excitons", "Results"} <= visible()
    assert "Bands" not in visible() and "Diagnose" not in visible() and "<b>k6-05-bse</b> (BSE)" in pv.step_label.text()
    pv.step_tabs.setCurrentIndex(1)                                   # Input
    assert pv.input_choice.currentText() == "bse.in" and "BSEBands" in pv.input_view.toPlainText()
    pv.step_tabs.setCurrentIndex(2)                                   # Script
    assert pv.script_view.toPlainText().startswith(("#!/bin/bash", "(No job script yet"))
    pv.step_tabs.setCurrentIndex(3)                                   # Results
    assert "BSE at Q = 0" in pv.results_view.toPlainText()
    group = next(i for i in pv._all_items() if str(i.data(0, Qt.UserRole)).startswith("study:"))
    pv.tree.clearSelection()
    group.setSelected(True)
    assert pv.selected_steps() == [s.id for s in pv.project.steps if "NGsBlkXs" in s.id]
    assert "<b>2 steps</b>" in pv.step_label.text() and "Edit…" not in visible()
    pv.select_steps(["k6-05-bse"])
    rect = pv.tree.visualItemRect(next(i for i in pv._all_items() if i.data(0, Qt.UserRole) == "k6-05-bse"))
    pv._context_menu(rect.center())
    assert {"Edit…", "Visual Excitons"} <= {a.text() for a in pv.context_menu.actions()}
    pv.context_menu.close()


def test_dialogs_in_sections(window, tmp_path):
    """The GUI redesign's stage 3: the QE chain dialog's sections, one page
    each (those whose steps are off greyed), the band window from the scf;
    the step editor's checks first, its job script in a tab."""
    from test_results import chain
    from visual_workflows.core.profile import Partition
    from visual_workflows.gui.qe_chain_dialog import QeChainDialog
    from visual_workflows.gui.step_editor import StepEditor
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    pv.open_project(p.path)
    profile = add_lynx(window)
    profile.partitions = {"magma": Partition("", 96, 178.1, threads_per_core=2)}
    d = QeChainDialog(pv, pv.project, profile)
    assert d.sections.count() == 5 and d.section_pages.currentIndex() == 0
    assert not d.back_button.isEnabled() and d.window[0].text() == "from the scf"
    assert d.sections.item(3).font().italic()                      # GW and BSE: off by default
    d.next_button.click()
    assert d.section_pages.currentIndex() == 1 and d.back_button.isEnabled()
    d.yambo.setChecked(True)
    assert not d.sections.item(3).font().italic()
    assert d._yambo_choices()["yambo_bands"] is None               # from the occupied bands
    e = StepEditor(pv, pv.project, profile, pv.project.step("k6-05-bse"))
    assert e.right_tabs.tabText(1) == "Job script" and e.right_tabs.currentIndex() == 0
    assert e.right_tabs.tabText(0).startswith("Checks")
    d.close()
    e.close()


def test_bands_window_draws_gw_and_the_band_structure(window, tmp_path, monkeypatch):
    """The Bands window: a GW's energies over the DFT ones, the band structure
    of a bands step (selected: its tab first), hovering, saving images."""
    import numpy as np
    from test_band_structure import path_kpoints, qe_xml
    from test_results import CONDUCTION, VALENCE, outputs, si_qp, write_save
    from visual_workflows.core import bands as bands_module
    from visual_workflows.core.jobspec import JobSpec
    from visual_workflows.core.kpoints import Grid, band_path
    from visual_workflows.core.project import Project as ProjectFiles
    from visual_workflows.core.qe_chain import QeChain, add_qe_chain
    from visual_workflows.core.structure import Structure
    from fakes import pw_input, upf
    monkeypatch.setattr(bands_module, "_weights", lambda path, nk: (np.full(nk, 1 / nk), 8 * nk, []))
    p = ProjectFiles.create(tmp_path / "Si", cluster="Local")
    (p.path / "pseudos").mkdir()
    (p.path / "pseudos" / "Si.upf").write_text(upf())
    scf = pw_input(control="")
    bp = band_path(Structure.from_pw_input(scf), "GX", npoints=12)
    add_qe_chain(p, QeChain(scf, JobSpec("cpu", 1, 4, 1, "8G", "01:00:00"), nscf_grid=Grid((6, 6, 6)),
                            nscf_nbnd=24, gw=True, bse="gw", bands_path=bp, bands_nbnd=8),
                 yambo_version=(5, 3))
    write_save(outputs(p, "k6-03-p2y") / "SAVE" / "ns.db1", VALENCE, CONDUCTION)
    si_qp(outputs(p, "k6-04-gw") / "gw" / "ndb.QP")
    kpts = path_kpoints(bp)
    qe_xml(outputs(p, "k6-06-bands") / "bands.xml", kpts, [[-5, -2, -1, 0.5, 1.6, 3, 4, 5]] * len(kpts))
    pv = window.project
    pv.open_project(p.path)
    pv.select_steps(["k6-06-bands"])
    assert pv.bands_button.isVisibleTo(pv)                     # a band structure downloaded
    pv.show_bands()
    d = pv.bands_dialog
    assert d.tabs.tabText(d.tabs.currentIndex()) == "Band structure"
    assert d.windowTitle() == "Bands · Si" and d.summary.text().startswith("SAVE of k6-03-p2y · ")
    assert [label for _, label in d.structures[0][1].ticks] == ["Γ", "X"]
    assert "k6-06-bands: " in d.path_note.text()
    # the GW of k6-04-gw, drawn and in the summary
    assert d.gw.count() == 2 and d.gw.currentData() == "k6-04-gw"
    assert "GW of k6-04-gw: gap 1.25 eV" in d.summary.text() and d.gw_items
    levels = d._gw_levels(d._qp())
    assert max(v for (b, _), v in levels.items() if b == 4) == pytest.approx(0.0, abs=1e-6)
    d.gw.setCurrentIndex(0)
    assert not d.gw_items
    assert "GW of k6-04-gw: gap 1.25 eV" in d.summary.text()            # still told, not drawn
    # hovering a level names it
    d.tabs.setCurrentIndex(0)
    d.resize(1000, 780)
    d.show()
    QApplication.processEvents()
    # switching the GW drawn leaves the header, and so the plots, as they are
    height, header = d.ladder.vb.sceneBoundingRect().height(), d.summary.text()
    d.gw.setCurrentIndex(1)
    QApplication.processEvents()
    assert d.summary.text() == header and d.ladder.vb.sceneBoundingRect().height() == height
    level = float(d.sb.save.energies[0, 0, 3])
    d._hovered(d.ladder.vb.mapViewToScene(QPointF(1.0, level)))
    assert "band 4" in d.hover.text() and "k1" in d.hover.text()
    # beside each other: plot areas of the same height, each energy at the same height
    for plot, dos in ((d.ladder, d.dos), (d.path_plot, d.path_dos)):
        d.tabs.setCurrentIndex(0 if plot is d.ladder else 1)
        QApplication.processEvents()
        a, b = plot.vb.sceneBoundingRect(), dos.vb.sceneBoundingRect()
        assert (a.top(), a.height()) == pytest.approx((b.top(), b.height()), abs=0.5)
        for energy in (-3.0, 0.0, 2.0):
            assert plot.vb.mapViewToScene(QPointF(1.0, energy)).y() == \
                pytest.approx(dos.vb.mapViewToScene(QPointF(0.0, energy)).y(), abs=0.5)
    d.tabs.setCurrentIndex(0)
    d.save_image(str(tmp_path / "bands.png"))
    d.tabs.setCurrentIndex(1)
    d.save_image(str(tmp_path / "path.svg"))
    assert (tmp_path / "bands.png").stat().st_size > 0 and (tmp_path / "path.svg").stat().st_size > 0
    d.close()


def test_recent_projects_on_the_start_page(window, loop, tmp_path, monkeypatch):
    from visual_workflows.gui import project_view
    """The start page lists the recent projects (as Visual Excitons its
    sessions): opened with a click, greyed when gone, removed from the list;
    File ▸ Close project returns to it."""
    from visual_workflows.core.project import Project as ProjectFiles
    from visual_workflows.gui.project_view import forget_project, recent_projects
    pv = window.project
    for path in recent_projects():
        forget_project(path)
    pv.fill_recent()
    assert not pv.recent_links and pv.recent_empty.isVisibleTo(pv)
    si = ProjectFiles.create(tmp_path / "Si", cluster="Lynx")
    hbn = ProjectFiles.create(tmp_path / "hBN", cluster="Lynx")
    pv.open_project(si.path)
    pv.open_project(hbn.path)
    assert window.close_action.isEnabled()
    window.close_action.trigger()
    assert pv.project is None and pv.pages.currentIndex() == 0 and not window.close_action.isEnabled()
    links = [(link.text(), link.description()) for link in pv.recent_links]
    assert links[0][0] == "hBN" and links[1][0] == "Si"                  # the latest first
    assert "cluster Lynx · 0 steps" in links[0][1] and str(hbn.path) in links[0][1]
    # a project whose folder is gone: greyed
    import shutil
    shutil.rmtree(si.path)
    pv.fill_recent()
    gone = pv.recent_links[1]
    assert "(not found)" in gone.description() and gone.property("found") is False
    # still enabled: a disabled widget gets no right-click, so it could not be removed
    assert gone.isEnabled() and not pv.forget_missing_button.isHidden()
    hits = []
    gone.customContextMenuRequested.connect(lambda pos: hits.append(pos))
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QContextMenuEvent
    QApplication.instance().notify(gone, QContextMenuEvent(QContextMenuEvent.Mouse, QPoint(5, 5),
                                                           gone.mapToGlobal(QPoint(5, 5))))
    assert hits and "Remove from the list" in [a.text() for a in pv._last_menu.actions()]
    pv._last_menu.close()
    # clicking it asks; Cancel keeps it, the button removes every missing one
    async def cancel(box):
        box.button(QMessageBox.Cancel).click()
    monkeypatch.setattr(project_view, "ask", cancel)
    run(loop, pv._forget_missing_one(str(si.path)))
    assert len(pv.recent_links) == 2
    window._fill_recent_menu()
    assert window.recent_menu.actions()[1].text() == f"{si.path} (not found)"
    pv.forget_missing_button.click()
    assert [link.text() for link in pv.recent_links] == ["hBN"] and pv.forget_missing_button.isHidden()
    assert [a.text() for a in window.recent_menu.actions()] == [str(hbn.path)]      # the menu follows
    pv.recent_links[0].click()
    assert pv.project is not None and pv.project.name == "hBN"
    assert window.recent_menu.actions()[0].text() == str(hbn.path)


def test_the_wavefunctions_question(window, loop, monkeypatch):
    """Its three answers, and no Get them first without a step holding the SAVE."""
    from visual_workflows.gui import project_view
    pv = window.project
    owner = type("Step", (), {"id": "03-p2y"})()
    for label, expected in (("Get them first", "get"), ("Open without them", "open"), ("Cancel", "cancel")):
        async def click(box, label=label):
            next(b for b in box.buttons() if b.text().replace("&", "") == label).click()
            return 0
        monkeypatch.setattr(project_view, "ask", click)
        assert run(loop, pv._ask_wavefunctions(owner)) == expected

    async def labels(box):
        seen.extend(b.text().replace("&", "") for b in box.buttons())
        return 0
    seen = []
    monkeypatch.setattr(project_view, "ask", labels)
    run(loop, pv._ask_wavefunctions(None))
    assert "Get them first" not in seen and "Open without them" in seen


def test_closing_the_program_after_the_project_tab(tmp_path):
    """The program ends cleanly when its window closes, also after the
    Project tab was shown (a race left asyncio's loop stopped before the wait
    on it ended: "Event loop stopped before Future completed")."""
    import os
    import subprocess
    import sys
    script = (
        "from PySide6.QtCore import QTimer\n"
        "from visual_workflows.gui import main as gui_main, main_window\n"
        "original = main_window.MainWindow.__init__\n"
        "def init(self, *a, **k):\n"
        "    original(self, *a, **k)\n"
        "    QTimer.singleShot(200, lambda: self.tabs.setCurrentWidget(self.project))\n"
        "    QTimer.singleShot(600, self.close)\n"
        "main_window.MainWindow.__init__ = init\n"
        "raise SystemExit(gui_main.main())\n")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_CONFIG_HOME=str(tmp_path / "config"),
               HOME=str(tmp_path))
    done = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True,
                          timeout=60)
    assert done.returncode == 0, done.stderr
    assert "Traceback" not in done.stderr and "destroyed but it is pending" not in done.stderr


def test_colours_for_light_and_dark_desktops(qtbot):
    """The program's own colours in a shade for the palette: a dark window, the dark shades."""
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QWidget
    from visual_workflows.gui.project_view import STATE_COLORS
    from visual_workflows.gui.theme import COLOURS, colour, is_dark
    light, dark = QWidget(), QWidget()
    qtbot.addWidget(light)
    qtbot.addWidget(dark)
    for widget, window in ((light, "#f0f0f0"), (dark, "#2b2b2b")):
        palette = widget.palette()
        palette.setColor(QPalette.Window, QColor(window))
        widget.setPalette(palette)
    assert not is_dark(light) and is_dark(dark)
    assert colour("running", light).name() == "#1565c0" and colour("running", dark).name() == "#64b5f6"
    assert colour("gap", alpha=90).alpha() == 90
    assert set(STATE_COLORS.values()) <= set(COLOURS)
    def contrast(a, b):                          # WCAG's ratio
        def lum(h):
            c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4
                 for x in (QColor(h).redF(), QColor(h).greenF(), QColor(h).blueF())]
            return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
        hi, lo = sorted((lum(a), lum(b)), reverse=True)
        return (hi + 0.05) / (lo + 0.05)
    for name, (on_light, on_dark) in COLOURS.items():
        # each shade stands out from its background
        if name.startswith("series"):                # curves, named by a legend: 2:1 and 3:1 at least
            assert contrast(on_light, "#ffffff") >= 2 and contrast(on_dark, "#191919") >= 3, name
        else:
            assert QColor(on_light).lightness() < 200 and QColor(on_dark).lightness() > 100, name


def test_a_refresh_updates_the_tree_in_place(window, tmp_path):
    """The 60 s refresh rebuilt the tree each time, and PySide 6.12 crashed
    deleting a study's items (a child's wrapper freed before its item): the
    same rows keep their items, only their texts change."""
    from datetime import datetime, timezone

    from test_results import chain
    from visual_workflows.core.project import JobRecord
    from visual_workflows.core.scheduler import JobState
    from visual_workflows.core.studies import add_study
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    study = add_study(p, "k6-04-gw", "NGsBlkXp", ["2", "4"]).name
    pv.open_project(p.path)
    copy = pv.project.step("k6-06-gw-NGsBlkXp-2")
    before = dict(pv._items)
    assert pv._items[copy.id].parent() is pv._items[f"study:{study}"]
    pv.select_steps([copy.id])
    copy.jobs.append(JobRecord("7", datetime.now(timezone.utc), JobState.RUNNING))
    pv._update()
    assert all(pv._items[k] is i for k, i in before.items())          # the same items
    assert pv.step_states()[copy.id] == "running" and pv.selected_steps() == [copy.id]
    copy.jobs[-1].state = JobState.COMPLETED
    pv._update()
    assert pv._items[copy.id].foreground(1).style() != Qt.NoBrush
    add_study(pv.project, "k6-04-gw", "NGsBlkXp", ["6"])            # a new row: built again
    pv._update()
    assert "k6-08-gw-NGsBlkXp-6" in pv._items and pv.selected_steps() == [copy.id]
    assert pv._items[copy.id].isSelected() and pv._items[f"study:{study}"].isExpanded()


def test_node_scratch_in_the_cluster_window(window):
    profile = add_lynx(window)
    e = window.editor
    e.node_scratch.setText("/scratch/magma/$USER")
    assert e.save()
    assert window.current_profile().node_scratch == "/scratch/magma/$USER"
    assert "node a job runs on" in e.node_scratch.placeholderText() and "one-node" in e.node_scratch.toolTip()


def test_resources_of_several_steps(window, loop, tmp_path, monkeypatch):
    """Resources… on a study's group: only the ticked resources change, on
    every copy; a preset saved, applied (here and in the step editor) and
    removed."""
    from test_results import chain
    from visual_workflows.core.profile import Partition
    from visual_workflows.core.studies import add_study
    from visual_workflows.gui.resources_view import NO_PRESET, ResourcesDialog
    from visual_workflows.gui.step_editor import StepEditor
    profile = add_lynx(window)
    profile.partitions = {"magma": Partition("", 48, 180.0), "novas": Partition("", 48, 180.0)}
    profile.save()
    p = chain(tmp_path, gw=True, bse="gw")
    study = add_study(p, "k6-05-bse", "layout", ["1x24", "4x6"])
    toml = p.path / "project.toml"
    toml.write_text(toml.read_text().replace('cluster = "Local"', 'cluster = "Lynx"'))
    pv = window.project
    pv.open_project(p.path)
    pv.select_steps(study.steps)
    assert pv.resources_button.isVisibleTo(pv)
    copies = [pv.project.step(i) for i in study.steps]
    d = ResourcesDialog(pv._profile(), copies, pv)
    assert d.windowTitle() == "Resources · 2 steps"
    assert d.nows["tasks_per_node"].text() == "now 1, 4" and d.nows["memory"].text() == "now 8G"
    assert not any(t.isChecked() for t in d.ticks.values())
    d.fields["memory"].setText("32G")
    d.fields["memory"].textEdited.emit("32G")                     # as typed: ticked
    d.fields["nodelist"].text.setText("novas03")
    d.fields["partition"].setCurrentText("novas")
    assert {k for k, t in d.ticks.items() if t.isChecked()} == {"memory", "nodelist", "partition"}
    d.preset_name.setText("BSE on novas03")
    assert d.save_preset() and "Saved the preset 'BSE on novas03'" in d.message.text()
    assert window.current_profile().presets["BSE on novas03"] == \
        {"partition": "novas", "memory": "32G", "nodelist": ["novas03"]}
    d.accept()
    run(loop, pv.set_resources(d))
    for i, tasks in zip(study.steps, (1, 4)):
        job = pv.project.step(i).job
        assert (job.partition, job.memory, job.nodelist, job.tasks_per_node) == ("novas", "32G", ["novas03"], tasks)
    assert "Set on " in pv.status.text() and "novas, 32G, on novas03" in pv.status.text()
    # the preset in another step's editor: its fields filled, the rest kept
    gw = pv.project.step("k6-04-gw")
    e = StepEditor(pv, pv.project, pv._profile(), gw)
    assert [e.preset.box.itemText(i) for i in range(e.preset.box.count())] == [NO_PRESET, "BSE on novas03"]
    e.preset.box.setCurrentIndex(1)
    e.preset.box.activated.emit(1)
    spec = e.spec()
    assert (spec.partition, spec.memory, spec.nodelist) == ("novas", "32G", ["novas03"])
    assert spec.tasks_per_node == gw.job.tasks_per_node
    # a preset applied in Resources…, then removed
    d2 = ResourcesDialog(pv._profile(), [gw], pv)
    d2.preset.box.setCurrentIndex(1)
    d2.preset.box.activated.emit(1)
    assert d2.ticks["memory"].isChecked() and not d2.ticks["cpus_per_task"].isChecked()
    assert d2.remove_preset() and pv._profile().presets == {}
    d2.fields["memory"].setText("lots")
    d2._accept()
    assert "size Slurm reads" in d2.message.text() and d2.result() != QDialog.Accepted


def test_when_jobs_end(window, loop, tmp_path, monkeypatch, no_desktop_notifications):
    """A refresh that sees jobs end: a notification, and the completed ones'
    results got without asking, as chosen; Submit starts the 60 s refresh."""
    from datetime import datetime, timedelta, timezone

    from test_results import chain
    from visual_workflows.core.project import JobRecord
    from visual_workflows.core.scheduler import JobState
    pv = window.project
    p = chain(tmp_path, gw=True, bse="gw")
    start = datetime(2026, 12, 4, 10, tzinfo=timezone.utc)
    for sid, job in (("k6-04-gw", "74"), ("k6-05-bse", "75")):
        s = p.step(sid)
        s.jobs.append(JobRecord(job, start, JobState.RUNNING, started=start))
        s.save()
    pv.open_project(p.path)
    got = []

    class Runner:
        async def refresh(self):
            for sid, state in (("k6-04-gw", JobState.COMPLETED), ("k6-05-bse", JobState.FAILED)):
                j = pv.project.step(sid).latest
                j.state, j.final, j.ended = state, True, start + timedelta(minutes=4, seconds=11)
            return [pv.project.step("k6-04-gw"), pv.project.step("k6-05-bse")]

    async def runner():
        return Runner()

    async def get_results(ask_first=True, everything=False, steps=None, mode=None):
        got.append(([s.id for s in steps], ask_first))
    monkeypatch.setattr(pv, "runner", runner)
    monkeypatch.setattr(pv, "get_results", get_results)
    pv.notify_action.setChecked(True)
    pv.auto_get_action.setChecked(True)
    run(loop, pv.refresh())
    [(title, text)] = no_desktop_notifications
    assert title == "2 jobs ended"
    assert "k6-04-gw: completed (job 74), ran 4 min 11 s" in text and "k6-05-bse: failed" in text
    assert got == [(["k6-04-gw"], False)]                       # the completed one, without asking
    run(loop, pv.refresh())                                     # already seen: nothing again
    assert len(no_desktop_notifications) == 1 and len(got) == 1
    # the choices kept for the next time
    pv.auto_get_action.setChecked(False)
    from visual_workflows.gui.asyncqt import settings
    assert settings().value("jobs/get_results", type=bool) is False


def test_structure_from_a_database(window, loop, tmp_path, qtbot):
    """From a database…: the databases searched at once (answers recorded),
    the one chosen saved in the step's folder and imported, its source named."""
    from test_databases import recorded
    from visual_workflows.gui.database_view import DatabaseDialog
    from visual_workflows.gui.pw_editor import PwEditor
    step = tmp_path / "proj" / "01-scf"
    d = DatabaseDialog(None, step, "BN", fetch=recorded)
    qtbot.addWidget(d)
    for i in range(d.databases.count()):                       # MC2D and an address that does not answer
        item = d.databases.item(i)
        item.setCheckState(Qt.Checked if item.data(Qt.UserRole) == "mc2d" else Qt.Unchecked)
    d.other.setText("https://nowhere.example.org/optimade")
    run(loop, d.search())
    assert d.table.rowCount() == 1
    assert "Materials Cloud MC2D: 1" in d.status.text() and "no answer in 30 s" in d.status.text()
    assert not d.import_button.isEnabled()
    d.table.selectRow(0)
    assert d.import_button.isEnabled() and "cite: Mounet et al." in d.details.text()
    path = d.import_chosen()
    assert path.parent == step and path.name == "BN-mc2d-04b28fdc-d42b-4904-95b1-efb3627236f7.cif"
    assert d.result() == QDialog.Accepted
    d.query.setText("hBN")
    run(loop, d.search())
    assert "not a formula" in d.status.text()
    e = PwEditor(None, None, step)
    qtbot.addWidget(e)
    e.import_structure(path)
    e.refresh()
    notes = e.structure_notes.text()
    assert notes.startswith("BN from Materials Cloud MC2D") and "Cite Mounet et al., Nat. Nanotechnol." in notes
    assert "P-6m2 (187)" in e.structure_info.text()
