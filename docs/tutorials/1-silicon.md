# Tutorial 1: silicon

[← Tutorials](README.md)

<!-- DRAFT. The numbers come from the tutorial's own run; "TO FILL" marks
what is still running. -->

Silicon is the standard first test for GW and BSE: a simple crystal, well
measured, and cheap to compute. In this tutorial you take it from its
crystal structure to its excitons: a DFT calculation with Quantum ESPRESSO
(pw.x) gives the bands, a GW calculation with Yambo corrects their
energies, and a BSE calculation with Yambo gives the excitons and the
absorption spectrum. Along the way you learn to make a project, set up a
chain of steps, submit them and follow their jobs, download and read the
results, and run convergence studies.

The tutorial's parts:

| Part | What you do | Time |
|---|---|---|
| [1. The question](#1-the-question) | What experiment says about silicon, and what to compute | reading |
| [2. The project and the structure](#2-the-project-and-the-structure) | A project, the crystal, the scf input | minutes |
| [3. The chain](#3-the-chain) | The steps from the scf to the BSE, made in one go | minutes |
| [4. Submitting and following the jobs](#4-submitting-and-following-the-jobs) | The jobs on the cluster | about an hour, mostly in the queue |
| [5. The results](#5-the-results) | The DFT bands, the GW gap, the excitons and the spectrum | minutes |
| [6. Convergence](#6-convergence) | Which settings to raise, and how far the numbers can be trusted | a few hours |
| [7. The excitons' dispersion](#7-the-excitons-dispersion) | The excitons with momentum: the lowest of all | under an hour |
| [8. Against experiment](#8-against-experiment) | The converged numbers set against experiment's | reading |
| [9. All the commands](#9-all-the-commands) | Parts 2–5 on the command line, in one place | |

Parts 1–5 give a first, unconverged answer; parts 6 and 7 can be done in
any order after them.

## 1. The question

Silicon's electrons fill a set of bands (the valence bands) up to an energy
gap; above the gap lie the empty conduction bands. The gap decides how
silicon absorbs light. Experiment gives:

| | Experiment |
|---|---|
| Band gap (indirect: from Γ to near X) | 1.17 eV |
| Lowest direct gap (at Γ) | 3.4 eV |
| Absorption peaks E₁ and E₂ | 3.4 eV and 4.25 eV |

*(Gaps at low temperature; the peaks from ellipsometry, Lautenschlager et
al., Phys. Rev. B 36, 4821 (1987).)*

The gap is **indirect**: the top of the valence bands is at the centre of
the Brillouin zone (Γ), the bottom of the conduction bands is elsewhere
(85 % of the way to the point X). Light alone, which carries almost no
momentum, cannot make that jump; it needs a phonon's help. So silicon
absorbs weakly up to about 3.4 eV, where direct transitions start.

The aim is to compute these numbers from first principles, and see where
each method stands.

## 2. The project and the structure

### The structure file

Save this as `Si.vasp` (a POSCAR file: silicon's face-centred cubic cell,
a = 5.431 Å, with its two atoms):

```text
Si, diamond structure
5.431
0.0 0.5 0.5
0.5 0.0 0.5
0.5 0.5 0.0
Si
2
Direct
0.00 0.00 0.00
0.25 0.25 0.25
```

Any CIF from a database (the Materials Project, COD) does as well.

### A new project

**In the window.** Select your cluster in the toolbar. In the **Project**
tab, **New project…**: name it `Si-tutorial`, choose where its folder goes
on this computer, and **Create**. Its folder on the cluster is shown before
you create it.

**On the command line.**

```bash
vwf project new Si-tutorial --cluster Lynx
cd Si-tutorial
```

A project is a folder with one sub-folder per step, mirrored on the cluster
([Projects](../projects.md)).

### The scf input

**In the window.** **Add ▾ › QE chain to excitons…** opens a window with
five sections, listed on the left. In **1. scf: the structure**, press
**Make the scf input…**. In the pw.x editor:

1. **Structure › Import structure…**: choose `Si.vasp`. The editor shows
   space group Fd-3m (227), 48 symmetry operations, and writes the cell as
   `ibrav = 2` with `celldm(1) = 10.263`.
2. **Pseudopotentials › PseudoDojo…**: PBE, scalar relativistic, standard.
   This copies `Si.nc-sr-04_pbe_standard.upf` into the project's `pseudos/`.
   Then **Use suggested cutoffs**: `ecutwfc = 36`, `ecutrho = 144` Ry.
3. **k-points › Grid from spacing** with 0.2 Å⁻¹: an 11 × 11 × 11 grid
   (pw.x computes 56 k-points).
4. **Settings**: set `prefix` to `si`; leave the rest.

**OK** brings the input back to the chain's window.

**On the command line.**

```bash
vwf pseudos get --from ../Si.vasp
vwf structure ../Si.vasp --input --prefix si > scf.in
```

The first command fetches the pseudopotential; the second prints the
structure's symmetry and writes the start of an scf input, with the
pseudopotential and its suggested cutoffs.

> **The physics: DFT, plane waves, pseudopotentials, k-points.**
> Density functional theory (DFT) replaces the many interacting electrons by
> independent electrons moving in an average potential, the Kohn–Sham
> potential, chosen so that their density is the true one. Its orbitals and
> their energies give the bands. pw.x expands the orbitals in plane waves,
> up to a kinetic energy cutoff (`ecutwfc`; the density needs 4 × that,
> `ecutrho`). The tightly bound core electrons are replaced by a
> pseudopotential, which leaves only the 4 valence electrons of each
> silicon atom. In a crystal, each orbital has a wave vector **k** in the
> Brillouin zone; the scf ("self-consistent field") calculation finds the
> density by sampling the zone on a grid of k-points. The scf grid only
> needs to give a good density: 11 × 11 × 11 is generous for silicon.
>
> Read more: R. M. Martin, *Electronic Structure* (Cambridge, 2004),
> chapters 6–7 and 12; the
> [Quantum ESPRESSO tutorials](https://www.quantum-espresso.org/tutorials/).

## 3. The chain

The other sections of **QE chain to excitons** make the steps that follow
the scf. Each section is a page; **Next ›** goes through them, and the
summary of the steps to be made stays in view.

**2. nscf and p2y: Yambo's SAVE.** Tick **nscf**, with **Grid** 6 × 6 × 6
and **Bands (nbnd)** 100. Keep **Then p2y** ticked. The line below the
bands reads "4 occupied + 96 empty".

> **The physics: the nscf and Yambo's k-grid.** Yambo needs the bands on a
> grid of k-points, and many empty bands besides the occupied ones (the GW
> sums over them). The nscf ("non-self-consistent") calculation computes
> them in the scf's density, without changing it. Its grid is not shifted
> (it contains Γ), so that differences of k-points, the momenta q that
> Yambo uses, fall on the same grid. A 6 × 6 × 6 grid has 216 k-points, 16
> of them different by symmetry: coarse, but enough to learn with; part 6
> shows how much the results move with it. Silicon has 4 occupied bands;
> the program suggests 24 bands, enough for a first GW, but the GW's
> convergence study in part 6 needs more, hence 100.
>
> p2y converts QE's output into Yambo's database, the `SAVE` folder.
> Silicon's crystal has symmetries with fractional translations, which
> Yambo does not handle, so the nscf gets `force_symmorphic = .true.` (the
> program adds it): pw.x then uses only the other symmetries.

**3. Band structure.** Tick it and leave **Path** empty: the line below it
shows the lattice's standard path, `G X W K G L U W L K U X` for silicon's
fcc lattice (G stands for Γ), with 149 k-points at the default density.
Keep **Bands (nbnd)** at 12: "4 occupied + 8 empty".

This step computes the DFT bands along straight lines between the
Brillouin zone's special points, for a plot of the band structure; nothing
after it needs them. It runs after p2y, since it overwrites the nscf's
files.

> **The band structure's settings.** The **path** is a list of special
> points, the zone's corners and face centres, named by convention: Γ the
> centre, X the centre of a square face, L of a hexagonal face, and so on.
> Typing `GXL` gives a shorter path; a comma starts a new section. The
> **density** sets how many k-points go on each line. **nbnd** is how many
> bands pw.x computes at each k-point: the 4 occupied ones and some empty
> ones above them. pw.x's own default for an insulator is the occupied
> bands only, which would show no conduction bands at all; 12 shows the
> lowest 8 conduction bands, several eV above the gap, which is all this
> tutorial looks at. Raise it only to see higher bands; it costs little.

**4. GW and BSE.** Tick **Yambo, after p2y**, then **GW (plasmon pole): QP
energies**, and a **BSE** on the GW's energies. Set the bands to 2 to 7:
the three highest valence bands and the three lowest conduction bands.

> **Why 2 to 7, and not the default 3 to 6.** At Γ, silicon's three highest
> valence bands have the same energy (they are degenerate, by the
> crystal's symmetry), and so do its three lowest conduction bands. A
> window that takes only some states of a degenerate set breaks that
> symmetry, and the excitons built from it are wrong. The program cannot
> know the degeneracies before the nscf has run, so it suggests 2 below and
> 2 above the gap; once the SAVE is downloaded, **Bands** (`vwf project
> bands --fit`) names the windows that keep the sets whole, and warns
> about steps that split them.

> **The physics: GW.** DFT's band gaps are too small: for silicon about
> 0.6 eV instead of 1.17 eV. The Kohn–Sham energies are not meant to be the
> energies of adding or removing an electron, which is what a band gap
> measures. GW computes those: an added electron (or hole) repels the other
> electrons, which move away and **screen** it. The electron with its
> screening cloud is a **quasiparticle**, and its energy differs from the
> Kohn–Sham one by the self-energy Σ = iGW, the product of the electron's
> propagator G and the screened interaction W. In a one-shot G₀W₀
> calculation, the correction is computed once, from DFT's orbitals:
> E_QP = E_KS + Z ⟨Σ(E) − V_xc⟩. The **plasmon-pole** approximation models
> the screening's dependence on frequency with a single pole, which is
> cheap and good for sp semiconductors like silicon. Z, the
> quasiparticle's weight, is between 0 and 1 (0.7–0.8 for silicon).
>
> Read more: F. Aryasetiawan and O. Gunnarsson, Rep. Prog. Phys. 61, 237
> (1998); Yambo's [GW tutorials](https://wiki.yambo-code.eu/wiki/index.php?title=Tutorials).

> **The physics: the BSE and excitons.** When light lifts an electron
> into a conduction band, it leaves a hole behind in a valence band. The
> two attract each other, and can form a bound pair: an **exciton**, with an
> energy below the gap by its **binding energy**. Even unbound, their
> attraction mixes the transitions and moves the absorption's weight to
> lower energies. The Bethe–Salpeter equation (BSE) describes the pair: its
> kernel holds the screened attraction (W again, but static) and an
> exchange term. Its eigenvalues are the excitons' energies, and its
> eigenvectors tell which transitions each exciton is made of, and how
> strongly it absorbs light (**bright**) or not (**dark**). In silicon the
> binding is weak (tens of meV for the lowest excitons), but the effect on
> the spectrum is large: without it, the E₁ peak at 3.4 eV is much too
> weak.
>
> Read more: G. Onida, L. Reining and A. Rubio, Rev. Mod. Phys. 74, 601
> (2002); Yambo's [BSE tutorials](https://wiki.yambo-code.eu/wiki/index.php?title=Tutorials).

**5. Resources.** Partition `magma`, 1 node, 8 MPI tasks per node, memory
16G, time 1:00:00. For the GW and BSE steps: 1 MPI task per node, 16
threads per task (see [On Lynx](README.md#on-lynx-yambo-on-one-mpi-task)).

Below the sections, the chain's **tag** and **name**: leave them empty, and
the chain takes the tag `k6` (from its 6 × 6 × 6 grid) and the name `6×6×6
· GW + BSE + bands` (what it computes). The tag starts every step's folder,
here and on the cluster, and the steps are numbered within the chain; part
6 adds chains on other grids, each with its own tag.

**Add steps** makes six steps, in order, in a group named after the chain:

| Step | What it does |
|---|---|
| `k6-01-scf` | pw.x: the density |
| `k6-02-nscf` | pw.x: 100 bands on the 6 × 6 × 6 grid |
| `k6-03-p2y` | p2y: Yambo's SAVE; then yambo's setup |
| `k6-04-gw` | yambo: GW corrections for bands 2–7 |
| `k6-05-bse` | yambo: the BSE on the GW's energies |
| `k6-06-bands` | pw.x: bands along the path |

**On the command line**, the same in one command:

```bash
vwf project add-qe-chain scf.in --nscf-grid 6 6 6 --nscf-nbnd 100 \
    --gw --bse gw --yambo-bands 2 7 --partition magma --tasks-per-node 8 \
    --mem 16G --time 1:00:00 --yambo-tasks-per-node 1 --yambo-cpus-per-task 16
```

The steps are checked as they are made: no errors and no warnings expected.

**Look at what was made.** Select a step: the panel on the right shows its
inputs (**Input**) and its job script (**Script**). In `k6-04-gw`'s `gw.in`,
for example, `NGsBlkXp = 3 Ry` and `BndsRnXp` and `GbndRnge` are the
settings that part 6 converges. On the command line, `vwf project script
k6-04-gw` shows the script.

## 4. Submitting and following the jobs

**In the window.** **Check all** runs every check again, this time with the
cluster: the modules load, the pseudopotentials are there. Then **Submit
all**: each step is uploaded and submitted, each job waiting for the ones
before it (Slurm's dependencies). Tick **every 60 s** to follow them: the
**State** column turns from waiting to running and to completed. Select a
running step to follow its **Output** live. The **Jobs** tab shows the same
jobs as Slurm sees them.

**On the command line.**

```bash
vwf project check --on-cluster
vwf project submit
vwf project watch           # until all have ended; Ctrl+C stops watching, not the jobs
vwf project status
vwf project log k6-04-gw       # the end of a step's output
```

<!-- TO FILL: how long each step took on Lynx. -->

**If a step fails**, its job ends red. **Diagnose all**, which then appears in
the top bar (or **Diagnose** with the step selected; `vwf project diagnose`) reads its logs
and outputs and says what it recognises, with what to do. The
steps after it are not run: Slurm cancels them (`DependencyNeverSatisfied`).
Fix the cause, then **Submit all** again: the completed steps are not run
again. See [Troubleshooting](../troubleshooting.md).

## 5. The results

**In the window.** **Get results** downloads every step's results into its
`outputs/` folder, without the wave functions (which are large and not
needed here). Then **Results** shows what they hold.

**On the command line.**

```bash
vwf project get
vwf project results
```

### The DFT bands

Select `k6-03-p2y` and **Bands** (on the command line, `vwf project bands
k6-03-p2y` prints the same as text). The window draws the SAVE's bands: each
band's energy at each of the 16 k-points, occupied bands blue and empty
ones red, with the density of states beside them. The k-points that are
special points are named: k1 is Γ, k4 is L, k13 is X. The gap is shaded,
its two edges joined. Hover a level to read its band and energy.

Then select `k6-06-bands` and **Bands** again: the **Band structure** tab
shows the bands along the path Γ X W K Γ L U W L K|U X.

<!-- TO FILL: a plot of the band structure. -->

In our run, the DFT gap on the grid is **0.71 eV**, indirect, from Γ to X,
and the lowest direct gap 2.56 eV at Γ. Along the path the gap is lower,
**0.57 eV**: the conduction minimum lies 83 % of the way from Γ to X,
between the grid's points, as in the real crystal (85 %). PBE's gap is
about half of experiment's 1.17 eV: the known underestimate of DFT.

### GW

Select `k6-04-gw` and **Results** (on the command line, `vwf project results
k6-04-gw`):

```text
GW (PPA, Newton solver): bands 2–7 at 16 k-points; Z 0.70–0.79
  band 2: -0.32 eV (-0.40 to -0.25)
  band 3: -0.38 eV (-0.46 to -0.28)
  band 4: -0.36 eV (-0.45 to -0.28)
  band 5: +0.18 eV (+0.10 to +0.28)
  band 6: +0.21 eV (+0.10 to +0.26)
  band 7: +0.24 eV (+0.12 to +0.28)
  gap 0.71 → 1.09 eV; lowest direct transition 2.56 → 3.06 eV
```

**How to read it.** The first line says what was computed: the
plasmon-pole GW, for bands 2 to 7, at the 16 k-points of the grid, and the
range of the quasiparticle weights Z (0.70–0.79, as expected for silicon).
Each band's line is its GW correction, E_QP − E_KS: the average over the
k-points, then the smallest and the largest in brackets. The last line
compares DFT with GW: the gap on the grid (Γ to X) and the lowest direct
transition (at Γ).

The valence bands (2–4) go down by about 0.36 eV and the conduction bands
(5–7) go up by about 0.2 eV. Each shift alone means little (it depends on
where the energies' zero is); their difference is what opens the gap: from
0.71 to **1.09 eV**, close to experiment's 1.17 eV. The lowest direct
transition goes from 2.56 to **3.06 eV**, still below experiment's 3.4 eV.

Two cautions before comparing with experiment. This gap is on the grid,
from Γ to X; the true conduction minimum lies at 85 % of ΓX, where DFT puts
it 0.14 eV lower (0.57 eV on the path against 0.71 eV on the grid), so the
GW gap at the true minimum would be about 0.95 eV if its correction there
is close to X's. And these settings are not converged yet: part 6 tells
how far the numbers move.

### The excitons and the spectrum

For `k6-05-bse`:

```text
BSE (Q = 0, bands 2–7 on QP energies): 1944 excitons, 1924 weak or dark (under 5% of the strongest)
  lowest 2.95 eV, lowest bright 2.95 eV
  0.11 eV below the lowest direct transition (3.06 eV)
  absorption peaks: 3.15 eV (1.00), 3.54 eV (0.27), 3.93 eV (1.00), 4.98 eV (0.13), 6.54 eV (0.08), 6.84 eV (0.10) (rebuilt from the excitons, 0.1 eV broadening)
```

<!-- TO FILL: a plot of the absorption against experiment's. -->

**How to read it.**

- **1944 excitons**: one for each transition from the 3 valence to the 3
  conduction bands at each of the 216 k-points (3 × 3 × 216). Of these,
  1924 absorb less than 5 % of the strongest: light hardly makes them.
- **The lowest exciton**, at 2.95 eV, is also bright. It lies **0.11 eV
  below the lowest direct transition** (3.06 eV, the GW's): that is its
  binding energy, the electron–hole attraction.
- **The absorption peaks**, with their heights relative to the highest in
  brackets: the spectrum is rebuilt from the excitons, each broadened by
  0.1 eV. The two strong ones, at 3.15 and 3.93 eV, are silicon's E₁ and
  E₂ (3.4 and 4.25 eV in experiment).

Both peaks lie about 0.3 eV below experiment's, and the binding is too
large: silicon's excitons are bound by about 15 meV, not 110. Both are
mostly the coarse k-grid, as part 6 shows: 216 k-points are few to describe
an exciton, and few to make a smooth spectrum out of separate transitions.

### In Visual Excitons

**Visual Excitons** (with `k6-05-bse` selected) opens the step's SAVE, BSE and
GW databases in Visual Excitons, which draws the absorption spectrum and
shows each exciton: its energy and brightness, and the electron and hole it
is made of in the bands and the Brillouin zone. **Get results ▾ › For Visual
Excitons** first, which also downloads the files it reads. On the command
line: `vwf project excitons k6-05-bse`.

## 6. Convergence

Every number above depends on settings that a finite calculation must cut
off somewhere: how many k-points, how many bands, how many plane waves in
the screening. With each setting raised, a result moves less and less, and
settles on the value the method would give with no cut at all. A result is
**converged** when raising the settings no longer moves it by more than a
tolerance you choose. Here: 0.05 eV for gaps and exciton energies, 0.1 eV
for the position of an absorption peak, which the broadening blurs anyway.

Without this, a comparison with experiment says nothing: a gap 0.1 eV off
might be the method's error, or a setting cut too low.

### What a study is

A **study** varies one setting over a few values, everything else fixed:
it makes one copy of a step per value, with only that setting changed in
its input. When the copies have run, it reads the same result back from
each, and sets the results against the values.

Settings are studied one at a time, in an order where each depends only on
the ones before it: those are converged first, and set in the step before
the next study is made. **Studies** shows that order, with why for each;
**Study…** on a GW or BSE step proposes the next one.

### Reading a study

The first GW study of our run, `EXXRLvcs` (below), in the **Studies**
window (on the command line, `vwf project studies k6-gw-EXXRLvcs`):

```text
k6-gw-EXXRLvcs: EXXRLvcs (Ry) over 5, 10, 20, 40, 80, from k6-04-gw; the GW gap on the grid (eV)
     value  step                         state           result   change
         5  k6-07-gw-EXXRLvcs-5             completed        1.085
        10  k6-08-gw-EXXRLvcs-10            completed        1.091   +0.006
        20  k6-09-gw-EXXRLvcs-20            completed        1.092   +0.000
        40  k6-10-gw-EXXRLvcs-40            completed        1.092   -0.000
        80  k6-11-gw-EXXRLvcs-80            completed        1.092   +0.000
  Within 0.05 eV of the last result from EXXRLvcs = 5 on: converged there.
```

- **value**: the setting in that copy; **step**: the copy; **state**: its
  job's.
- **result**: what is read back, here the GW gap on the grid. **Read
  back** (`--quantity`) reads another: for a GW, the lowest direct
  transition (`gw-direct`); for a BSE, the lowest bright exciton
  (`bse-bright`, the default), the lowest exciton (`bse-lowest`) or the
  strongest absorption peak (`bse-peak`). **Tolerance** follows it.
- **change**: from the value before.
- The **plot** draws the results against the values, with the tolerance
  shaded around the last result, taken as the best one.
- The **verdict**: the first value from which every result stays within the
  tolerance of the last one. That value is the one to keep: larger values
  cost time and change nothing. Here the gap moves by 7 meV in all: the
  exchange is converged from the smallest value tried.

Three things to look for:

1. **Small steps are not enough.** A result creeping up by 0.02 eV at each
   value can end 0.05 eV from where it started: what counts is the
   distance to the last result, which is what the verdict measures.
2. **The last value must be settled.** The verdict trusts the last result.
   If the curve is still rising or falling steeply at the end, the study
   says "not converged over these values": add larger ones (below).
3. **Each setting is converged for the others' values.** A screening
   matrix converged with few bands may need more once the bands are raised,
   which is why the order matters.

**More values.** When a study is not converged, **New study…** on the same
step and variable with larger values (or `vwf project add-study` with
them) adds them to it: one table and one plot. If the step has been edited
since (a converged value set in it), the new copies would differ in more
than one setting, so they make a new study instead, `-2` added to its name;
**New study…** says which before **OK**.

### GW

> **The physics: what the GW sums over.** The GW self-energy has two parts,
> each a sum that a calculation must stop somewhere:
>
> - the **exchange** part Σx: the electron's exchange with the occupied
>   states through the bare Coulomb interaction (as in Hartree–Fock). It is
>   a sum over plane waves (G-vectors), stopped at **EXXRLvcs**. Cheap.
> - the **correlation** part Σc: the electron's interaction through the
>   *screened* Coulomb interaction W. W comes from the dielectric matrix
>   ε_GG′(q), the crystal's response to a potential, which needs:
>   - its size, **NGsBlkXp**: how many G-vectors the matrix has, given as
>     an energy in Ry. More G-vectors describe the screening's variations
>     on shorter lengths (its "local fields");
>   - its bands, **BndsRnXp**: the response sums over transitions from
>     occupied to empty bands; more empty bands, a more complete response.
>
>   These two go together: a larger matrix needs more bands to be filled
>   in, and the reverse. Then Σc itself sums over bands, **GbndRnge**,
>   occupied and empty: the slowest to converge, since the sum decays
>   slowly with the bands' energy.
>
> Read more: Yambo's [GW tutorials](https://wiki.yambo-code.eu/wiki/index.php?title=Tutorials),
> its convergence ones in particular.

**The starting point.** Every GW study copies `k6-04-gw`, whose settings are
generous where that is cheap: all the exchange's G-vectors (7823, yambo's
default, up to the density's 144 Ry), 100 bands for both sums (all the
nscf computed), and a 3 Ry screening. Each copy takes about a minute and a
half on 1 task × 16 threads.

**The order, one after another.** Make a study, run it, read it; set the
value it found in `k6-04-gw` (select it, **Edit…**, then **Edit input…** on
its run, change the value, **Save**); only then make the next study, which
copies `k6-04-gw` as it is now. Studies made all at once all start from the
first settings, and the later ones answer a question for settings you will
not keep.

| Order | Variable | Values to try | What it sets |
|---|---|---|---|
| 1 | `EXXRLvcs` | 5, 10, 20, 40, 80 Ry | the exchange's G-vectors |
| 2 | `NGsBlkXp` | 2, 4, 6, 8, 10, 12 Ry | the screening matrix's size |
| 3 | `BndsRnXp` | 20, 40, 60, 80, 100 | the screening's bands (the last band) |
| 4 | `GbndRnge` | 20, 40, 60, 80, 100 | the self-energy's bands (the last band) |

**In the window.** Select `k6-04-gw` and **Study…**, then **New study…**:
**Step copied** is `k6-04-gw`, and **Variable** proposes the next one in the
order. Type the **Values** (`5 10 20 40 80`; for bands, the last band: `20
40 60 80 100`; the unit, Ry, is taken for cutoffs) and **OK**: one copy of
`k6-04-gw` per value, grouped under it in the steps. **Submit all**; when they
have run, **Get results**, then **Studies**: the table and the plot.
Set **Read back** to the GW lowest direct transition to see it too.

**On the command line**, each study the same way:

```bash
vwf project add-study k6-04-gw EXXRLvcs 5 10 20 40 80
vwf project submit
vwf project watch
vwf project get
vwf project studies k6-gw-EXXRLvcs                       # the gap
vwf project studies k6-gw-EXXRLvcs --quantity gw-direct  # the direct transition
```

#### 1. The exchange: EXXRLvcs

Shown above: the gap moves by 7 meV from 5 to 80 Ry, the direct
transition by 10 meV. The exchange is a sum with the occupied states only,
which are smooth, so few G-vectors do. Leaving yambo's default in `k6-04-gw`
costs a few seconds; setting `EXXRLvcs = 10 Ry` is as good.

#### 2. The screening's size: NGsBlkXp

Our run, values 1 to 6 Ry:

```text
     value  step                         state           result   change
         1  k6-12-gw-NGsBlkXp-1             completed        1.016
         2  k6-13-gw-NGsBlkXp-2             completed        0.966   -0.050
         3  k6-14-gw-NGsBlkXp-3             completed        1.092   +0.126
         4  k6-15-gw-NGsBlkXp-4             completed        1.092   +0.000
         6  k6-16-gw-NGsBlkXp-6             completed        1.200   +0.108
  Only the last result is within 0.05 eV of itself: not converged over these values (try larger ones).
```

Not converged, and jumping up and down. Why: yambo takes the G-vectors
in whole **shells**, all those of the same length together, since the
crystal's symmetry mixes them. Its report (the step's `r-…` file in
`outputs/`) gives the matrix's size, `X matrix size`: 9, 27, 51, 51 and 89
G-vectors for 1, 2, 3, 4 and 6 Ry. 3 and 4 Ry fall in the same shell, hence
the same gap; each new shell adds a sizeable piece of the screening, and
with so few G-vectors the result swings before it settles. A screening
matrix of a hundred or two G-vectors is typical for silicon; hence the
values in the table above, up to 12 Ry.

**What to do:** add 8, 10 and 12 Ry to the study (**New study…**, `k6-04-gw`,
`NGsBlkXp`, values `8 10 12`; the window says they join `k6-gw-NGsBlkXp`).
The cost grows with the matrix's size squared, still a few minutes each.
Then set the converged value in `k6-04-gw`.

<!-- TO FILL: the study with 8, 10 and 12 Ry. -->

#### 3. The screening's bands: BndsRnXp

With the converged `NGsBlkXp` in `k6-04-gw`. In our run, made at 3 Ry before
the screening's size was converged (the mistake the order guards
against):

```text
     value  step                         state           result   change
        20  k6-17-gw-BndsRnXp-20            completed        1.109
        40  k6-18-gw-BndsRnXp-40            completed        1.097   -0.012
        60  k6-19-gw-BndsRnXp-60            completed        1.093   -0.005
        80  k6-20-gw-BndsRnXp-80            completed        1.092   -0.001
       100  k6-21-gw-BndsRnXp-100           completed        1.092   -0.000
  Within 0.05 eV of the last result from BndsRnXp = 20 on: converged there.
```

Converged from 20 bands, for a matrix of 51 G-vectors. A larger matrix
describes finer details of the screening, which need higher empty bands:
study it again once `NGsBlkXp` is set (the window names it
`k6-gw-BndsRnXp-2`).

<!-- TO FILL: the study at the converged NGsBlkXp. -->

#### 4. The self-energy's bands: GbndRnge

```text
     value  step                         state           result   change
        20  k6-22-gw-GbndRnge-20            completed        1.040
        40  k6-23-gw-GbndRnge-40            completed        1.068   +0.028
        60  k6-24-gw-GbndRnge-60            completed        1.083   +0.015
        80  k6-25-gw-GbndRnge-80            completed        1.089   +0.006
       100  k6-26-gw-GbndRnge-100           completed        1.092   +0.002
  Within 0.05 eV of the last result from GbndRnge = 40 on: converged there.
```

The typical shape of a band sum: the result climbs, by less at each step,
towards its limit. At 100 bands it still moves by 2 meV per 20 bands, so
the limit lies a little higher, perhaps 0.01 eV: within the tolerance. The
direct transition (`gw-direct`) is converged from 20 bands. Study it again
with the converged screening, as above.

If `GbndRnge` were still moving at 100 bands, there are two ways on: an
nscf with more bands (a new chain with **Bands (nbnd)** 200), or the
Bruneval–Gonze **terminator**, which adds an estimate of the bands left
out (**GW (plasmon pole)** › **Bruneval–Gonze terminator** in the chain's
window, or `GTermKind = "BG"` in the GW's input).

#### The converged GW

With every value set in `k6-04-gw`, select `k6-04-gw` and `k6-05-bse`, and
**Submit** (`vwf project submit k6-04-gw k6-05-bse`): the GW runs again with
the converged settings, and the BSE after it, on its new energies (yambo
notices the changed corrections and solves the BSE again). **Get results**
and **Results** give the converged GW gap.

<!-- TO FILL: the converged GW. -->

### The BSE's k-grid

**Why it matters.** The BSE builds each exciton out of transitions, from a
valence band at a k-point to a conduction band at the same k-point, one
per k-point of the grid. A finer grid changes two things:

- **The excitons' binding.** An exciton is an electron and a hole moving
  around each other. In real space silicon's lowest excitons are large,
  some 4–5 nm across, so in k-space they occupy a small region around the
  transitions they are made of. A coarse grid has few k-points there, each
  standing for a large piece of the Brillouin zone: the attraction is
  poorly sampled, and the binding comes out wrong. Here, 0.11 eV on
  6 × 6 × 6 against about 15 meV in experiment.
- **The spectrum's shape.** The absorption is a sum over the excitons. On
  216 k-points there are few of them, so the spectrum is a set of separate
  peaks broadened (0.1 eV) to look smooth, not the continuous bands of real
  absorption. As the grid is refined, peaks appear, merge and move, until
  every energy range has enough transitions.

The k-grid is usually the BSE's most demanding setting, and silicon is a
known slow case: the literature uses one or two thousand k-points, or
shifted grids, for a converged spectrum. This tutorial follows the trend
up to 12 × 12 × 12 (1728 k-points).

**Why a new chain for each grid.** The grid is the nscf's: Yambo's SAVE
holds the bands at those k-points only, and everything after it (the
screening, the kernel, the excitons) is computed on them. So a new grid
means a new nscf, p2y and BSE: not a study, a new chain. Each chain has its
own scf too, a few seconds for silicon: the nscf writes its bands into the
scf's folder, and would overwrite the first chain's, which `k6-06-bands` read.

**Why a scissor, not a GW.** A GW on each grid would cost much more (its
screening is computed for every q-point of the grid), and the GW
corrections themselves change little with the grid: they are smooth in k.
So the new chains' BSEs take the DFT energies with a **scissor** fitted to
`k6-04-gw`: the conduction bands raised by a shift (here 0.53 eV), and the
valence and conduction bands each stretched a little (by 1.0006 and
1.0118), the closest such correction to the GW's on bands 2–7. It is an
average: on the 6 × 6 × 6 grid it puts the lowest direct transition at
3.08 eV, against the GW's 3.06 eV.

**Why 6 × 6 × 6 again.** `k6-05-bse` uses the GW's own energies, the new
chains the scissor: comparing them would mix two changes. A 6 × 6 × 6 chain
with the scissor is the study's first point, and comparing it with
`k6-05-bse` also shows what the scissor costs in accuracy.

**What to make.** Four chains, each with the scissor: 6 × 6 × 6, 8 × 8 × 8,
10 × 10 × 10 and 12 × 12 × 12. They do not depend on the GW studies, and
can run at the same time.

**In the window.** **Add ▾ › QE chain to excitons…**; in **1. scf**,
**From a step…** and `k6-01-scf`: the same scf input, structure, cutoffs and
all.
In **2. nscf and p2y**, **Grid** 6 × 6 × 6 and **Bands (nbnd)** 24 (the
BSE's screening needs far fewer bands than the GW). Untick **3. Band
structure**. In **4. GW and BSE**, untick the GW; **BSE** on DFT energies
with a scissor; **Scissor › From a GW…**: choose
`k6-04-gw/outputs/gw/ndb.QP`; bands 2 to 7. **5. Resources** as before; for
the 12 × 12 × 12 chain, give the GW and BSE steps 32G and 2:00:00 (below).
Below the sections, the chain's **tag** and **name** show their defaults:
the tag `k6b` (from the grid, `k6` being taken by the first chain, with a
letter added) and the name `6×6×6 · BSE with a scissor`. Keep them, or
type your own. **Add steps**: four steps, `k6b-01-scf`, `k6b-02-nscf`,
`k6b-03-p2y` and `k6b-04-bse`, in a group of their own in the steps. Then
the same with 8, 10 and 12: chains `k8`, `k10` and `k12`. **Submit all**.

Each chain is a group in the steps, named after its grid and what it
computes; selecting the group selects its steps, to submit, follow or get
the results of one chain. On the command line, `vwf project chains` lists
them.

**On the command line**, for each grid:

```bash
vwf project add-qe-chain scf.in --nscf-grid 6 6 6 --nscf-nbnd 24 --no-bands \
    --bse scissor --scissor-from k6-04-gw/outputs/gw/ndb.QP --yambo-bands 2 7 --partition magma \
    --tasks-per-node 8 --mem 16G --time 1:00:00 \
    --yambo-tasks-per-node 1 --yambo-cpus-per-task 16
```

**What it costs.** The BSE's matrix has one row per transition, 9 per
k-point: 1944 on 6 × 6 × 6, 15552 on 12 × 12 × 12. Its memory grows with
the square of that and its full diagonalisation with the cube: our
8 × 8 × 8 BSE took under a minute; 12 × 12 × 12 is about 40 times the
diagonalisation's work, and its matrix and eigenvectors alone take some
8 GB, hence 32G.

**Reading the results.** **Spectra**, in the Project tab, draws the BSE
steps' absorption on one plot, each named with its grid and its energies
(GW or scissor), with a table of the numbers below (`vwf project spectra`
prints the table; `--csv FILE` writes the curves):

<!-- TO FILL: a screenshot of Spectra with every grid. -->

The spectra are in yambo's units, Im ε, so heights compare between grids
too, not only positions. Hover over the plot to read every curve at an
energy. **Results** says more about each step (`vwf project results` with
the BSE steps' names); our 8 × 8 × 8:

```text
BSE (Q = 0, bands 2–7 on DFT + scissor energies (+0.5277 eV)): 4608 excitons, 4558 weak or dark (under 5% of the strongest)
  lowest 3.01 eV, lowest bright 3.01 eV
  0.07 eV below the lowest direct transition (3.08 eV)
  absorption peaks: 3.15 eV (0.80), 3.90 eV (1.00), 4.73 eV (0.10), 4.99 eV (0.14), 5.27 eV (0.13), 5.75 eV (0.22) (rebuilt from the excitons, 0.1 eV broadening)
```

The numbers to compare, for each grid (the table in **Spectra** gives
them):

| Grid | k-points | Lowest bright exciton | Below the lowest direct transition | E₁ peak | E₂ peak |
|---|---|---|---|---|---|
| 6 × 6 × 6, GW (`k6-05-bse`) | 216 | 2.95 eV | 0.11 eV | 3.15 eV | 3.93 eV |
| 6 × 6 × 6, scissor | 216 | | | | |
| 8 × 8 × 8, scissor | 512 | 3.01 eV | 0.07 eV | 3.15 eV | 3.90 eV |
| 10 × 10 × 10, scissor | 1000 | | | | |
| 12 × 12 × 12, scissor | 1728 | | | | |

<!-- TO FILL: the other grids. -->

What to look at:

- **The lowest direct transition** is the same on every grid, 3.08 eV:
  Γ is on every unshifted grid, and the scissor is the same. So any change
  in the lowest exciton is a change in its **binding**. From 6 × 6 × 6 to
  8 × 8 × 8 it falls from 0.11 to 0.07 eV, towards the small binding of
  experiment: not converged yet. It is converged when two grids in a row
  agree within 0.05 eV.
- **The E₁ and E₂ peaks**, the two strongest in the 3–4.5 eV range: where
  they are, and how high. The 3.54 eV peak of 6 × 6 × 6 has gone on
  8 × 8 × 8: it was a few transitions standing alone. Peak positions are
  converged when two grids in a row agree within 0.1 eV, and their heights
  stop changing much.
- **The whole spectrum**, in **Spectra**. As the grid is refined, the
  spectrum loses its spikes, and its shape approaches experiment's: a
  shoulder rising to E₁ near 3.4 eV, and the strongest peak, E₂, near
  4.25 eV. Already from 6 × 6 × 6 to 8 × 8 × 8, both peaks lose height
  (E₁ from about 90 to 55) as their weight spreads over more transitions.
  **Scale › each to its highest point** compares the shapes alone. To see
  one exciton (its electron and hole in the Brillouin zone), select its
  step and **Visual Excitons**.

The grid to keep is the first one that agrees with the next within the
tolerances. If even 12 × 12 × 12 is not there, the remaining error is
worth stating with the results: the trend between grids says how large it
is.

**The final BSE.** Once the GW is converged too, fit the converged grid's
scissor to it: select that chain's BSE step, **Edit…**, **Edit input…**,
and **Scissor from a GW…** with `k6-04-gw/outputs/gw/ndb.QP` (`vwf project
scissor STEP k6-04-gw` on the command line); then submit it again.

### The BSE's other settings

Like the GW, the BSE has its own cutoffs, studied on `k6-05-bse` (its
**Study…** proposes them in order). They converge mostly independently of
the k-grid, so the cheap 6 × 6 × 6 grid does.

| Order | Variable | Values to try | What it sets |
|---|---|---|---|
| 1 | `BSENGexx` | 2, 4, 6, 8, 10 Ry | the exchange term's G-vectors (its local fields) |
| 2 | `NGsBlkXs` | 1, 2, 3, 4, 5 Ry | the static screening's size, in the attraction |
| 3 | `BSEBands` | 2:7, 1:8 | which bands make the transitions |

Read them back with `bse-bright` (the lowest bright exciton) and
`bse-peak` (the strongest peak). In an earlier run, `NGsBlkXs` from 1 to
5 Ry moved the lowest bright exciton by 5 meV: converged from 1 Ry. More
bands (`BSEBands`) matter for the higher peaks, E₂ and above, more than
for the lowest exciton; keep whole degenerate sets (**Bands** in the
Project tab names the windows that do).

## 7. The excitons' dispersion

The BSE above finds the excitons with no total momentum (Q = 0), the only
ones light makes by itself. Excitons can also carry momentum: an electron
at k + Q bound to a hole at k. Since silicon's gap is indirect, its lowest
exciton has the Q that joins the valence top to the conduction bottom.

**In the window.** Select `k6-05-bse` and **Edit…**, then **Edit input…** on
its run: set `BSEQptR` to `1 | 16` (every irreducible Q of the grid: on an
unshifted grid, the Q-points are the k-points). Save, and **Submit again**.
The kernel of Q = 0 is kept in the step's folder and reused; each other Q
is a BSE of its own, so the step takes about 16 times as long as before.

**On the command line**, change the block in `k6-05-bse/bse.in` by hand:

```text
% BSEQptR
 1 | 16 |
%
```

then `vwf project submit k6-05-bse`, and `vwf project get k6-05-bse` once it has
ended. `vwf project results k6-05-bse` lists the lowest exciton at each Q.

Earlier run: the lowest exciton at Q13 (the X point), **0.86 eV**, bound by
about 0.11 eV below the GW's indirect gap on the grid, the same binding as
at Q = 0. Visual Excitons shows the dispersion.

<!-- TO FILL: a plot of the lowest exciton against Q. -->

## 8. Against experiment

<!-- TO FILL: the converged numbers. -->

| | DFT (PBE) | GW | BSE | Experiment |
|---|---|---|---|---|
| Indirect gap | | | | 1.17 eV |
| Direct gap at Γ | | | | 3.4 eV |
| E₁, E₂ peaks | | | | 3.4, 4.25 eV |

## 9. All the commands

```bash
vwf project new Si-tutorial --cluster Lynx
cd Si-tutorial
vwf pseudos get --from ../Si.vasp
vwf structure ../Si.vasp --input --prefix si > scf.in
vwf project add-qe-chain scf.in --nscf-grid 6 6 6 --nscf-nbnd 100 \
    --gw --bse gw --yambo-bands 2 7 --partition magma --tasks-per-node 8 \
    --mem 16G --time 1:00:00 --yambo-tasks-per-node 1 --yambo-cpus-per-task 16
vwf project check --on-cluster
vwf project submit
vwf project watch
vwf project get
vwf project results
```

Next: [the hBN monolayer](README.md), a layer in vacuum.
