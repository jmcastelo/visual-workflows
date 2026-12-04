# Troubleshooting

[← Documentation](../README.md#documentation)

## Connecting

### Cannot connect

`Cannot connect to <host>: …` comes before any login: the name does not
resolve, the network blocks it (VPN needed?), or the port is wrong. Try
`ssh <host>` in a terminal. If it works there through an alias or a jump host,
put that alias in the profile's Host: the program reads `~/.ssh/config`.

### Login refused

- **key:** is the key file right, and is its public key in the cluster's
  `~/.ssh/authorized_keys`? Does `ssh -i <key> <user>@<host>` work?
- **password:** a remembered password that the server refuses is forgotten
  and you are asked again. If the cluster asks for more than a password
  (a one-time code), use the `interactive` login.
- **username:** empty means the one in `~/.ssh/config`, else your local name,
  which may not be your name on the cluster.

### The host key has changed

The program refuses to connect when a cluster's host key differs from the one
in `~/.ssh/known_hosts`. This happens when the cluster is reinstalled, but it
is also what an attack looks like: **ask the cluster's administrators** before
going on. Once confirmed, remove the old key with
`ssh-keygen -R <host>` (or `ssh-keygen -R '[<host>]:<port>'` for a port other
than 22) and connect again to accept the new one.

### Passwords are asked every time

Either you did not tick **Remember**, or there is no usable system keyring
(see [Installation](installation.md#the-system-keyring)): on Linux, a running
GNOME Keyring or KWallet is needed. An SSH key with the ssh-agent avoids
passwords altogether.

### The program does not end when its window closes

Closing the window never touches your jobs on the cluster. Of the
program's own work still running: jobs being submitted or cancelled are
waited for (cut short, a job could run unrecorded), the status bar saying
the program closes when done; a download asks, **Wait, then close** or
**Close now** (it resumes the next time you get the results); a refresh or
a log followed is cancelled. Then the connections close, each given 5 s to
be confirmed by the cluster, then dropped. If anything still holds the program 20 s after
the window closed, it ends anyway, and writes where it was stuck (every
thread's stack, the tasks pending) to `shutdown.txt` in its cache folder
(`~/.cache/visual-suite/visual-workflows/` on Linux). Send that file with
a report.

### The program closes by itself (segmentation fault)

A crash in Qt or PySide ends the program at once, with "Segmentation
fault" in the terminal it was started from. The program writes Python's
traceback at that moment (every thread's) to `crashes.txt` in its cache
folder (`~/.cache/visual-suite/visual-workflows/` on Linux): send its last
block with a report. Your jobs on the cluster are not touched; the project
on disk is as it was at the last change.

One such crash is fixed (2026-12-04): with PySide 6.12, the project's tree
rebuilt by the 60 s refresh could crash while deleting a study's rows (a
row's Python object freed before Qt deleted the row). The tree is now
updated in place when its rows stay the same, and built anew only when
steps, chains or studies change.

### The window freezes

Start the program with a file to record freezes in:

```bash
VWF_FREEZES=~/freezes.txt visual-workflows
```

Whenever the window stops answering for more than half a second, the file
gets where the program was (its stack) and, when it answers again, how
long it lasted. Send the file with a report. Known and fixed (2026-12-01):
YamboPy's first import (2 s, now done in the background at start), and a
status line that did not move during a big download.

## Clusters

### A partition is missing

Partitions are shown only if you may use them: your Unix groups (Slurm's
`AllowGroups`) and, on clusters with accounting, your accounts and QOS
(`AllowAccounts`, `AllowQos`). `vwf partitions CLUSTER --all` shows them all,
with a YOU column. Ask the administrators for the group, account or QOS.

### Jobs are refused for their account or QOS

`Invalid account or account/partition combination`, `Invalid qos
specification`: set the profile's **Account** and **QOS** (Discover fills
them in), or put `#SBATCH --account`/`--qos` in the script. The QOS must be
one the partition accepts (`vwf partitions` shows yours per partition).

### "Accounting: no"

The cluster keeps no job accounting (`sacct`), as Lynx. Nothing to do: jobs
are followed through their own status files instead. Run time and peak memory
are then not known.

### A module does not show up

- Spack modules: is the Spack module folder in the profile's **Module
  folders**, at the architecture level (`…/modules/linux-…`)? **Discover**
  corrects it.
- Check by hand: `vwf run CLUSTER -- 'module -t avail 2>&1 | grep NAME'`.

### Check modules is not OK

- **not found after loading the modules:** the executable's name is wrong, or
  it is in another module.
- **missing libraries:** a library module is missing. On Lynx, Yambo needs
  `yambo/intel-libs` (or `yambo/gnu-libs`) besides its own module.
- **wrong library versions:** usually the same cause; otherwise modules
  built with different compilers or MPI libraries that do not go together.

## Jobs

### A step is refused at Submit

- **"needs X, which has not run":** submit X too (or all, with no selection).
- **"needs X, whose last job ended failed":** fix and run X again first.
- **"already queued or running":** wait, or cancel it first.
- **"Not submitted", with errors:** the checks of steps with a job
  description found something that would make the job be refused, fail, or
  silently compute something else. Each message names the step, the run and
  the input; fix it and Submit again (**Check** or `vwf project check` shows
  them without submitting). If a check is wrong, **Submit anyway**
  (`--no-check`) and report it (see below), with the input.
- **"edited by hand":** a script written from a job description was
  changed: keep the edits (the step then has a script of its own) or write
  it again from the description.
- **"the qe modules (…) do not work":** the module test failed on the
  cluster; see [Check modules is not OK](#check-modules-is-not-ok).

### A job stays pending

The **Reason** column says why. Common ones:

| Reason | Meaning |
|---|---|
| `Priority`, `Resources` | waiting for its turn, or for free nodes |
| `Dependency` | waiting for the steps it runs after |
| `DependencyNeverSatisfied` | a step it needed failed or was cancelled: it will never start; cancel it |
| `JobHeldUser`, `JobHeldAdmin` | held (`scontrol release <id>` for your own holds) |
| `ReqNodeNotAvail`, `PartitionDown` | nodes or partition unavailable |
| `QOSMaxJobsPerUserLimit`, `AssocGrpCpuLimit`… | a limit of your account or QOS |

### A job failed at once

Start with **Diagnose** (`vwf project diagnose`): it reads the job's log and
its runs' outputs and says what it recognises, with what to change (see
[Projects](projects.md#why-a-job-ended-badly)). Otherwise, look at its output
(select the step, or `vwf project log STEP`). Usual causes:
a module that does not load (run **Check modules**), an input file not found
(paths are relative to the step's folder on the cluster), or a request the
partition cannot satisfy (Slurm then refuses it at submission, with its
reason in the error).

### Out of memory

Ask for more with `--mem` in the job script. On clusters with a small default
(5000 MB per node on Lynx), a job script without `--mem` gets only that.

### The state is "cancelled: no record of the job running"

Slurm had forgotten the job and it left no status file: it was cancelled
before it started (or its step folder on the cluster was deleted).

### The state is "failed: killed"

The job started but could not record its end: killed without warning (memory,
node failure). Look at its output for Slurm's message.

### Yambo stops at once, writing nothing

A yambo step run again after its job was stopped (the time limit, a cancel,
memory) may stop every task within seconds: `MPI_Abort` in the job's log,
and no new log or report. The stopped job was writing a database when it
was killed; yambo reads the databases in its `-J` folder at start-up and, on
a half-written one, stops without a message. `vwf project diagnose` names
the file (the last written in the `-J` folder, at the moment the earlier job
was stopped) and the command to delete it; the databases finished before it
are reused. On Lynx, a BSE at every Q stopped by its time limit left
`bse/ndb.BS_head_Q10` half-written.

### Yambo: "Trying to overwrite variable … with wrong dimensions"

A yambo step run again in a folder holding an earlier run's databases (its
`-J` folder) stops when one of them has other sizes than this run's: the
screening `ndb.pp` after `NGsBlkXp` was raised, a BSE kernel's header after
the GW under it ran again (`Writing File ./bse//ndb.BS_head_Q1 … NetCDF: HDF
error`). Since 2026-12-01 such a step starts afresh by itself: when its
input changed since its last job, or a step it runs after has run again,
**Submit** deletes its own databases folders on the cluster first (`gw/`,
`bse/`; never another step's) and says so. A step that failed with the
input it still has is asked about: **Start afresh**, or **Keep them** for a
restart; on the command line, `vwf project submit --fresh STEP`.
`vwf project diagnose` names the database. A run again in the same folder
writes its logs and report with `_01`, `_02` added; `diagnose` and `log
--run` read the newest.

yambo ends with exit code 0 even when it stops on an error: the job
scripts read each run's report and logs for `[ERROR]` and fail the job, so
it shows as failed, not completed (scripts written before 2026-12-01 do
not: such a job looked completed with nothing computed).

### Yambo on several MPI tasks is slow on Lynx

On Lynx, a yambo run on more than one MPI task can spend minutes writing
small databases: with several tasks yambo writes them through MPI-IO, which
locks each write on the NFS home, and Lynx's NFS client waits 30 s for each
lock another task held (the [design notes](design.md#phase-5-plan), Phase 5,
item 14).
A Si BSE's kernel took 4–9 minutes on 8 tasks against 1.4 s on 1 task with
16 OpenMP threads. **Hint, on Lynx only:** give yambo steps one MPI task and
OpenMP threads instead (`--tasks-per-node 1 --cpus-per-task 16`, the input's
`*_CPU` set to `"1.1.1"` or left out), as long as one process's memory is
enough. Other clusters, with parallel filesystems, need no such change.

**The node's own disk (tested 2026-12-03).** The locks are NFS's, so
databases written on the node's disk do not wait. Set the cluster's
**Node scratch** (a folder on the disk of the node the job runs on: on
Lynx `/scratch/magma/alice`, on novas03's own disk, so the job is given
novas03 in its node list, e.g. with a preset; [Clusters](clusters.md)):
a one-node yambo run then writes its `-J` folder there and copies it back at
the end. On novas03, silicon's GW on 24
MPI tasks took 3 min 47 s with node scratch and 4 min 10 s without (one
30 s lock wait, in `io_X`), against 7 min 21 s on 1 task × 24 threads
([the tutorials' advice](tutorials/README.md)). So for a GW, MPI tasks pay
even on the NFS home. A BSE is different: its kernel is written in about
1,700 pieces per task, and the tasks wait for each other. Silicon's fast
BSE on 12×12×12 took 2 min 45 s on 4 tasks × 6 threads with node scratch,
6 min 44 s without, and 21 min on 24 tasks without (1 min 30 s of kernel
with node scratch, 19 min without); 5 min 18 s on 1 task × 24 threads. So
a BSE on several tasks only with node scratch; else one task with threads.

## Downloads

### "Nothing new to get"

Every chosen file is already in `outputs/` with the same size and time. Delete
a file there to download it again. Files skipped by the choice are counted
separately: use **Everything**, or `--include PATTERN`.

### A download stopped half-way

Start it again: it resumes from the `.vwf-part` file. If the file changed on
the cluster meanwhile, the program says so; delete the `.vwf-part` file and
download again.

## Reporting a problem

Errors caused by a bug open a message with **Show Details**: copy the details
into the report, with what you were doing, and `vwf --version`.
