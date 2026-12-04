# Projects

[← Documentation](../README.md#documentation)

A **project** is a calculation you run on a cluster, made of **steps** that run
in order: for example scf, nscf, p2y, GW and BSE. Each step is a job script
with its input files. The project lives in a folder on your PC, mirrored on
the cluster.

## Folders

On your PC:

```
Si/                        the project
  project.toml             name, cluster, folder on the cluster, steps in order, chains, studies
  pseudos/                 pseudopotentials for every step (optional)
  k6-01-scf/               one folder per step: <chain's tag>-<number>-<name>
    step.toml              the step: job script, steps it runs after, its jobs
    job.sh                 the job script
    scf.in                 inputs: any files and folders
    outputs/               results downloaded from the cluster
  k6-02-nscf/
  ...
  k8-01-scf/               another chain: the 8×8×8 grid
  ...
  01-relax/                a step in no chain: <number>-<name>
```

On the cluster, under the profile's projects folder (`$HOME/visual-workflows`
by default):

```
~/visual-workflows/Si/
  k6-01-scf/               the inputs, the job script, and what the job writes
    .vwf/job-393491.status the job's own record of how it ran
    slurm-393491.out       Slurm's output file
  k6-02-nscf/
```

Because the step folders sit side by side, a step reaches an earlier one's
files with relative paths: `outdir = '../k6-01-scf/out'` in an nscf input,
for example.

### Chains

A **chain** is steps made together: **Add ▸ QE chain to excitons…**
(`vwf project add-qe-chain`) makes one, from the scf to the BSE. Its tag
starts its steps' folders, which are numbered within it: `k6-01-scf`,
`k6-02-nscf`… So a plain listing, here or on the cluster, keeps each chain's
folders together and in order, and a folder says which chain it belongs to.

- **The tag** comes from the nscf's grid: `k6` for 6 × 6 × 6, `k8x8x1` for a
  layer's grid, `dft` for a chain without an nscf. A tag taken already gets
  a letter (`k6b`): two chains on the same grid, a GW one and a scissor one.
  Choose another in the chain window (**tag**) or with `--tag`: a letter,
  then letters, digits, `.`, `+` or `_`.
- **The name** says what the chain computes (`6×6×6 · GW + BSE`, `8×8×8 ·
  BSE with a scissor`), or what you type (**name**, `--name`). It is a label:
  **Rename chain…** (right-click the chain) or `vwf project rename-chain
  TAG NAME` changes it, not the folders.
- **Steps added later join the chain of the steps they run after**: a
  study's copies (`k6-07-gw-NGsBlkXp-2`), a step you add after a chain's
  step. A step on its own, or after steps of several chains, is in no chain:
  `01-relax`, numbered among such steps.

In the Project tab each chain is a group, named, with its steps' states
summed up (`6 steps · all completed`); selecting it selects every step in
it, its studies' copies too, so **Submit**, **Get results** and **Diagnose**
act on the whole chain. `vwf project chains` lists the chains, their steps
and their latest known states.

A step can be named by its folder (`k6-04-gw`) or by its name (`gw`) when
only one step has that name; with two chains, the folder.

### Pseudopotentials

pw.x looks for the files named in `ATOMIC_SPECIES` in `pseudo_dir`, if the
input sets it; otherwise in `$ESPRESSO_PSEUDO`; otherwise in
`~/espresso/pseudo` on the cluster. Keep them in one of these places:

- **The project's `pseudos/` folder**, next to the steps: it is uploaded at
  Submit (only files that are new or changed), and job scripts written from
  a job description set `ESPRESSO_PSEUDO` to it, so inputs need no
  `pseudo_dir`. With your own job script, write `pseudo_dir = '../pseudos'`.
- **A library on the cluster**, such as a group's folder, named in the
  cluster profile (**Pseudopotentials**, `[paths] pseudos`): used, the same
  way, by projects without their own folder.
- **Anywhere**, with `pseudo_dir` in the input: inside the project (uploaded
  with it), or a path on the cluster.

**From PseudoDojo:** in the pw.x input editor (**Edit pw.x input…** in a
step), **PseudoDojo…** picks a table (PBE or PBEsol; scalar or fully
relativistic, for spin–orbit; standard or stringent) for the structure's
elements, downloads the files once into a library on this PC, and copies them
into the project's `pseudos/` as `Mo.nc-sr-04_pbe_standard.upf`. The
folder's `sources.toml` records where each came from, its checksum and
PseudoDojo's cutoff hints; the checks warn when `ecutwfc` is below a file's
low hint (as long as the file is unchanged). PseudoDojo's files are CC BY 4.0:
cite M. J. van Setten et al., Comput. Phys. Commun. 226, 39 (2018).

Before submitting, the files are found and their headers read: here for those
in the project, over the connection for those on the cluster (the first 64 KB
of each). A missing or unreadable file stops the submission (in nscf and
bands runs it is a warning: pw.x looks in the scf's `prefix.save` first), and
so do `nbnd` below the occupied bands (from the files' valence charges),
spin–orbit without a fully relativistic pseudopotential, and no `ecutwfc`
when no file suggests one. Files with different functionals, or for another
element than the species, are warnings.

## Creating a project

**In the program:** Project tab ▸ **New…** (or File ▸ New project, Ctrl+N):
give it a name, a location and a cluster; its folder takes the name (`WSe2
monolayer` → `WSe2-monolayer`), here and on the cluster, where you can choose
another folder or an absolute path (e.g. on scratch). **From the command
line:**

```bash
vwf project new WSe2 --cluster Lynx      # --remote-dir to choose the folder on the cluster
```

**Adding a step** (Project ▸ **Add step…**, or `vwf project add-step`): a name,
the job script, the inputs, and the steps it runs after.

```bash
cd WSe2
vwf project add-step scf  --script ../scf.sh  --input ../pw.scf.in ../pseudo
vwf project add-step nscf --script ../nscf.sh --input ../pw.nscf.in --after scf
```

The script and inputs are **copied** into the step's folder: later edits go
there (`01-scf/pw.scf.in`, the step in no chain), and are uploaded at the next submission.

## Job scripts

A step gets its job script in one of two ways.

**From a job description** (**Add ▸ Step…**, or `vwf project add-step` with
`--run`): its resources (partition, nodes, MPI tasks per node, threads per
task, memory, time, and, for this step only, a QOS or account other than
the profile's: a short interactive or debug QOS for a test, say, and the
nodes to use) and its runs (pw.x with its input and options such as
`-nk 4`, p2y, yambo with its `-J` jobs…), kept in `step.toml` as a `[job]`
table. The program writes `job.sh` from it for the cluster: the `#SBATCH`
lines (each task's CPUs counting both threads of its cores where cores have 2, the profile's
account and QOS), the program's modules from a clean slate, the threads'
settings, the links, and each run through its launcher (pw.x with `-inp`,
yambo with `-F`, `-J` and a `-walltime` that stops it before the job's end),
stopping at the first run that fails. It is written again at every Submit,
so a change of the profile (modules, account) reaches it. If you edit
`job.sh` by hand, Submit notices and asks: keep the edits (the step then has
a script of its own) or write it again (`--keep-edits`, `--rewrite`).
`vwf project script STEP` shows it.

**The nodes to use** (`--nodelist`, or **Choose…** in the step editor
among the partition's nodes, as Discover found them): the job is given
those nodes, and waits for them if they are busy. Names or Slurm's ranges
(`compute[01-02]`). With fewer than the step's nodes, Slurm chooses the
others; with more, it gives the job every node listed, so ask for as many
nodes as you list (the checks warn: the MPI tasks and yambo's parallel
settings follow the step's nodes). A node not in the partition, and Slurm
refuses the job (the checks say so first). For a node with a disk or
memory the job needs, say, or to keep off a node that misbehaves. Left
empty, Slurm chooses them all, usually the quickest start.

**Your own script** (**Add ▸ Step with your own script…**, or `--script`): any Slurm job
script, with its `#SBATCH` lines at the top, written as you would for
`sbatch` with the cluster's modules. Such steps are not checked. For
example, on Lynx:

```bash
#!/bin/bash -l
#SBATCH --job-name=scf
#SBATCH --partition=magma
#SBATCH --nodes=1
#SBATCH --ntasks=48
#SBATCH --cpus-per-task=2              # both threads of a core: one task per core
#SBATCH --mem=60G
#SBATCH --time=12:00:00

module purge
module load qe/7.3.1b-intelmpi-omp
export OMP_NUM_THREADS=1
export SRUN_CPUS_PER_TASK=$SLURM_CPUS_PER_TASK
srun --mpi=pmi2 pw.x -inp pw.scf.in > pw.scf.out
```

On Lynx, whose Slurm counts each hardware thread as a CPU, ask for whole
cores this way rather than with `--hint=nomultithread`: with the hint, the
job gets one CPU per task but `srun` then asks for one core per task and
stops ("More processors requested than permitted").

Always ask for memory (`--mem` or `--mem-per-cpu`): without it some clusters
give very little (5000 MB per node on Lynx, 1916 MB per CPU on Tirant).

On clusters that need an account or QOS (Tirant), set them in the profile
(Discover does): they are added to every job whose script has no
`#SBATCH --account` or `--qos` of its own. A script's own settings win. Check the modules first with
**Check modules** ([Clusters](clusters.md#programs-choosing-and-checking-modules)).

The job runs in its step's folder on the cluster. Its output file is Slurm's
default `slurm-<job id>.out`, or what `--output` says (`%j` and `%x` are
understood).

**What the program adds.** The copy uploaded to the cluster gets a few lines
right after the `#SBATCH` header, between two marker comments; your local
script is not changed. They append to `.vwf/job-<id>.status`: when the job
started and on which nodes, which modules were loaded, and how it ended (exit
code, or Slurm's stop signal). If Slurm stops the job (time limit, `scancel`),
they record it and end the script at once.

### Resources of several steps, and presets

**Resources…** (the step panel, the context menu) sets the job's resources
on every selected step at once: several steps, or a chain's or a study's
group, which stands for its steps. Each resource shows what the steps have
now (in bold when they differ: `now 1, 4, 24` for a layout study's tasks),
and only the ticked ones change; a resource is ticked by changing it. A
step queued or running, or with a job script edited by hand, is refused
before anything changes.

A **preset** is a named set of resources kept in the cluster's profile:
`BSE on novas03` for partition `novas`, 4 tasks × 6 threads, 32G and node
`novas03`, say. It holds only the resources it sets: applied, it ticks
those and leaves the others as each step has them. **Save as preset** in
Resources… keeps the ticked ones under a name, **Remove preset** drops the
one chosen; the step editor's **Preset** fills its form.

```bash
vwf project set-resources k12b-05-bse-layout-1x24 k12b-06-bse-layout-4x6 \
    --partition novas --nodelist novas03 --memory 32G --save-preset "BSE on novas03"
vwf project set-resources k6-04-gw k6-05-bse --preset "BSE on novas03" --memory 48G   # options win
vwf clusters presets Lynx                    # the cluster's presets; --remove NAME
```

## Submitting

**Submit** (`vwf project submit`) uploads each step (its inputs, and the job
script with the status lines) and submits it.

- With no steps chosen: every step that has not completed and is not queued
  or running, in project order.
- A step whose earlier steps are still queued or running waits for them
  (Slurm's `afterok`): it starts only if they complete successfully.
- A step whose earlier step **completed** starts straight away.
- A step whose earlier step **never ran** or **failed** is refused, with a
  message: run that step (again) first.
- A step already queued or running is refused.
- **A yambo step submitted again starts afresh when what it ran from has
  changed**: its input since its last job, or a step it runs after has run
  again (a GW under a BSE). Its own databases folders on the cluster
  (`gw/`, `bse/`) are deleted first, and the status line (or `submit`'s
  output) says which: yambo would stop rather than rewrite a database of
  other sizes. A step whose last job ended with the input it still has is
  asked about: **Start afresh**, or **Keep them**. After a job that ended
  badly, keeping them lets yambo continue where it stopped (after a time
  limit). After a completed one, yambo would read its results from them
  rather than compute them again: a rerun to time a step (on other
  resources, say) must start afresh, or it takes seconds. `vwf project
  submit --fresh STEP` starts afresh whatever changed; without it, a
  completed step submitted again gets a warning that its databases are
  kept.

**Checks before submitting.** Steps with a job description are checked
before anything is uploaded, and nothing is submitted if one has an error:

- the job against the partition and your limits (time, memory, cores);
- each program's modules, loaded on the cluster once per connection;
- the inputs of pw.x and yambo runs, as their versions read them: names,
  values, cards, units, runlevels, parallelisation, the pseudopotentials;
- the chain: an nscf against its scf, p2y against the nscf it reads, yambo
  runs against the SAVE, screening and QP database they use, and, for BSE
  runs, what Visual Excitons needs (a diagonalising solver, `WRbsWF`) and
  their size: above 20 000 transitions (valence × conduction bands ×
  k-points of the zone) a full diagonalisation is said to be heavy, with
  the memory its matrix takes, and SLEPc (`BSSmod "s"`) suggested; SLEPc
  without `BSSNEig` is said to compute only 1 % of the excitons. The yambo
  editor shows the same for a step's input.

Errors are what would make a program stop, or silently compute something
else than asked (an unquoted yambo string keeps the default, for example).
**Submit anyway** (`--no-check`) submits all the same; warnings are shown
after submitting.

**Running a step again** (after a failure, or with new inputs): select it and
Submit (`vwf project submit nscf`). Its inputs are uploaded again; files the
earlier run left on the cluster stay. Each run is kept in the step's history
(`step.toml`); the table shows the latest.

**Cancelling** (`vwf project cancel [STEP…]`): the selected steps' jobs, or all
running ones. Steps waiting for a cancelled one will never start: Slurm keeps
them pending with the reason `DependencyNeverSatisfied`; cancel them too.

## Following

**Refresh** (`vwf project status`) updates every step whose job has not ended;
**Every 60 s** (`vwf project watch`) repeats it until every step has ended;
in the window it starts by itself with **Submit**. The program never asks
Slurm more often than every 30 seconds: cluster administrators notice
programs that do.

**When jobs end** (its menu beside **every 60 s**; kept for the next time):
a refresh that sees jobs end shows a desktop notification (on by default),
the step, how it ended and how long it ran; on Linux through
`notify-send`, the desktop's own notifications, on macOS through
`osascript` (Qt's own route there needs an app bundle), on Windows as a
message from the tray icon; the taskbar's entry (the Dock's icon) asks for
attention too. **Get the
results of completed ones** (off by default) downloads them as **Get
results** would (what its arrow chose), without asking: the excitons of a
large BSE read in part, as in its default mode.

### States

| State | Meaning |
|---|---|
| pending | Waiting in the queue. The reason says why: `Priority`, `Resources`, `Dependency`, `JobHeldUser`… |
| running | Running (also while starting or finishing). |
| completed | Ended with exit code 0. |
| failed | Ended with another exit code (shown as `exit 3`), or killed (node failure). |
| cancelled | Cancelled, or stopped by a signal (shown as `signal 15`). |
| timeout | Stopped at its time limit. |
| out_of_memory | Killed for using more memory than it asked for. |
| unknown | The program could not tell (see below). |

The exit code is the job **script's**: the last command's, unless the script
says otherwise. A script ending in `srun pw.x … | tee log` returns `tee`'s.
Check the step's output to know if the calculation itself went well.

### Where a state comes from

Slurm forgets a job a few minutes after it ends (5 minutes on Lynx), and not
every cluster keeps job accounting. So a step's state comes from the best of:

1. **Slurm**, while it still knows the job;
2. **accounting** (`sacct`), on clusters that keep it: also the run time and
   the peak memory;
3. **the job's status file** with Slurm's messages in its output file
   (`… DUE TO TIME LIMIT`, `oom_kill`…).

This is how a job that ended while your PC was off, days ago, still gets its
right state. A job with no status file never started: it shows as cancelled
("no record of the job running").

## Logs

Select a step: the lower pane shows the end of its output file, and keeps
adding to it while the job runs. From the command line:

```bash
vwf project log scf          # the last 4 KB
vwf project log scf -f       # and follow it (Ctrl+C to stop)
```

To read other files (QE's or Yambo's own outputs), use the **Files** tab:
select the file, tick **Follow**.

### Why a job ended badly

**Diagnose** (`vwf project diagnose [STEP…]`) reads the end (64 KB) of the
job's log and of each run's own output (a pw.x run's output file, the log
yambo writes), for the selected steps or, by default, every step whose
latest job did not complete. `vwf project status` names those steps. It
reports:

- how the job ended, when that says enough: the time limit, out of memory,
  a node failure, a cancel;
- the programs' own stops, quoted: pw.x's `Error in routine <name> (<n>):`
  and its message, yambo's and p2y's `[ERROR] <message>` (with the section
  it was in), explained where the cause is known (too few bands, a
  pseudopotential not found, an nscf without the scf's data, the
  diagonalisation failing; yambo's parallel variables not fitting the tasks,
  too few bands in the SAVE, memory);
- known messages of Slurm, MPI, the shell and the modules: `srun` asking for
  more CPUs than the job has, MPI unable to reach Slurm's process manager
  (the launcher's `--mpi`), a missing library or command, a module that
  does not exist, memory killed, the disk full, a crash; and pw.x's scf not
  converging or stopping at `max_seconds`, yambo stopping at its own time
  limit.

Each with where it was read and what to do:

```
k6-01-scf: job 393617 failed, exit code 1
  srun asked for more CPUs than the job was given: ... [job log]
    read: srun: error: Unable to create step for job 393617: More processors requested than permitted
    what to do: Write the job script again ...
```

A consequence (an MPI abort) is shown only when nothing says more, with what
the exit code means (137: killed, 139: a crash). When nothing is recognised,
the job log's last lines are shown.

## Getting results

**Get results…** (`vwf project get`) downloads the files of the steps that
have run (or the selected ones) into each step's `outputs/` folder, keeping
the cluster's folder structure and file times.

| Choice | Command | What comes |
|---|---|---|
| Results | `vwf project get` | everything but wave functions (QE's `*.save/wfc*`, `*.wfc<n>`; Yambo's `SAVE/ns.wf*`) and files over 1 GB (`--max-size` to change); a BSE database over 16 MB read in part (below) |
| For Visual Excitons | `--for-excitons` | `SAVE/ns.db1`, `SAVE/ns.wf*` (for its real-space views), `ndb.BS_diago_Q*`, every `ndb.QP*` |
| Everything | `--all` | every file |

**A big BSE database is read in part.** A BSE's `ndb.BS_diago_Q*` holds
the excitons' energies and strengths, a few hundred kB, and their
eigenvectors, which Visual Excitons' real-space views need: hundreds of MB
on 10×10×10, GB beyond (silicon's 12×12×12: about 4 GB). Results, Studies
and Spectra read only the first. So **Results** reads those variables in
place on the cluster, by byte ranges (the file is HDF5, each variable in
one piece): half a MB of 650 for 10×10×10. They go into a small file
beside where the database would be, `excitons_Q1.vwf.nc`, which those
windows read when the database itself is not here; Visual Excitons is
never given it. **For Visual Excitons** (`--for-excitons`) brings the whole
database; `--include 'ndb.BS_diago_Q*'` too.

For Visual Excitons, a chosen step also brings what it reads from other
steps: a BSE step's SAVE (from the p2y step it links) and its QP database
(from the GW step), so `vwf project get k6-05-bse --for-excitons` is all
Visual Excitons needs for that step.

On top of any choice, `--include PATTERN` adds files (also bigger than the
limit) and `--exclude PATTERN` removes them. A pattern without `/` matches
file names (`'ndb.em1*'`); with `/`, paths inside the step folder
(`'gw/*.log'`). Quote patterns in the shell.

Before downloading, the program shows per step how many files are to get,
already here (same size and time: skipped) and skipped by the choice, with
sizes (`--dry-run` lists them all). An interrupted download resumes where it
stopped: files arrive as `<name>.vwf-part` and get their name only when
complete.

The `.vwf/` status files are never downloaded.

**Visual Excitons.** After `--for-excitons`, the steps' `outputs/` folders
have what Visual Excitons needs, in the same layout as on the cluster.
**Open in Visual Excitons** (`vwf project excitons [STEP]`) starts it: on
the selected step's results, with the SAVE, BSE and QP database that step
used (a BSE step's SAVE through its `SAVE` link, its QP energies through its
input's `KfnQPdb`), or on the whole project when no step is selected. It
says what Visual Excitons will lack (the QP database or the wave functions
not downloaded), and shows Visual Excitons' own message when it refuses a
path. `--dry-run` only prints the command. Visual Excitons is found as the
`visual-excitons` command, or installed in the same Python environment.

Or open the project folder in Visual Excitons (`File › Open dataset…`, or
`visual-excitons WSe2` from a terminal): it reads the project's steps and
finds SAVE and the GW and BSE results in their `outputs/` folders. When
several steps have BSE results (or GW, or a SAVE), it asks which to open; or
give it, `visual-excitons WSe2 --bse WSe2/06-bse-dispersion/outputs/diago`. Leave out the wave functions
(`--exclude 'ns.wf*'`) if you only need spectra and dispersion: they are
large.

### Choosing bands

**Bands** (`vwf project bands [STEP]`) reads a downloaded SAVE (the selected
step's own, or the one it links; by default the first) and shows what GW and
BSE bands are chosen from:

- each band's lowest and highest energy (zero at the valence top), the gap
  and the lowest direct transition, with their k-points;
- for some energies (`--window EV …`; by default the lowest direct
  transition plus 1, 2 and 4 eV), the bands holding every direct transition
  up to it, and the BSE's size: valence × conduction bands × k-points of the
  whole zone, one row per transition (silicon, bands 3–6 on 6×6×6: 2 × 2 ×
  216 = 864, the excitons yambo wrote);
- the windows the project's yambo inputs use (`QPkrange`, `BSEBands`),
  checked for degenerate states they split: a band kept while its partner,
  at the same energy and k-point, is left out;
- `--dos FILE` writes the density of states (states/eV per cell, 0.1 eV
  Gaussians, `--broadening`), the k-points weighted by YamboPy from the
  SAVE's symmetries;
- `--fit` grows the windows of the steps that have not run to whole
  degenerate sets at the gap's edges: at the k-points of the valence top,
  the conduction bottom and the lowest direct transition, the top valence
  level and the bottom conduction level, each with every band at its energy
  (silicon: bands 2–4 at the valence top and 5–7 at 2.55 eV, both at Γ, so
  2–7). Only the band numbers change; a step that has run keeps its window
  (its results came from it), and so does a step whose window a study sets.

A window keeping part of a degenerate set breaks the crystal's symmetry in
the BSE: on silicon, bands 3–6 give a group of four excitons spread over
7 meV, which its symmetry does not allow, and 2–7 clean groups of three and
two, the spectrum hardly changing ([decision 2](expert-questions.md)). The
chain makes its windows before anything has run (2 bands each side of the
gap, 4 with spin–orbit, whose bands hold one electron each); once p2y has
run, download its SAVE and fit them, before submitting GW and BSE:

```bash
vwf project get k6-03-p2y       # the SAVE's ns.db1 (and the rest but wave functions)
vwf project bands --fit
```

`vwf project check` warns about a window that cuts the sets, once the SAVE is
here.

In the Project tab, **Bands** shows the same (with **Fit the project's
windows**), with the density of states
drawn and a box for the energy: the bands, the BSE's size and any split are
shown as it changes, and the energies of the states taking part are shaded.

### Convergence studies

A study scans one yambo variable: a step per value, each a copy of a GW or
BSE step with that one variable changed in its input (yambo's descriptions
kept), the same links, the same steps before it. Then a result is read back
from each and set against the values.

```bash
vwf project add-study k6-05-bse NGsBlkXs 2 3 4 5   # cutoffs: numbers, the input's unit
vwf project add-study k6-04-gw BndsRnXp 20 40 60 --name gw-bands   # band ranges: the last band, or 1:40
vwf project submit k6-06-bse-NGsBlkXs-2 …          # as printed
vwf project get --for-excitons
vwf project studies k6-bse-NGsBlkXs               # the results against the values (named with the chain's tag)
```

**Resources studies: how fast, not how converged.** The variable `threads`
(OpenMP threads per MPI task) or `tasks` (MPI tasks per node) makes copies
of any step with a job description that differ only in that: the same
inputs, the same everything else. What is read back is each copy's run
time, from its job's record (nothing to download), with each value's
speed-up over the first, its efficiency (the speed-up per core added) and
from which value the time is within 10 % of the fastest: more cores gain
little there, and are better left to other jobs. For run times the
tolerance is that share, in % in the window (`--tolerance 0.2` on the
command line: 20 %), and the plot shades the times within it of the
fastest.

```bash
vwf project add-study k6-04-gw threads 8 16 24 48
vwf project submit …                  # as printed
vwf project studies k6-gw-threads
  threads = 16: 1.82× as fast as 8, 91 % of what its cores would give
  …
  Fastest: threads = 48, 8 min 30 s; within 10 % of it from threads = 24 on: …
```

`layout` shares the same cores out differently: values TASKSxTHREADS
(`1x16 4x4 16x1`), the speed-up of each over the first; whether MPI tasks
or OpenMP threads use them better.

The quantity `time` (the run time) can also be read back from any study:
what a converged value costs.

**Changing or removing a study.** A study whose copies have not run can
take other values: **Change values…** in **Studies** (or right-click the
study's group in the steps; `vwf project change-study NAME VALUE…`) makes
its copies again, from its step as it is now, under the same name. Once a
copy has run, its results would be lost: add values instead (below), or
remove the study. **Remove study…** (`vwf project remove-study NAME`)
deletes the copies' folders here and takes them out of the project; not
while a copy is queued or running (cancel it first). The folders of copies
that ran stay on the cluster.

**More values.** When the results are still moving at the largest value,
the same command with larger values (`vwf project add-study k6-05-bse NGsBlkXs
6 8`; **New study…** with the same step and variable) adds them to the
study: one table and one plot, in the values' order. If the step has been
edited since the study's copies were made (a converged value set in it),
the new copies would differ in more than the variable: the values then make
a new study, named with `-2` (`-3`…), and **New study…** says so before
**OK**. A study named with `--name` is not renamed: the values are refused.

**A study's name.** By default the step's name and the variable, after the
chain's tag (`k6-bse-NGsBlkXs`). One of your own (**Name** in **New
study…**, `--name`; letters, digits and `. + _ -`) gets the chain's tag in
front too: `bse-layout` on `k12b-04-bse` makes `k12b-bse-layout`, its
copies `k12b-05-bse-layout-1x24`…; two studies of one step and variable
need it, one for each setting changed elsewhere (node scratch on and off).
The name of an existing study joins the new values to it. The commands
that take a study (`studies`, `change-study`, `remove-study`) take it
without the tag too, when only one study is so named.

What is read back (`--quantity`): `gw-gap` (the GW gap on the grid),
`gw-direct` (the lowest direct transition), `bse-lowest`, `bse-bright` (the
lowest exciton, the lowest bright one), `bse-peak` (the strongest absorption
peak), `bse-first-peak` (the lowest peak at least half as high as the
highest: where two peaks are about as high, silicon's E₁ and E₂, the
strongest swaps between them, a jump that is no change); by default
`bse-bright` for a study of a BSE step, `gw-gap` for a GW one. Each
value's change from the previous one is shown, and the first value from
which every result stays within the tolerance of the last one, the best
estimate: 0.05 eV for gaps and exciton energies, 0.1 eV for a peak's
position, which its broadening blurs (`--tolerance` sets another). Small
changes between neighbours are not enough: a sum creeping up by 0.02 eV a
step can end 0.05 eV from where it started. `--csv FILE` writes the table.

Converge the variables in this order, each study made with the variables
before it already converged (Yambo's tutorials' order; decision 7 in
[Decisions and questions for the experts](expert-questions.md)):

- **GW:** the exchange's G-vectors (`EXXRLvcs`, cheap); the screening's size
  (`NGsBlkXp`) and its bands (`BndsRnXp`) together: raise one, then check
  the other again; last the self-energy's bands (`GbndRnge`), the slowest.
- **BSE:** the k-grid first, the largest effect (the nscf's grid: a new
  chain per grid, not a study); the exchange's G-vectors (`BSENGexx`); the
  static screening's size (`NGsBlkXs`, with `BndsRnXs`); the bands
  (`BSEBands`), enough for the excitons you look at.

`vwf project studies` lists the order; `add-study` says which variable
comes next for the step.

The **Bruneval–Gonze terminator** (`GTermKind = "BG"`) lets a GW converge
with far fewer empty bands: it stands in for the bands above `GbndRnge`.
It is off by default; `--gw-terminator` on `add-qe-chain` (or the checkbox
in Add ▸ QE chain to excitons…) adds it. A `GbndRnge` study with and without it shows
what it saves.

In the Project tab, **Studies** shows the same: New study… (from the
selected step, its variables in the order above and the next one chosen),
the table, and a plot with the tolerance shaded around the last result; the
tolerance follows the quantity read back.

A study of a BSE's bands (`BSEBands`) beyond the bands its GW corrected
(the GW's `QPkrange`) mixes two things: yambo fits the missing corrections
with a straight line through those it has (`vwf project check` warns). Widen
the GW's `QPkrange` first and run it again: each state's correction is
computed on its own, so those of the bands already there do not change.
Submitted while the GW runs, the study's steps wait for it.

The copies share their SAVE and run at the same time: harmless, as the QE
chain's p2y step indexes the SAVE (yambo's setup) before any of them.

Studies are of yambo variables for now; the k-grid and the nscf's bands
change the SAVE, so a study of them would repeat the chain below each value.

### Bulk crystals: RIM, optional

The bare Coulomb interaction diverges at q = 0; without RIM, yambo takes
that term at a small fixed q (`q0_def_norm`), which converges slowly with
the k-grid, in the exchange most. **RIM** (`rim_cut`, `RandQpts = 1000000`,
`RandGvec = 100 RL`, Yambo's bulk tutorials) averages it over random points
around each q-point. A bulk crystal's GW gets it with **RIM** in the chain
window (`--gw-rim`; `yambo-input --rim`); off by default. On silicon
(2026-12-03, 6×6×6 and 8×8×8, the converged GW) it moved the gaps by
0.01–0.03 eV and each band's correction by about −0.15 eV, all alike: not
needed there; a material converging more slowly with the k-grid may. A layer has it with its
Coulomb cutoff, below. RIM-W, which averages the screened interaction too,
exists for layers only (yambo refuses it without a slab cutoff).

### Layers: the Coulomb cutoff

A 2D material is computed as a stack of layers far apart, the cell periodic
across the vacuum too. Its electrons and holes then feel the copies across
the vacuum, which weakens the screening and misplaces the excitons. Yambo's
cutoff removes that: the chain's GW and BSE inputs get it when the nscf's
structure is a layer (vacuum along one cell vector, `vwf structure` says
so): `rim_cut`, `CUTGeo = "slab z"` (the vacuum's cartesian direction),
`RandQpts = 1000000`, `RandGvec = 100 RL`, the values of Yambo's 2D
tutorials, with a note: they and the vacuum's size are still to converge.

Yambo's slab cutoff needs the vacuum along a cartesian axis and the layer
in the plane across it. A layer tilted in its cell gets no cutoff and a
note: `vwf structure --turn` turns it to QE's standard orientation, its c
along z. A wire or a molecule (vacuum along two or three vectors) gets a
note only: its cutoff (a cylinder or a box) has a size to choose.

The cutoff alone is not enough for a layer's GW on a coarse k-grid. In a
layer the screening fades as the electron and the hole get far apart (small
q), and the few k-points near q = 0 miss it: on Yambo's monolayer MoS₂
tutorial the gap is 4.12 eV with the cutoff alone, 2.81 eV with RIM-W
(converged values are about 2.5–2.8 eV). RIM-W averages the screened
interaction around each q-point, as RIM does the bare one. The chain's GW
for a layer gets it (`rim_w`, `RandGvecW = 15 RL`, `rimw_type =
"semiconductor"`) when the cluster's yambo has it (5.2 and later; with 5.1,
a note instead). Its BSE gets it too, as the same screened interaction
should be treated alike in both: on an hBN layer (15×15 grid) RIM-W raised
the first exciton from 5.25 to 5.55 eV, its binding from 2.21 to 1.91 eV,
while the BSE's screening (3.8 or 5 Ry) moved it by 2 meV.
`--no-bse-rim-w` (or the checkbox in Add ▸ QE chain to excitons…) leaves it out of the
BSE. Yambo's tutorials' BSEs do without it; a k-grid study with and
without it would show which converges faster. RIM-W is for semiconductors
and insulators.

RIM-W reaches further G-vectors than its own 15 (it borrows the screening
of neighbouring q-points, shifted by a reciprocal vector), and the screening
must hold them or yambo stops. The chain raises the screening's cutoff
(`NGsBlkXp`, and `NGsBlkXs` for a BSE with RIM-W) to what the layer needs,
computed from its cell (on an hBN layer with 20 Å of cell: 3.8 Ry instead of
3), and `vwf project check` stops a step whose screening is too small.

The light's direction (`LongDrXp`, `LongDrXs`, `BLongDir`) is set along the
layer's plane: yambo's default, cartesian x, would lie across a layer whose
vacuum is along x, and light across a layer barely excites it.

`vwf project check` warns about a layer's GW or BSE without a cutoff, or
with one along another direction than its vacuum, and about a layer's GW
or BSE without RIM-W; a screening too small for RIM-W is an error.

### The excitons' dispersion

A BSE computes, by default, the excitons at zero total momentum (Q = 0),
the only ones light makes by itself. Excitons also move through the
crystal with a momentum Q, and their energy against Q is their dispersion,
which Visual Excitons shows. Where the band edges lie at different
k-points (silicon, hBN), the lowest exciton has a Q other than 0: an
indirect exciton, which light makes only with a phonon's help.

`--bse-all-q` on `add-qe-chain` (or the checkbox in Add ▸ QE chain to excitons…;
`yambo-input bse --all-q`) makes the BSE at every irreducible Q-point
(`BSEQptR = 1 | nk`, the nscf's irreducible k-points): one BSE per
Q-point, each as costly as the one at Q = 0, so the note says how many,
and `vwf project check` warns when they add up to a large BSE's time. Off
by default (decision 11). `vwf project results` shows Q = 0 in full, then
the lowest exciton at each Q-point and the lowest of all.

Each Q builds its own kernel, so the step takes about nk times as long as a
BSE at Q = 0: give it time. On Lynx, Si's 16 Q-points (bands 2–7) took
about 6½ minutes each on 8 MPI tasks and the first job stopped at its hour
after nine. Nearly all of that was waiting on NFS locks, not computing: on
one task with 16 threads a Q's kernel takes seconds (see
[Troubleshooting](troubleshooting.md#yambo-on-several-mpi-tasks-is-slow-on-lynx)).
The Q-points finished are kept in the step's `-J` folder: set `BSEQptR` to
the rest (`10 | 16`) and submit again; first delete the database the
stopped job left half-written, which `vwf project diagnose` names (yambo
stops at once on it, without a message: see
[Troubleshooting](troubleshooting.md#yambo-stops-at-once-writing-nothing)).

### Spectra side by side

To see how the absorption changes with the k-grid (a chain per grid), the
scissor or a cutoff, **Spectra** in the Project tab draws the BSE steps'
spectra on one plot (`vwf project spectra [STEP…] [--broadening EV]
[--csv FILE]` prints the table below and writes the curves).

```text
spectrum                                     excitons lowest bright below direct  strongest peaks
k6-05-bse · 6×6×6 · GW                           1944       2.95 eV      0.11 eV  3.15 eV, 3.93 eV
k8-04-bse · 8×8×8 · scissor +0.53 eV             4608       3.01 eV      0.07 eV  3.15 eV, 3.90 eV
```

Each step is named with its nscf's grid (through its SAVE) and where its
energies came from (the GW, a scissor, DFT). The spectrum is rebuilt from
its excitons (`ndb.BS_diago_Q1`): a Lorentzian of half-width η per exciton,
weighted by its strength, as yambo builds Im ε, so it can be drawn finely
(yambo's own `o-…eps…` file has a point every 0.1 eV by default) and with
another broadening. Rebuilt, it lacks yambo's prefactor (the cell's volume,
the number of k-points): one number per step, fitted to the step's
`o-…eps_q1_…` when it was downloaded. Then the curve is yambo's Im ε at
every point (to 0.1 % on silicon), and grids compare on one scale: heights
too, not only positions. Without that file, or when the fit is poor (a
damping that varies with energy), a spectrum is relative to its highest
point; the plot then draws all relative, one axis for all.

The window ticks the BSE steps that are not study copies (a study has its
own window), or the selected ones; up to 8 at once, each keeping its colour
while ticked. **Scale** chooses yambo's Im ε or each relative to its
highest point (shapes); **Broadening** the half-width; hovering reads every
curve at an energy. The table gives each one's lowest bright exciton, how
far below the lowest direct transition it lies, and its two strongest
peaks. **Save image…** (PNG, SVG) and **Save data…** (CSV).

### The BSE's solver: full or fast

A BSE can be solved two ways (**BSE solver** in the chain window,
`--bse-solver` on `add-qe-chain` and `yambo-input`):

- **Full** (`BSSmod = "d"`, `WRbsWF`, the default): every exciton by
  diagonalising the BSE matrix, with their wave functions: what Visual
  Excitons reads. It costs the cube of the transitions: silicon's
  12×12×12 (15552 transitions) took 27 minutes on 16 threads, 96 % of it
  diagonalising.
- **Fast** (`BSSmod = "hs"`, `BSSNEig = 50`, `BEnSteps = 1001`): the
  spectrum by Haydock's recursion (a point every 0.01 eV), and the lowest
  50 excitons by SLEPc, without wave functions: a fraction of the time,
  for k-grid checks, where the spectrum and the binding are what is
  compared. How many excitons (**lowest excitons** beside the solver,
  `--bse-excitons N`, or `BSSNEig` in the input): enough to reach the
  first bright one. In silicon it is among the lowest few; materials with
  many dark excitons below it (spin-forbidden ones in some layers) need
  more. Each one more costs SLEPc time: 50 took 3 of the 4 minutes on
  silicon's 12×12×12.

A fast BSE's Results take the lowest excitons (and the binding) from
SLEPc's and the peaks from Haydock's spectrum; Spectra draws Haydock's
spectrum as yambo computed it (in Im ε, with yambo's broadening, `BDmRange`:
the window's broadening does not change it), labelled "Haydock". On
silicon's 12×12×12 (Lynx, 2026-12-01): 4 min 11 s on 24 threads against
28 min 18 s for the full one on 16, the same lowest exciton and binding
(3.14 and 0.06 eV) and peaks within 0.02 eV. Of the 4 minutes, 3 went to
SLEPc's 50 excitons; Haydock's spectrum takes seconds.

### A scissor from a GW

A BSE can take its quasiparticle energies from a GW (`KfnQPdb`), or shift
the DFT energies by a scissor (`KfnQP_E`): the empty bands raised by a
shift, and both sides stretched. The scissor is cheaper (no GW for each
calculation) but an average. Fitted to a GW, it is the closest average:

```bash
vwf project scissor k8-04-bse k6-04-gw       # a BSE step's scissor, from a GW step's ndb.QP
vwf project add-qe-chain scf.in --bse scissor --scissor-from k6-04-gw/outputs/gw/ndb.QP …
vwf yambo-input bse nscf.in --scissor-from ndb.QP
```

The GW's corrections are fitted with two straight lines, one for the
conduction states and one for the valence states, against their energy from
the band edge, on the BSE's bands (yambo fits a QP database the same way for
the bands it lacks). What is printed says how good the fit is: its typical
and worst errors, and the gaps it gives against the GW's. For bulk silicon
(6×6×6, bands 2–7), `KfnQP_E = 0.464 | 1.038 | 1.018`: errors of 0.06 eV
typical and 0.19 eV at worst, the lowest direct transition at 3.09 eV
against GW's 3.03, but the indirect gap at 1.17 eV against GW's 0.97: a
scissor opens the gaps on average, so it is closest where the BSE's
excitons are (here the direct transitions), not everywhere.

In the GUI: **Scissor from a GW…** in the yambo editor, and **From a GW…**
next to the scissor in Add ▸ QE chain to excitons….

### Reading results

**Results** (`vwf project results [STEP…]`) reads what was downloaded, with
nothing run on the cluster, and says what each step's databases hold:

- **SAVE** (`ns.db1`): electrons, bands, k-points, the occupied bands, and
  the DFT gaps on the grid (indirect, and the smallest direct one, with
  their k-points).
- **GW** (`ndb.QP`): the approximation and solver, each band's correction
  (mean, lowest and highest over the k-points), the gaps before and after,
  and the renormalisation factors Z.
- **BSE** (`ndb.BS_diago_Q*`): how many excitons, at how many energies (a
  degenerate set, within 0.2 meV of its lowest exciton, counted once: how
  its strength is shared among its excitons is arbitrary, and differs from
  run to run; `--degenerate MEV` or the window's **Degenerate excitons:
  within** changes it, remembered),
  and how many of those weak or dark (under 5% of the strongest), the lowest and lowest bright ones, how far
  the lowest lies below the lowest direct transition on the energies the
  BSE was given (QP, or DFT with a scissor, from its input), and the peaks
  of the absorption rebuilt from the excitons (`--broadening`, 0.1 eV by
  default; yambo's own spectrum is its `o-*` file).

Each step's report starts with where its time went, read from the
programs' own reports (yambo's "Timing Overview", pw.x's routines table):

```
k12-04-bse:
  Time: yambo ran 26 min 43 s: 96 % diagonalising the BSE matrix (25 min 32 s)
```

so what to speed up is plain: here the BSE's solver, or more threads for
it (a resources study, below).

Each number says what it is. For bulk silicon on a 6×6×6 grid (bands 2–7):

```
k6-03-p2y:
  SAVE: 8 electrons, 100 bands (4 occupied: 1–4 valence, 5 and up conduction), 16 irreducible k-points
    DFT gap 0.71 eV (Γ → X); lowest direct transition 2.56 eV (at Γ)
k6-04-gw:
  GW (plasmon pole, Newton solver): bands 2–7 at 16 k-points
    The correction E_QP − E_KS of each band: its mean over the k-points (from the lowest to the highest)
      band 2, valence:    -0.32 eV (-0.40 to -0.25)
      …
      band 7, conduction: +0.24 eV (+0.12 to +0.28)
    Quasiparticle weight Z: 0.70–0.79 (1: a particle that keeps its whole weight; 0.7–0.8 is usual)
    Gap on the grid: 0.71 eV (DFT) → 1.09 eV (GW), Γ → X
    Lowest direct transition: 2.56 → 3.06 eV, at Γ
k6-05-bse:
  BSE at Q = 0, bands 2–7, on the GW's energies
    1944 excitons (one per transition: 3 valence × 3 conduction bands × 216 k-points), at 777 energies (degenerate ones together, within 0.2 meV): 9 bright, 768 weak or dark (under 5% of the strongest)
    Lowest exciton: 2.95 eV, dark; the lowest bright one 2.95 eV, 2.1 meV above it
    Binding energy: 0.11 eV, the lowest exciton below the lowest direct transition (3.06 eV)
    Absorption peaks, with their heights relative to the highest (the spectrum rebuilt from the excitons, 0.1 eV broadening):
      3.15 eV (1.00), 3.54 eV (0.27), 3.93 eV (1.00), 4.98 eV (0.13), 6.54 eV (0.08), 6.84 eV (0.10)
```

The k-points are named (Γ, X, L) where they are the lattice's special
points, else numbered (`k7`). A lowest exciton within 5 meV of a bright one
counts as bright: the lowest excitons often come as a set of equal energy,
some bright and some dark.

Then warnings, where something looks inconsistent: no gap (a metal, or a
wrong occupation); Z outside 0.5–1 (a state near a pole of the self-energy);
a GW gap smaller than DFT's; excitons below zero, none bright, or the lowest
above the transitions it comes from; the lowest exciton below the lowest DFT
transition when the BSE was given QP energies (bound by more than GW opened
the gap, or the QP energies not applied). The warnings never judge
convergence: a converged result and an unconverged one look alike from the
databases. A database that cannot be read is named, and the command exits
with 1.

In the window, the same results are also tables, one tab each: **Summary**
(a row per step: its kind, the gaps on the grid, DFT and GW, indirect and
direct, the lowest and lowest bright excitons, the binding energy, the two
strongest absorption peaks, the run time), **GW energies** (each state the
GW corrected: step, k-point, band, DFT, GW and their difference) and
**Excitons** (by level, as the report counts them: energy, how many
excitons share it, their summed strength, bright or not; the lowest 1000
levels of each BSE and Q). **Report** is the text above.

The tolerance is a judgement, not a law: a set's excitons should be
equal by symmetry, but yambo writes them in single precision and the grid
breaks the symmetry slightly. For silicon on Lynx, a set's excitons lay
0.01–0.06 meV apart and distinct sets 0.32 meV and more apart on
12×12×12, hence 0.2 meV; on 6×6×6 a dark and a bright set were only
0.044 meV apart, closer than any tolerance tells apart. The Excitons table
shows the energies to 0.1 meV: changing the tolerance and watching the
counts there shows what it joins. A click on a
header sorts by that column (numbers as numbers); **Copy** or Ctrl+C copies
the selected cells, or the whole table, as tab-separated text with the
titles (a spreadsheet pastes it into cells); **Save CSV…** writes the whole
table, its numbers in full rather than to the decimals shown.

## The project files

`project.toml` and each `step.toml` are TOML: readable, and fine under git. The
step's jobs are recorded in its `step.toml`:

```toml
name = "scf"
script = "scf.sh"
after = []

[[jobs]]
id = "393505"
submitted = 2026-11-20 13:41:52+00:00
state = "completed"
exit_code = 0
started = 2026-11-20 13:41:52+00:00
ended = 2026-11-20 13:41:53+00:00
nodes = "compute01"
output = "slurm-393505.out"
final = true            # nothing more will change
source = "slurm"        # where the state came from: slurm, accounting, status file
```
