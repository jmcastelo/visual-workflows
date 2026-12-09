# Command line

[← Documentation](../README.md#documentation)

`vwf` does what the program does, from a terminal: for scripts, for a quick
look, or over a slow connection. It uses the same profiles and projects.
`vwf <command> --help` lists each command's options.

Passwords, passphrases, one-time codes and unknown host keys are asked in the
terminal (see [Logging in](clusters.md#logging-in)). Errors are printed as
`error: …`, with exit code 1.

## Clusters

| Command | Does |
|---|---|
| `vwf clusters list` | Lists the profiles. |
| `vwf clusters add NAME --host HOST [--port N] [--user USER] [--auth key\|agent\|password\|interactive] [--key FILE]` | Adds a profile. `--host` may be a `~/.ssh/config` alias. |
| `vwf clusters show NAME` | Prints the profile file. |
| `vwf clusters record NAME DIR [--as-user NAME]` | For the tests: asks the cluster what the program asks and writes every command's answer, with a `cluster.toml` manifest, into `DIR`, your username and home folder replaced (see [Development](development.md#recording-a-cluster)). Read-only on the cluster. |
| `vwf clusters discover NAME` | Fills in the partitions you may use, with their limits (time from your QOS, cores, threads per core, node memory, the job memory limit, the nodes' names), and, on clusters with accounting, the account and QOS if the profile has none: as **Discover** in the cluster editor. |
| `vwf clusters program NAME PROGRAM [--modules M…] [--launcher L] [--launcher-options O] [--exe KEY=FILE…] [--preamble LINE…]` | Sets a program's modules (in load order), MPI launcher (`srun`, `mpirun`, `mpiexec`) and its options (e.g. `--mpi=pmi2`), executables (`pw=pw.x`) and lines after the modules. A new `qe` or `yambo` starts with the usual executables. Then check that the modules load with `vwf modules NAME --check`. |
| `vwf clusters remove NAME` | Removes the profile (the cluster's files are not touched). |
| `vwf clusters presets NAME [--remove PRESET]` | The cluster's resource presets, each in a line (`BSE on novas03: novas, 4 tasks × 6 threads, 32G, on novas03`); `--remove` drops one. |
| `vwf clusters export NAME FILE` | Writes a copy to share, without your username and key file. |
| `vwf clusters import FILE` | Adds a shared profile (never overwrites one you have). |

Cluster names are not case-sensitive.

## A cluster

| Command | Does |
|---|---|
| `vwf test CLUSTER` | Logs in; reports home, Slurm version, accounting, your groups, Python, module system. |
| `vwf partitions CLUSTER [--all]` | Partitions you may use: nodes, free/total CPUs, cores per node (`48x2`: 48 cores of 2 hardware threads), memory per node, the most memory a job may ask per node, default memory, time limit, state; on clusters with accounting, also the QOS that let you use each (`*`: default) and your accounts. `--all` adds those you may not use. |
| `vwf jobs CLUSTER` | Your jobs: queued, running, and ended in the last minutes, with reason and result. |
| `vwf nodes CLUSTER [--partition P]` | The nodes now (sinfo): a line per partition (free and partly used nodes, free CPUs, nodes out of service), then each node's state in words, free CPUs, load, memory, and your running jobs on it. |
| `vwf run CLUSTER [--timeout S] -- COMMAND…` | Runs a command in a login shell (in your home folder) and passes on its output and exit code; when the command says nothing, or fails, a line on stderr says how it ended (`rm`, `cp`, `mv`… list what they did with `-v`). One argument is a shell line (`'module avail 2>&1 \| grep qe'`); several are quoted word by word. `--timeout` in seconds (default 300), before or after the cluster's name. |
| `vwf submit CLUSTER SCRIPT [--to DIR] [--after JOB…]` | Submits a job script that is on the cluster, or with `--to`, a local one uploaded to `DIR` first. `--after`: start once these jobs succeed. The profile's account and QOS are added if the script has none. |
| `vwf cancel CLUSTER JOB…` | Cancels jobs. |
| `vwf modules CLUSTER [FILTER] [--describe]` | Lists modules: all, a program's (`qe`, `yambo`: newest first), or those whose name contains `FILTER`. `--describe` adds each module's description. |
| `vwf modules CLUSTER --check MODULE… --exe EXE…` | Loads the modules from a clean slate and checks each executable and its libraries. Exit code 1 if something is wrong. |

## Projects

Project commands work on the project in the current folder, or the one given
with `-C FOLDER`.

| Command | Does |
|---|---|
| `vwf project new FOLDER --cluster CLUSTER [--name NAME] [--remote-dir DIR]` | Creates a project. `--remote-dir`: its folder on the cluster (default: the folder's name, under the profile's projects folder). |
| `vwf project add-step NAME --script FILE [--input FILE…] [--after STEP…]` | Adds a step with a job script of your own, copying it and the inputs (files or folders). |
| `vwf project add-step NAME --run RUN… [resources] [--input FILE…] [--after STEP…]` | Adds a step with a job description: its job script is written from it. Each `--run` is `"[PROGRAM:]EXECUTABLE [INPUT] [ARGS]"`, in order: `"pw pw.scf.in -nk 4"`, `"p2y -I ../01-scf/out/si.save -O . --serial"`, `"yambo bse.in -J diago,../04-gw/gw"` (`-J` gives Yambo's job names, `--serial` runs without MPI, an input given as a path is copied; the other arguments stay as written, quotes included, so `$SLURM_JOB_ID` or `$USER` expand in the job script). Resources: `--partition`, `--nodes`, `--tasks-per-node` (MPI tasks), `--cpus-per-task` (threads), `--mem` (per node), `--time` (or `UNLIMITED`), `--qos` and `--account` (for this step, instead of the profile's), `--nodelist NODE…` (the nodes the job must get, by name or as Slurm's ranges, `compute[01-02]`; Slurm chooses the rest up to `--nodes`). Also `--link NAME=TARGET` (made before the runs, e.g. `SAVE=../03-p2y/SAVE`), `--line-before LINE`, `--line-after LINE`. The step is checked as it is added. |
| `vwf project add-qe-chain SCF_INPUT [--nscf-grid N N N] [--nscf-nbnd N] [--no-nscf] [--no-p2y] [--no-bands] [--bands-path PATH] [--bands-nbnd N] [--density D] [--gw] [--bse gw\|scissor] [--scissor EV \| --scissor-from PATH] [--yambo-bands FIRST LAST] [--gw-terminator] [--no-bse-rim-w] [--bse-all-q] [resources] [--after STEP…] [--tag TAG] [--name NAME]` | Adds the QE steps for Yambo from an scf input, as a chain: its steps' folders are `TAG-NN-kind`, numbered within it (`--tag`: by default from the nscf's grid, `k6`, `k8x8x1`, a letter added if taken; `--name`: by default what it computes, `6×6×6 · GW + BSE`): scf, an nscf (the scf's grid unshifted, or `--nscf-grid`; `nbnd` 4 × the occupied bands, at least 20 more, when the project's pseudopotentials tell them, else give `--nscf-nbnd`; `force_symmorphic` where the crystal needs it), p2y, and a band structure (the lattice's path, or `--bands-path`; `--density` k-points per Å⁻¹), all with the scf's `prefix` and `outdir`; bands runs after p2y. Resources (`--partition`, `--nodes`, `--tasks-per-node`, `--mem`, `--time`, `--qos`, `--account`, `--nodelist`) for the pw.x steps; p2y runs on one task, on the node list's first node; the GW and BSE steps take the same, with `--yambo-tasks-per-node` and `--yambo-cpus-per-task` (OpenMP threads) of their own if given (on Lynx, 1 and 16: [Troubleshooting](troubleshooting.md#yambo-on-several-mpi-tasks-is-slow-on-lynx)). Inputs without `max_seconds` get one from `--time`. With `--gw` and `--bse gw` (or `--bse scissor --scissor EV`, or `--scissor-from PATH`: the scissor fitted to a GW's `ndb.QP` on this disk, shift and stretches, on the BSE's bands), after p2y (whose step then also runs yambo's setup): a GW step (plasmon pole) and a BSE on its QP energies (or on DFT energies shifted by the scissor), both linking p2y's SAVE, for the bands around the gap (`--yambo-bands FIRST LAST`; by default 2 below and 2 above it, 4 with spin–orbit), with the Coulomb cutoff of a layer when the structure is one (`CUTGeo = "slab z"`, RIM), RIM-W in its GW and BSE (yambo 5.2 and later; `--no-bse-rim-w` leaves it out of the BSE), and the field along its plane. `--gw-rim`: a bulk crystal's GW with RIM, the Coulomb divergence near q = 0 averaged (`RandQpts = 1000000`, `RandGvec = 100 RL`; a layer has it with its cutoff). `--gw-terminator`: the GW with the Bruneval–Gonze terminator (`GTermKind = "BG"`). `--bse-solver fast`: the BSE's spectrum by Haydock and its lowest 50 excitons by SLEPc (`--bse-excitons N` for another number) (`BSSmod = "hs"`, no wave functions), far faster than the full diagonalisation on dense grids, for k-grid checks. `--bse-all-q`: the BSE at every irreducible Q-point (`BSEQptR`), the excitons' dispersion. The steps are checked as they are added. |
| `vwf project bands [STEP] [--window EV…] [--around N] [--fit] [--dos FILE] [--broadening EV]` | A downloaded SAVE's bands (the step's own or linked one; default the first): each band's energy range (zero at the valence top, `N` bands each side of the gap), the gaps, the bands of the direct transitions up to each `--window` energy with the BSE's size (valence × conduction × k-points of the zone), the project's `QPkrange` and `BSEBands` checked for split degeneracies; `--fit` grows the windows of steps not run yet to whole degenerate sets at the gap's edges; `--dos` writes the density of states. |
| `vwf project excitons [STEP] [--dry-run]` | Starts Visual Excitons on the project's downloaded results: for `STEP`, with the SAVE, BSE and QP database that step used (`--save`, `--bse`, `--qp`; for a BSE step also `--compute`: its dispersion and absorption at Q = 0 computed as it opens); without, on the project (Visual Excitons asks which when several steps have some). Notes what it will lack; `--dry-run` prints the command only. |
| `vwf project add-study STEP VARIABLE VALUE… [--name NAME] [--unit UNIT]` | A convergence study: a step per value, copied from a GW or BSE step with one yambo variable changed (a cutoff: a number in the input's unit, else `--unit`; a band range: its last band, or `FIRST:LAST`). `--name`: the study's name, the chain's tag put in front (`bse-layout` → `k12b-bse-layout`); default: the step's name and the variable. The study is kept in project.toml; its steps are submitted as any other. `threads`, `tasks` or `layout` (values TASKSxTHREADS, `4x4`: the same cores shared out) as the variable makes a resources study, of any step with a job description: copies that differ only in their job's OpenMP threads per task or MPI tasks per node. A study of the same step and variable takes the new values instead; if the step was edited since its copies were made, they make a new study, `-2` added to its name (with `--name`, they are refused). It says which variable comes next in the recommended order for the step. |
| `vwf project studies [NAME] [--quantity Q] [--tolerance EV] [--csv FILE]` | The project's studies; with `NAME`, its results against its values: `gw-gap`, `gw-direct`, `bse-lowest`, `bse-bright`, `bse-peak` or `bse-first-peak` (the lowest peak at least half the highest), or `time` (each copy's run time, from its job's record; the default for a resources study, with the speed-ups) read from each step's downloaded databases, the changes between values, and from which value they stay within the tolerance of the last result (0.05 eV for gaps and excitons, 0.1 eV for `bse-peak`). Without `NAME`, the studies, the quantities with their tolerances, and the recommended order for GW and BSE. |
| `vwf project scissor STEP FROM` | A BSE step's scissor (`KfnQP_E`: shift and stretches) fitted to a GW's `ndb.QP` (`FROM`: a step whose `ndb.QP` was downloaded, or a path), on the step's `BSEBands`; it replaces the step's `KfnQPdb`. Prints the fit: its typical and worst errors, and the gaps it gives against the GW's. |
| `vwf project change-study NAME VALUE…` | A study's values changed, while none of its copies has run: its copies are made again from its step as it is now, under the same name. |
| `vwf project remove-study NAME` | A study and its copies out of the project, their folders here deleted (not while a copy is queued or running; the folders of copies that ran stay on the cluster). |
| `vwf project chains` | The project's chains (steps made together): each with its tag, its name, its steps and their latest known states; then the steps in no chain. Read locally: `status` refreshes the states. |
| `vwf project rename-chain TAG NAME` | A chain's name: its label only, the folders keep their tag. |
| `vwf project spectra [STEP…] [--broadening EV] [--csv FILE]` | The BSE steps' absorption side by side (default: every downloaded one): each named with its nscf's grid and its energies (GW, scissor, DFT); its lowest bright exciton, how far below the lowest direct transition, its two strongest peaks. `--csv` writes the spectra on one energy grid, in yambo's Im ε where the step's ε₂ file was downloaded (the excitons' spectrum fitted to it), else relative to its highest point. |
| `vwf project results [STEP…] [--broadening EV] [--degenerate MEV]` | What the downloaded results hold, read locally: the SAVE's electrons, bands and DFT gaps; the GW corrections per band, the QP gaps and Z factors; the BSE's excitons (lowest, lowest bright, how many weak or dark; excitons within `--degenerate`, 0.2 meV by default, of a set's lowest counted as one set), how far below the lowest direct transition, and the absorption peaks rebuilt from them. Warnings where something looks inconsistent (never on convergence). Exit code 1 when a database cannot be read. |
| `vwf project refresh-input STEP [--run N] [--complete]` | Asks the cluster's yambo (the profile's modules) for its own input for the same runs as the step's yambo run (the first, or run `N`), against the SAVE the step uses, and compares: names that yambo does not read (it ignores them without a word), and what it writes that the input lacks, with the values it computes from the SAVE. `--complete` adds those to the input, keeping the input's own values. Runs on the login node, or as a short job, as the profile says (`refresh`); a SAVE not indexed yet gets yambo's setup first. |
| `vwf project set-resources [STEP…] [--preset NAME] [--save-preset NAME] [--partition P] [--nodes N] [--tasks-per-node N] [--cpus-per-task N] [--memory M] [--time T] [--nodelist NODES] [--qos Q] [--account A]` | Sets job resources on several steps at once: only those given (a preset's, the options overriding it), the rest as each step has them. Refused, before any change, for a step queued or running, or with a hand-edited script. `--save-preset` keeps them as a preset of the project's cluster (no steps needed). |
| `vwf project script STEP` | Shows a step's job script: for a step with a job description, as Submit will write it. |
| `vwf project check [STEP…] [--on-cluster]` | Checks steps (default: all) without submitting: the job against the partition, the inputs, the parallelisation, the pseudopotentials in the project and the chain of steps. `--on-cluster` also tests the modules and reads the pseudopotentials kept on the cluster. Exit code 1 if there are errors. |
| `vwf project submit [STEP…] [--fresh]` | Uploads and submits the steps (default: all not completed and not running), each after the steps it needs. Steps with a job description are checked first (resources against the partition, programs, and a test that their modules load): problems stop the submission, `--no-check` submits anyway; warnings are printed. A script written from a job description and edited by hand stops it too: `--keep-edits` keeps the edits (the step then has a script of its own), `--rewrite` writes the script again. A yambo step whose input changed since its last job, or whose earlier step has run again, starts afresh: its own databases folders on the cluster (`gw/`, `bse/`) are deleted first, as printed; `--fresh` does it for the steps named whatever changed. Without it, a completed yambo step submitted again with the same input keeps its databases, and yambo reads its results from them instead of computing them again (a warning says so): use `--fresh` to time a rerun. |
| `vwf project status` | Updates and shows each step's latest job. |
| `vwf project watch [--interval S]` | Updates every `S` seconds (default 60, at least 30) until every step has ended, showing what changes. |
| `vwf project diagnose [STEP…]` | Why the steps' latest jobs ended badly (default: every step whose latest job did not complete): how the job ended, the programs' own stops (pw.x's `Error in routine`, yambo's `[ERROR]`) and known Slurm, MPI, shell and module messages, read from the end of the job's log and of each run's output, each with what to do. |
| `vwf project log STEP [--run N] [-f] [--bytes N] [--interval S]` | Shows the end of the step's output (`N` bytes, default 4096): the job's log, or with `--run N` that run's own output (a QE run's output file, such as `scf.out`; the log p2y, yambo or ypp writes, such as `l_p2y`); `-f` follows it, reading every `S` seconds (default 10), until the job ends. |
| `vwf project get [STEP…] [--all \| --for-excitons] [--include PATTERN…] [--exclude PATTERN…] [--max-size SIZE] [--dry-run]` | Downloads results into each step's `outputs/` (see [Getting results](projects.md#getting-results)). `SIZE` like `500M`, `2G`. |
| `vwf project cancel [STEP…]` | Cancels the steps' jobs (default: all running). |

Steps can be named by folder (`k6-01-scf`), or by name (`scf`) when only one step has it.

## Structures and pseudopotentials

| Command | Does |
|---|---|
| `vwf find-structure TEXT [--database DB…]` | Online structure databases searched by formula (`MoS2`: that compound) or elements apart (`'Mo S'`: every compound of those only), through OPTIMADE: `mc2d` and `mc3d` (Materials Cloud), `twodmatpedia`, `jarvis`, `mp` (Materials Project), `alexandria`, or an OPTIMADE URL; all six by default, at once. Each match: its ID, formula, atoms, space group (found here), whether a layer, the database's band gap (its functional's) and energy above the hull. Only the search is sent; no account needed. |
| `vwf get-structure DB ID [-o FILE]` | One of them saved as a CIF (default `FORMULA-DB-ID.cif`), its first lines saying where it came from: the database, the entry's address, the date, the paper to cite. The pw.x editor shows them when the file is imported. |
| `vwf structure FILE [--spacing S] [--shift] [--ibrav auto\|0\|N] [--primitive] [--turn] [--a Å] [--b Å] [--c Å] [-o FILE] [--path [PATH]] [--density D] [--input [--prefix NAME] [--pseudos DIR] [--ecutwfc RY] [--ecutrho RY] [--level low\|normal\|high]]]` | A structure file (CIF, POSCAR, a pw.x input with any `ibrav` or output, …): its space group, lattice and symmetry operations, how many pw.x finds in this cell and how many need fractional translations (then an nscf for Yambo needs `force_symmorphic`), vacuum (one k-point across it), its `ibrav` and `celldm` (`auto`, the default) or `--ibrav 0`, the grid for a k-point spacing (Å⁻¹ with 2π, default 0.2) with the k-points pw.x will compute, and with `--path` a band path (the lattice's, or e.g. `GMKG`). `--primitive`: spglib's primitive cell first; `--turn`: the cell turned to QE's axes, when its orientation hides symmetry from pw.x. `--a`, `--b`, `--c`: a cell vector's length in Å, as the pw.x editor's **Lengths**: vectors as long as it change with it, the atoms keeping their crystal coordinates (the lattice constant); for a layer, the vector along the vacuum is its height, changed with the layer kept as it is and at least 7 Å of vacuum left. `-o FILE`: the structure, changed, written to FILE (`.vasp`, `.cif`, `.xyz`…). `--input`: also the structure and k-points as the start of a pw.x input (on stdout, the rest on stderr), with its `prefix` (the file's name, `hBN.vasp` → `hbn`, or `--prefix`) and, when `pseudos/` here (or `--pseudos DIR`) holds files from `vwf pseudos get`, their names in `ATOMIC_SPECIES` and the cutoffs PseudoDojo's hints suggest (`--level`, normal by default: the highest hint among the species, `ecutrho` 4 ×); `--ecutwfc` and `--ecutrho` set them instead. No cluster needed. |
| `vwf pseudos get ELEMENT… [--from FILE] [--xc PBE\|PBEsol] [--fr] [--stringent]` | PseudoDojo's norm-conserving pseudopotentials for the elements (or those of a structure or pw.x input, `--from`), downloaded once into the library on this PC and copied into the project's `pseudos/`, with their cutoff hints and the cutoffs they suggest. `--fr`: fully relativistic (spin–orbit); `--stringent`: the stringent table. |
| `vwf yambo-input gw\|bse [NSCF_INPUT] [--pseudos DIR] [--nbnd N] [--occupied N] [--nk N] [--bands FIRST LAST] [--qp-db PATH \| --scissor EV \| --scissor-from PATH] [--tasks N] [--all-q] [--terminator] [--rim-w \| --no-rim-w] [--yambo-version V]` | A GW (plasmon pole) or BSE input (for Visual Excitons: diagonalisation, `WRbsWF`; QP energies from a GW's `ndb.QP`, or a scissor, given or fitted to a GW's `ndb.QP` with `--scissor-from`) for a SAVE, printed (the notes on each value on stderr: `> gw.in` keeps the input alone): from the nscf's input (its bands and k-points; the occupied bands from the pseudopotentials in `--pseudos` or `pseudos/` beside it), or from the SAVE's numbers. `--tasks`: the parallel roles for that many MPI tasks; `--yambo-version`: that version's names (and whether it has RIM-W); a layer's input gets the Coulomb cutoff, and RIM-W (`--no-rim-w` leaves it out). No cluster needed. |
| `vwf pseudos list` | The project's pseudopotentials, with the PseudoDojo table each came from and its low cutoff hint (a file changed since has none). |

## Examples

```bash
# What QE builds are there, and does Yambo load with its libraries?
vwf modules Lynx qe
vwf modules Lynx --check yambo/intel-libs yambo/gpl/5.1.1-intelmpi --exe yambo p2y

# A one-off job
vwf submit Lynx relax.sh --to calcs/WSe2
vwf jobs Lynx

# A structure, its pseudopotentials, and the chain to a BSE for Visual Excitons
vwf structure WSe2.cif --path
vwf pseudos get --from WSe2.cif -C WSe2
vwf structure WSe2.cif --input --pseudos WSe2/pseudos > scf.in   # prefix, files, cutoffs
vwf structure WSe2.cif --c 25 -o WSe2-25.vasp      # the same layer with more vacuum
vwf project add-qe-chain scf.in --partition cpu --tasks-per-node 48 --mem 100G \
    --time 12:00:00 --gw --bse gw -C WSe2

# A project, followed until it ends, then what Visual Excitons needs
vwf project submit -C WSe2
vwf project watch -C WSe2
vwf project get --for-excitons --exclude 'ns.wf*' -C WSe2
```
