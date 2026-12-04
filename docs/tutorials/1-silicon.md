# Tutorial 1: silicon

[← Tutorials](README.md)

<!-- DRAFT, complete: every number comes from the tutorial's own run on Lynx
(2026-11-30 to 2026-12-01). Waiting for the experts' review
(docs/expert-questions.md), and for the node-scratch test (README's advice
for Lynx). -->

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
| [4. Submitting and following the jobs](#4-submitting-and-following-the-jobs) | The jobs on the cluster | 2 minutes of computing, plus the queue |
| [5. The results](#5-the-results) | The DFT bands, the GW gap, the excitons and the spectrum | minutes |
| [6. Convergence](#6-convergence) | Which settings to raise, and how far the numbers can be trusted | about 1½ hours of computing (1 hour with the fast solver), plus the queue |
| [7. The excitons' dispersion](#7-the-excitons-dispersion) | The excitons with momentum: the lowest of all | under a minute of computing |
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
fcc lattice (G stands for Γ). Beside **Density**, the k-points it makes:
149 at the default 20 per Å⁻¹. Keep **Bands (nbnd)** at 12: "4 occupied + 8
empty".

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
energies**, and a **BSE** on the GW's energies. Set the bands to 2 to 7;
the line below them says which are which: valence 2–4 (the 3 highest) and
conduction 5–7 (the 3 lowest).

> **Which bands are valence, which conduction.** Bands are numbered from
> the lowest energy up. Silicon's cell has 2 atoms with 4 valence
> electrons each: 8 electrons, 2 to a band, so bands 1–4 are occupied (the
> **valence** bands) and 5 and up are empty (the **conduction** bands). The
> gap lies between bands 4 and 5. The GW corrects the bands in this window,
> and the BSE builds its transitions from them: from a valence band to a
> conduction band. The default, 3 to 6, takes 2 on each side of the gap.
>
> **Why 2 to 7.** At Γ, silicon's three highest valence bands (2, 3, 4)
> have the same energy: they are degenerate, by the crystal's symmetry. So
> are its three lowest conduction bands (5, 6, 7). A window that takes
> only some bands of such a set breaks that symmetry, and the excitons
> built from it are wrong. This is not something to know beforehand: the
> program cannot see the degeneracies before the nscf has run, so it
> suggests 2 and 2. Once the SAVE is downloaded, the **Bands** window shows
> the sets (the levels drawn at Γ), and **Fit the project's windows**
> (`vwf project bands --fit`) names the windows that keep them whole and
> warns about steps that split them. In this tutorial, the window is set
> from the start.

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
threads per task, as in our run; 24 is faster on Lynx (the GW in 4 minutes
instead of 7½: [On Lynx](README.md#on-lynx-yambo-on-one-mpi-task-24-threads)).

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

On Lynx (magma, 8 tasks for pw.x, 1 task × 16 threads for yambo), each
step ran in seconds, the GW in a minute and a half: scf 7 s, nscf 6 s, p2y
2 s, GW 94 s, BSE 7 s, bands 4 s. Most of the time is the wait in the
queue.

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

![Silicon's DFT band structure along Γ X W K Γ L U W L K|U X, with the density of states](images/si-bands.png)

*The **Band structure** tab of **Bands** for `k6-06-bands`: valence bands
blue, conduction bands red, the gap shaded, its edges joined (0.57 eV, from
Γ to 83 % of ΓX), the density of states beside it.*

In our run, the DFT gap on the grid is **0.71 eV**, indirect, from Γ to X,
and the lowest direct gap 2.56 eV at Γ. Along the path the gap is lower,
**0.57 eV**: the conduction minimum lies 83 % of the way from Γ to X,
between the grid's points, as in the real crystal (85 %). PBE's gap is
about half of experiment's 1.17 eV: the known underestimate of DFT.

### GW

Select `k6-04-gw` and **Results** (on the command line, `vwf project results
k6-04-gw`):

```text
GW (plasmon pole, Newton solver): bands 2–7 at 16 k-points
  The correction E_QP − E_KS of each band: its mean over the k-points (from the lowest to the highest)
    band 2, valence:    -0.32 eV (-0.40 to -0.25)
    band 3, valence:    -0.38 eV (-0.46 to -0.28)
    band 4, valence:    -0.36 eV (-0.45 to -0.28)
    band 5, conduction: +0.18 eV (+0.10 to +0.28)
    band 6, conduction: +0.21 eV (+0.10 to +0.26)
    band 7, conduction: +0.24 eV (+0.12 to +0.28)
  Quasiparticle weight Z: 0.70–0.79 (1: a particle that keeps its whole weight; 0.7–0.8 is usual)
  Gap on the grid: 0.71 eV (DFT) → 1.09 eV (GW), Γ → X
  Lowest direct transition: 2.56 → 3.06 eV, at Γ
```

**How to read it.** Each band's line is its GW correction: how far GW
moves its energy from DFT's (E_QP, the quasiparticle's, minus E_KS, the
Kohn–Sham one), averaged over the 16 k-points, with the smallest and the
largest in brackets. The last two lines compare DFT with GW where it
matters: the gap on the grid, from Γ to X, and the lowest direct
transition, at Γ.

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
BSE at Q = 0, bands 2–7, on the GW's energies
  1944 excitons (one per transition: 3 valence × 3 conduction bands × 216 k-points), at 777 energies (degenerate ones together, within 0.2 meV): 9 bright, 768 weak or dark (under 5% of the strongest)
  Lowest exciton: 2.95 eV, dark; the lowest bright one 2.95 eV, 2.1 meV above it
  Binding energy: 0.11 eV, the lowest exciton below the lowest direct transition (3.06 eV)
  Absorption peaks, with their heights relative to the highest (the spectrum rebuilt from the excitons, 0.1 eV broadening):
    3.15 eV (1.00), 3.54 eV (0.27), 3.93 eV (1.00), 4.98 eV (0.13), 6.54 eV (0.08), 6.84 eV (0.10)
```

This first spectrum is far from converged; [part 8](#8-against-experiment)
sets the converged one against experiment.

**How to read it.**

- **Excitons and transitions**: the BSE has one exciton per transition it
  is built from, so 1944 of them. Excitons of the same energy (a
  degenerate set, from the crystal's symmetry) are counted together, as
  one energy: how strongly each of them absorbs is arbitrary, only their
  sum is not. Of 777 energies, only 9 absorb light noticeably. "The same
  energy" means within 0.2 meV here: yambo's single precision and the
  grid split a set by up to about 0.06 meV (the Results window's
  **Degenerate excitons: within** changes it).
- **The lowest exciton is dark**, a set that does not absorb, 2.1 meV
  below the lowest bright one: the same energy at this precision.
- **The binding energy** is the electron–hole attraction: how far the
  lowest exciton lies below the lowest transition without it, here the
  GW's direct gap at Γ.
- **The absorption peaks** come from the spectrum rebuilt from the
  excitons, each broadened by 0.1 eV. The two strong ones, at 3.15 and
  3.93 eV, are silicon's E₁ and E₂ (3.4 and 4.25 eV in experiment).

Both peaks lie about 0.3 eV below experiment's, and the binding is too
large: silicon's excitons are bound by about 15 meV, not 110. Both are
mostly the coarse k-grid, as part 6 shows: 216 k-points are few to describe
an exciton, and few to make a smooth spectrum out of separate transitions.

### In Visual Excitons

**Visual Excitons** (with `k6-05-bse` selected) opens the step's SAVE, BSE and
GW databases in Visual Excitons, which draws the absorption spectrum and
shows each exciton: its energy and brightness, and the electron and hole it
is made of in the bands and the Brillouin zone. First, with `k6-05-bse`
selected, **Get results ▾ › For Visual Excitons**: it downloads what Visual
Excitons reads, from this step and from the two it reads from, the SAVE
with its wave functions (`k6-03-p2y`) and the GW's energies (`k6-04-gw`).
On the command line: `vwf project get k6-05-bse --for-excitons`, then
`vwf project excitons k6-05-bse`.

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

This part has four sections: how to run a study; the studies to run; how
to read a study once it has run; and what ours found, with the physics
behind each setting.

### Running a study

A **study** varies one setting over a few values, everything else fixed:
it makes one copy of a step per value, with only that setting changed in
its input. When the copies have run, it reads the same result back from
each and sets the results against the values.

**In the window.**

1. Select the step to copy (`k6-04-gw` for the GW's settings) and
   **Study…**, then **New study…**.
2. **Step copied** is the step; **Variable** proposes the next one in the
   recommended order. Type the **Values**: for a cutoff, numbers (`5 10 20
   40 80`; the unit, Ry, is taken); for bands, the last band (`20 40 60 80
   100`).
3. **OK**: one copy of the step per value, grouped under it in the steps
   (`k6-07-gw-EXXRLvcs-5`…).
4. **Submit all**; when they have run, **Get results**, then **Studies**:
   the study's table and plot.

A mistake in the values, noticed before submitting: **Studies**, choose
the study, **Change values…** (or right-click the study's group in the
steps). **Remove study…** takes a study and its copies out altogether.

**On the command line**, the same:

```bash
vwf project add-study k6-04-gw EXXRLvcs 5 10 20 40 80
vwf project submit
vwf project watch
vwf project get
vwf project studies k6-gw-EXXRLvcs
vwf project change-study k6-gw-EXXRLvcs 5 10 20 40 80   # other values, before they run
```

**One after another.** Settings are studied in an order where each depends
only on the ones before it. Make a study, run it, read it, and set the
value it found in the step it copied: select the step, **Edit…**, then
**Edit input…** on its run, change the value, **Save**. Only then make the
next study, which copies the step as it is now. Studies made all at once
all start from the first settings, and the later ones answer a question
for settings you will not keep.

### The studies to run

Three groups. The GW's settings and the BSE's k-grid do not depend on each
other and can run at the same time; the BSE's other settings come last.

#### The GW: four settings, on `k6-04-gw`

| Order | Variable | Values to try | What it sets |
|---|---|---|---|
| 1 | `EXXRLvcs` | 5, 10, 20, 40, 80 Ry | the exchange's plane waves |
| 2 | `NGsBlkXp` | 2, 4, 6, 8, 10, 12 Ry | the screening matrix's size |
| 3 | `BndsRnXp` | 20, 40, 60, 80, 100 | the bands in the screening (the last band) |
| 4 | `GbndRnge` | 20, 40, 60, 80, 100 | the bands in the self-energy (the last band) |

`k6-04-gw` starts generous where that is cheap: all the exchange's plane
waves (yambo's default), 100 bands for both sums (all the nscf computed),
and a 3 Ry screening. Each copy took 1 to 6 minutes on 1 task × 16
threads (on Lynx), more for the larger screening and more bands. A
study's copies run side by side, so each study took 2½ to 6 minutes
(EXXRLvcs 2½, NGsBlkXp and BndsRnXp 6, GbndRnge 4): the four, one after
another, under 20 minutes of computing. What these settings are: [what the GW sums
over](#what-the-gw-sums-over), below.

#### The BSE's k-grid: one chain per grid

The k-grid usually matters most for the BSE. It is the nscf's grid, so it
is not a study: each grid is a new chain, from its own scf to its BSE. To
keep these chains cheap, their BSEs take the DFT energies with a
**scissor** fitted to `k6-04-gw` instead of a GW of their own. Make four:
6 × 6 × 6, 8 × 8 × 8, 10 × 10 × 10 and 12 × 12 × 12. The 6 × 6 × 6 one
repeats the first chain's grid with the scissor, so that every grid is
compared like with like. Why each of these: [the BSE's
k-grid](#the-bses-k-grid-what-changes-with-it), below.

**In the window**, for each grid:

1. **Add ▾ › QE chain to excitons…**; in **1. scf**, **From a step…** and
   `k6-01-scf`: the same scf input, structure, cutoffs and all.
2. **2. nscf and p2y**: the **Grid** (6 6 6, then 8, 10, 12) and **Bands
   (nbnd)** 24: the BSE's screening needs far fewer bands than the GW.
3. Untick **3. Band structure**.
4. **4. GW and BSE**: untick the GW; **BSE** on DFT energies with a
   scissor; **Scissor › From a GW…**: choose `k6-04-gw/outputs/gw/ndb.QP`;
   bands 2 to 7. **BSE solver**: full, as in our run, gives every exciton;
   fast (Haydock's spectrum and SLEPc's lowest excitons) gives what this
   comparison reads in a fraction of the time on the dense grids, but no
   exciton for Visual Excitons ([Projects](../projects.md#the-bses-solver-full-or-fast)).
   On 12 × 12 × 12 the fast one took 4 minutes against 28, with the same
   lowest exciton and peaks within 0.02 eV: for this comparison, choose it.
5. **5. Resources** as before; for 12 × 12 × 12, give the GW and BSE steps
   32G and 2:00:00: its BSE has 15552 transitions, its matrix and
   eigenvectors alone some 8 GB. On Lynx the BSEs took 11 s (6 × 6 × 6),
   44 s (8 × 8 × 8), 5 minutes (10 × 10 × 10) and 27 minutes
   (12 × 12 × 12): the full diagonalisation grows with the cube of the
   transitions.
6. The chain's **tag** and **name** show their defaults: `k6b` for the
   6 × 6 × 6 one (`k6` is the first chain's, so a letter is added), then
   `k8`, `k10`, `k12`. **Add steps**: four steps, `k6b-01-scf` …
   `k6b-04-bse`, in a group of their own.

Then **Submit all**. Selecting a chain's group selects its steps, to
submit, follow or get the results of one chain; on the command line, `vwf
project chains` lists them.

**On the command line**, for each grid:

```bash
vwf project add-qe-chain scf.in --nscf-grid 6 6 6 --nscf-nbnd 24 --no-bands \
    --bse scissor --scissor-from k6-04-gw/outputs/gw/ndb.QP --yambo-bands 2 7 --partition magma \
    --tasks-per-node 8 --mem 16G --time 1:00:00 \
    --yambo-tasks-per-node 1 --yambo-cpus-per-task 16
```

#### The BSE's other settings, on `k6-05-bse`

| Order | Variable | Values to try | What it sets |
|---|---|---|---|
| 1 | `BSENGexx` | 2, 4, 6, 8, 10 Ry | the exchange term's plane waves |
| 2 | `NGsBlkXs` | 1, 2, 3, 4, 5 Ry | the size of the screening in the attraction |
| 3 | `BSEBands` | 2:7, 1:8 | which bands make the transitions |

Type band windows as FIRST:LAST, separated by spaces: `2:7 1:8`. Each
window needs GW corrections for all its bands: hence bands 1–8 in the
converged GW ([below](#the-converged-gw)).

They converge mostly independently of the k-grid, so the cheap 6 × 6 × 6
grid does: nothing to change in the scf or the nscf. The copies read what
`k6-05-bse` reads, the SAVE of `k6-03-p2y` and the GW's energies in
`k6-04-gw`. So run each study while `k6-04-gw` stays as it is: all its
copies must read the same energies. The cleanest is after the converged GW
has run again ([the converged GW](#the-converged-gw)). Set **Read back** to
the lowest bright exciton (the default) or to the strongest absorption
peak.

### Reading a study

When a study's copies have run and their results are downloaded,
**Studies** shows it (on the command line, `vwf project studies NAME`).
Our first GW study:

```text
k6-gw-EXXRLvcs: EXXRLvcs (Ry) over 5, 10, 20, 40, 80, from k6-04-gw; the GW gap on the grid (eV)
     value  step                         state           result   change
         5  k6-07-gw-EXXRLvcs-5          completed        1.085
        10  k6-08-gw-EXXRLvcs-10         completed        1.091   +0.006
        20  k6-09-gw-EXXRLvcs-20         completed        1.092   +0.000
        40  k6-10-gw-EXXRLvcs-40         completed        1.092   -0.000
        80  k6-11-gw-EXXRLvcs-80         completed        1.092   +0.000
  Within 0.05 eV of the last result from EXXRLvcs = 5 on: converged there.
```

- **value**: the setting in that copy; **step**: the copy; **state**: its
  job's.
- **result**: what is read back, here the GW gap on the grid. **Read
  back** (`--quantity`) reads another: for a GW, the lowest direct
  transition (`gw-direct`); for a BSE, the lowest bright exciton
  (`bse-bright`, the default), the lowest exciton (`bse-lowest`), the
  strongest absorption peak (`bse-peak`) or the first strong one
  (`bse-first-peak`, the lowest at least half the highest). **Tolerance**
  follows it. For silicon, read peaks with the first strong one: E₁ and E₂
  are about as high, and the strongest swaps between them from one value
  to the next, a jump of 0.8 eV that is no change.
- **change**: from the value before.
- The **plot** draws the results against the values, with the tolerance
  shaded around the last result, taken as the best one.
- The **verdict**: the first value from which every result stays within the
  tolerance of the last one. That value is the one to keep: larger values
  cost time and change nothing.

Four things to look for:

1. **Small steps are not enough.** A result creeping up by 0.02 eV at each
   value can end 0.05 eV from where it started: what counts is the
   distance to the last result, which is what the verdict measures.
2. **The last value must be settled.** The verdict trusts the last result.
   If the curve is still rising or falling steeply at the end, the study
   says "not converged over these values": add larger ones (below).
3. **Each setting is converged for the others' values.** A screening
   matrix converged with few bands may need more once the bands are raised,
   which is why the order matters.
4. **The errors add up.** The first value the verdict accepts may sit near
   the tolerance's edge, and several such settings together can miss it.
   Keep each well inside, and the generous value where it is cheap
   ([the GW's](#4-the-self-energys-bands-gbndrnge) shows how).

**More values.** When a study is not converged, **New study…** on the same
step and variable with larger values (or `vwf project add-study` with
them) adds them to it: one table and one plot. If the step has been edited
since (a converged value set in it), the new copies would differ in more
than one setting, so they make a new study instead, `-2` added to its name;
**New study…** says which before **OK**.

### What the studies found

#### What the GW sums over

> The GW self-energy has two parts, each a sum that a calculation must
> stop somewhere:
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

#### 1. The exchange: EXXRLvcs

Shown above: the gap moves by 7 meV from 5 to 80 Ry, the direct
transition by 10 meV. The exchange is a sum with the occupied states only,
which are smooth, so few G-vectors do. Leaving yambo's default in
`k6-04-gw` costs a few seconds; setting `EXXRLvcs = 10 Ry` is as good.

#### 2. The screening's size: NGsBlkXp

With `EXXRLvcs = 10 Ry` set in `k6-04-gw`:

```text
     value  step                         state           result   change
         2  k6-12-gw-NGsBlkXp-2          completed        0.966
         4  k6-13-gw-NGsBlkXp-4          completed        1.091   +0.126
         6  k6-14-gw-NGsBlkXp-6          completed        1.200   +0.108
         8  k6-15-gw-NGsBlkXp-8          completed        1.246   +0.047
        10  k6-16-gw-NGsBlkXp-10         completed        1.257   +0.011
        12  k6-17-gw-NGsBlkXp-12         completed        1.261   +0.004
  Within 0.05 eV of the last result from NGsBlkXp = 8 on: converged there.
```

The gap climbs by 0.3 eV before it settles: the screening matters. At small
sizes it moves in jumps, because yambo takes the G-vectors in whole
**shells**, all those of the same length together, since the crystal's
symmetry mixes them. Its report (the step's `r-…` file in `outputs/`) gives
the matrix's size, `X matrix size`: 27 G-vectors at 2 Ry, 137 at 8 Ry.
Converged from 8 Ry; the direct transition (`gw-direct`) from 6 Ry.

#### 3. The screening's bands: BndsRnXp

With `NGsBlkXp = 8 Ry` set:

```text
     value  step                         state           result   change
        20  k6-18-gw-BndsRnXp-20         completed        1.210
        40  k6-19-gw-BndsRnXp-40         completed        1.227   +0.017
        60  k6-20-gw-BndsRnXp-60         completed        1.235   +0.009
        80  k6-21-gw-BndsRnXp-80         completed        1.242   +0.007
       100  k6-22-gw-BndsRnXp-100        completed        1.246   +0.004
  Within 0.05 eV of the last result from BndsRnXp = 20 on: converged there.
```

The typical shape of a band sum: the result climbs, by less at each step,
towards its limit. Converged from 20 bands by the verdict, yet 20 bands
leave the gap 0.036 eV below 100 bands': inside the tolerance, but not by
much (see the next section's end).

#### 4. The self-energy's bands: GbndRnge

With `BndsRnXp` 1–20 set:

```text
     value  step                         state           result   change
        20  k6-23-gw-GbndRnge-20         completed        1.119
        40  k6-24-gw-GbndRnge-40         completed        1.177   +0.058
        60  k6-25-gw-GbndRnge-60         completed        1.197   +0.019
        80  k6-26-gw-GbndRnge-80         completed        1.206   +0.009
       100  k6-27-gw-GbndRnge-100        completed        1.210   +0.004
  Within 0.05 eV of the last result from GbndRnge = 40 on: converged there.
```

The slowest sum, as expected: still 4 meV per 20 bands at 100. Converged
from 40 bands; the direct transition from 20.

If `GbndRnge` were still moving at 100 bands, there are two ways on: an
nscf with more bands (a new chain with **Bands (nbnd)** 200), or the
Bruneval–Gonze **terminator**, which adds an estimate of the bands left
out (**GW (plasmon pole)** › **Bruneval–Gonze terminator** in the chain's
window, or `GTermKind = "BG"` in the GW's input).

**The errors add up.** Each setting was converged on its own, and each
first value the verdict accepts sits near the tolerance's edge. Against
the largest values tried:

| Setting kept | Gap below the largest value's |
|---|---|
| `NGsBlkXp` 8 Ry (against 12) | 0.015 eV |
| `BndsRnXp` 20 (against 100) | 0.036 eV |
| `GbndRnge` 40 (against 100) | 0.033 eV |
| Together | about 0.08 eV |

Together they leave the gap about 0.08 eV low: beyond the 0.05 eV
tolerance, though each passed. So keep each setting well inside the
tolerance, a third of it say, and keep the generous value where it is
cheap. For silicon each GW copy takes minutes, so the converged GW takes
`NGsBlkXp = 10 Ry`, `BndsRnXp` 1–100 and `GbndRnge` 1–100: then each is
within 0.01 eV of where its sum is heading.

#### The converged GW

Set those values in `k6-04-gw` (with `EXXRLvcs = 10 Ry`), and widen its
bands too: the BSE's band window is studied up to 1–8 below, and those
bands need GW corrections of their own (without them, yambo fits a line
through the corrections it has and extrapolates; the checks warn). In
**Edit input…**, set **QPkrange** to k-points 1–16 and bands 1–8
(`1 | 16 | 1 | 8 |`). In a one-shot GW each band's correction is computed
on its own, so bands 2–7 do not change.

Then select `k6-04-gw` and `k6-05-bse`, **Submit 2 again** (`vwf project
submit k6-04-gw k6-05-bse`), and **Get results** once they have run. Both
start afresh: the GW because its input changed, the BSE because the GW
under it ran again. **Submit** deletes their earlier databases on the
cluster first (`gw/`, `bse/`) and says so in its status line: yambo would
otherwise stop, unable to write a larger screening over the earlier one.
**Results** for `k6-04-gw` then shows bands 1 to 8, and the converged gap.

Our converged run, against the first:

```text
GW (plasmon pole, Newton solver): bands 1–8 at 16 k-points
  The correction E_QP − E_KS of each band: its mean over the k-points (from the lowest to the highest)
    band 1, valence:    -0.28 eV (-0.42 to -0.13)
    band 2, valence:    -0.49 eV (-0.53 to -0.41)
    band 3, valence:    -0.53 eV (-0.57 to -0.49)
    band 4, valence:    -0.53 eV (-0.56 to -0.49)
    band 5, conduction: +0.10 eV (+0.05 to +0.18)
    band 6, conduction: +0.13 eV (+0.06 to +0.19)
    band 7, conduction: +0.14 eV (-0.03 to +0.19)
    band 8, conduction: +0.10 eV (-0.15 to +0.20)
  Quasiparticle weight Z: 0.61–0.79 (1: a particle that keeps its whole weight; 0.7–0.8 is usual)
  Gap on the grid: 0.71 eV (DFT) → 1.26 eV (GW), Γ → X
  Lowest direct transition: 2.56 → 3.19 eV, at Γ
```

| | First run | Converged |
|---|---|---|
| GW gap on the grid (Γ → X) | 1.09 eV | 1.26 eV |
| GW lowest direct transition (Γ) | 3.06 eV | 3.19 eV |
| Lowest bright exciton (BSE) | 2.95 eV | 3.08 eV |
| Binding energy | 0.11 eV | 0.11 eV |
| E₁, E₂ peaks | 3.15, 3.93 eV | 3.22, 4.03 eV |

The converged settings open the gap by 0.17 eV: as large as GW's own
uncertainties, and the reason to converge. The gap on the grid is Γ → X;
the true conduction minimum lies at 85 % of ΓX, where DFT puts it 0.14 eV
lower (part 5), so the GW gap there is about 1.26 − 0.14 ≈ **1.12 eV**,
against experiment's 1.17 eV. The binding does not move: on this grid it
is set by the k-points, not by the GW (the k-grid study below). The peaks
are still about 0.2 eV below experiment's; part of that is the grid.

#### The GW's own k-grid, and RIM

The GW above ran on 6 × 6 × 6, and its k-grid was not studied: is the
gap converged in it? And yambo treats the Coulomb interaction's divergence
at q = 0 by taking its value at a small fixed q, unless **RIM** averages
it over random points around each q-point, which can matter on a coarse
grid. Three more chains settle both, each with only scf, nscf (100 bands),
p2y and a GW, on the converged settings (`NGsBlkXp = 10 Ry`, bands 1–100,
`QPkrange` bands 2–7), 1 task × 24 threads: `k6r` (6 × 6 × 6, **RIM**
ticked under the GW in the chain window), `k8g` (8 × 8 × 8) and `k8r`
(8 × 8 × 8, RIM). Run side by side, they took 13 minutes: the 8 × 8 × 8
GWs have 29 irreducible k-points against 16.

| GW | Grid | RIM | Gap on the grid | Its GW correction | Lowest direct transition |
|---|---|---|---|---|---|
| `k6-04-gw` | 6 × 6 × 6 | no | 0.71 → 1.26 eV (Γ → X) | +0.55 eV | 3.19 eV |
| `k6r-04-gw` | 6 × 6 × 6 | yes | 0.71 → 1.28 eV (Γ → X) | +0.57 eV | 3.22 eV |
| `k8g-04-gw` | 8 × 8 × 8 | no | 0.61 → 1.16 eV (Γ → k18) | +0.55 eV | 3.19 eV |
| `k8r-04-gw` | 8 × 8 × 8 | yes | 0.61 → 1.17 eV (Γ → k18) | +0.56 eV | 3.21 eV |

Compare the corrections, not the gaps: 8 × 8 × 8 has a point (k18)
nearer the conduction bands' true bottom than X, so its DFT gap is smaller
to begin with. From 6 × 6 × 6 to 8 × 8 × 8 the correction moves by less
than 0.01 eV: **the GW is converged in its grid**. RIM moves the gaps by
0.01–0.03 eV, within the tolerance, so silicon needs no RIM on these
grids. It does move each band's correction by about −0.15 eV (band 4:
−0.53 → −0.69 eV), all states alike, which is why the gaps barely notice:
a single band's correction can move while the gap stays put.

The 8 × 8 × 8 grid also checks part 5's estimate of the gap at the true
minimum: DFT's 0.57 eV there, plus the correction, 0.55–0.56 eV, gives
1.12–1.13 eV, against 1.17 eV measured.

#### The BSE's k-grid: what changes with it

The BSE builds each exciton out of transitions, from a valence band at a
k-point to a conduction band at the same k-point, one per k-point of the
grid. A finer grid changes two things:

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

Silicon is a known slow case: the literature uses one or two thousand
k-points, or shifted grids, for a converged spectrum. This tutorial follows
the trend up to 12 × 12 × 12 (1728 k-points).

**Why the chains are made as they are.**

- **A new chain per grid**: Yambo's SAVE holds the bands at the nscf's
  k-points only, and everything after it (the screening, the kernel, the
  excitons) is computed on them. Each chain has its own scf too, a few
  seconds for silicon: the nscf writes its bands into the scf's folder,
  and would overwrite the first chain's, which `k6-06-bands` read.
- **A scissor, not a GW**: a GW on each grid would cost much more (its
  screening is computed for every q-point of the grid), and the GW
  corrections themselves change little with the grid: they are smooth in
  k. The scissor raises the conduction bands by a shift (here 0.53 eV) and
  stretches the valence and conduction bands a little (by 1.0006 and
  1.0118): the closest such correction to the GW's on bands 2–7. It is an
  average: it puts the lowest direct transition at 3.08 eV, against the
  GW's 3.06 eV.
- **6 × 6 × 6 again**: `k6-05-bse` uses the GW's own energies, the new
  chains the scissor; comparing them would mix two changes. The
  6 × 6 × 6 chain with the scissor is the first point of the comparison,
  and set against `k6-05-bse` it shows what the scissor costs in accuracy.

**Reading the results.** **Spectra**, in the Project tab, draws the BSE
steps' absorption on one plot, each named with its grid and its energies
(GW or scissor), with a table of the numbers below (`vwf project spectra`
prints the table; `--csv FILE` writes the curves).

The spectra are in yambo's units, Im ε, so heights compare between grids
too, not only positions. Hover over the plot to read every curve at an
energy, and switch **Scale** to each to its highest point to compare the
shapes alone. Our four grids (`vwf project spectra`; E₁ and E₂ read as the
first strong peak and the next, their heights in Im ε):

| Grid | k-points | Lowest bright exciton | Binding energy | E₁ | E₂ | Heights of E₁, E₂ |
|---|---|---|---|---|---|---|
| 6 × 6 × 6 | 216 | 2.99 eV | 0.092 eV | 3.12 eV | 3.94 eV | 83, 95 |
| 8 × 8 × 8 | 512 | 3.01 eV | 0.075 eV | 3.16 eV | 3.90 eV | 56, 70 |
| 10 × 10 × 10 | 1000 | 3.03 eV | 0.059 eV | 3.18 eV | 3.90 eV | 44, 47 |
| 12 × 12 × 12 | 1728 | 3.04 eV | 0.047 eV | 3.20 eV | 3.98 eV | 38, 48 |

All four use the same scissor, so their lowest direct transition is the
same, 3.08 eV (Γ is on every unshifted grid): what differs is the grid
alone. Each quantity converges in its own way:

- **The lowest exciton, and its binding.** It moves by less than 0.02 eV
  from one grid to the next: within the 0.05 eV tolerance from 8 × 8 × 8
  on. But it moves steadily one way, so the binding is still shrinking:
  0.092, 0.075, 0.059, 0.047 eV. It falls in proportion to 1/n (n the
  points along each axis); a straight line through the four heads to about
  0.004 eV for an endless grid, the size of silicon's real binding (about
  15 meV). So most of the 0.05 eV left at 12 × 12 × 12 is the grid's
  doing, as explained above.
- **The peaks' positions.** E₁ goes 3.12 → 3.16 → 3.18 → 3.20 eV, E₂ stays
  at 3.90–3.98 eV: from 8 × 8 × 8 on, each grid agrees with the next
  within the 0.1 eV tolerance.
- **The heights and the shape**, last. E₁ falls from 83 to 38 as its weight
  spreads over more transitions. Between E₁ and E₂ a third peak comes and
  goes with the grid (3.57, none, 3.71, 3.54 eV): a few transitions
  standing alone, too few in that range yet. On 12 × 12 × 12 the heights,
  38 and 48, are already close to experiment's, about 35 and 47 (D. E.
  Aspnes and A. A. Studna, Phys. Rev. B 27, 985 (1983)).

**The decision.** Keep 12 × 12 × 12: the first grid where both the
positions and the heights have settled, at 27 minutes a BSE. State with
the results what is left: peak positions converged within 0.1 eV, a
binding of about 0.05 eV still shrinking (towards a few meV), and a shape
between E₁ and E₂ that would need many more k-points, or shifted grids,
to be smooth.

![The absorption on four k-grids, in Spectra](images/si-kgrids.png)

***Spectra** with the four chains' BSEs ticked. The 12 × 12 × 12 curve is
the final run, on the scissor refitted to the converged GW: it lies about
0.11 eV to the right of where the comparison above read it (the first run,
on the first GW's scissor, was replaced by it).*

**The final BSE.** It is the converged grid's BSE, with everything else
converged too: select `k12-04-bse`, **Edit…**, **Edit input…**; **Scissor
from a GW…** with the converged GW's `k6-04-gw/outputs/gw/ndb.QP` (`vwf
project scissor k12-04-bse k6-04-gw` on the command line), and the BSE's
own values found on `k6-05-bse` (`BSENGexx`, `NGsBlkXs`, `BSEBands`,
[below](#the-bses-other-settings)); then **Submit again** (it starts
afresh: its input changed) and **Get results**. The converged GW's lowest
direct transition is 3.19 eV, 0.11 eV above the first GW's, so everything
should move up by about that: the lowest exciton near 3.15 eV, E₁ near
3.31 eV and E₂ near 4.09 eV.

Our final BSE (`k12-04-bse`, the scissor refitted: +0.65 eV, stretches
1.0031 and 0.9951):

```text
Time: yambo ran 28 min 18 s: 95 % diagonalising the BSE matrix (26 min 59 s)
BSE at Q = 0, bands 2–7, on DFT energies with a scissor (+0.6458 eV)
  15552 excitons (one per transition: 3 valence × 3 conduction bands × 1728 k-points), at 3994 energies (degenerate ones together, within 0.2 meV): 39 bright, 3955 weak or dark (under 5% of the strongest)
  Lowest exciton: 3.14 eV, dark; the lowest bright one 3.14 eV, 0.4 meV above it
  Binding energy: 0.06 eV, the lowest exciton below the lowest direct transition (3.20 eV)
  Absorption peaks, with their heights relative to the highest (the spectrum rebuilt from the excitons, 0.1 eV broadening):
    3.30 eV (0.79), 3.63 eV (0.75), 4.08 eV (1.00), 4.72 eV (0.31), 5.02 eV (0.44), 5.99 eV (0.11)
```

As predicted to within 0.01 eV: the lowest exciton at 3.14 eV, E₁ at 3.30
eV and E₂ at 4.08 eV, with heights 38 and 49 in Im ε (experiment: about
35 and 47). The peak at 3.63 eV between them is the grid's, as the k-grid
comparison showed. Its BSE database came back read in part (its excitons
without their 4 GB of eigenvectors: [Projects](../projects.md#getting-results)).

#### The BSE's other settings

Both cutoffs barely matter for silicon. `BSENGexx` from 2 to 10 Ry moves
the lowest bright exciton by 5 meV (2.946 to 2.951 eV) and the first
strong peak, E₁, by 19 meV (3.128 to 3.147 eV): converged from 2 Ry, 6 Ry
to be safe. `NGsBlkXs` from 1 to 5 Ry moves them by 4 and 5 meV: converged
from 1 Ry. Read with the strongest peak (`bse-peak`) instead, both studies
show a jump of 0.8 eV: E₁ and E₂ are about as high, and the strongest
swaps between them. The first strong peak (`bse-first-peak`) follows E₁.

More bands (`BSEBands`) matter for the higher peaks, E₂ and above, more
than for the lowest exciton, so read them with the first strong peak and
in **Spectra** too, not only with the lowest exciton.

Our BSEBands study, on the converged GW: from 2–7 to 1–8 (16 transitions
per k-point instead of 9), the lowest bright exciton stays at 3.080 eV,
E₁ moves by 5 meV (3.217 to 3.212 eV) and E₂ by less than 0.01 eV; the
heights change by 2–3 %, and nothing up to 7 eV moves by more than
0.04 eV. Bands 2–7 are enough for silicon's spectrum below 7 eV.

## 7. The excitons' dispersion

The BSE above finds the excitons with no total momentum (Q = 0), the only
ones light makes by itself. Excitons can also carry momentum: an electron
at k + Q bound to a hole at k. Since silicon's gap is indirect, its lowest
exciton has the Q that joins the valence top to the conduction bottom.

**In the window.** Select `k6-05-bse` and **Edit…**, then **Edit input…** on
its run: set `BSEQptR` to `1 | 16` (every irreducible Q of the grid: on an
unshifted grid, the Q-points are the k-points). Save, and **Submit again**.
Its input changed, so it starts afresh (its `bse/` on the cluster deleted
first); each Q is a BSE of its own, so the step takes about 16 times as long
as before: under a minute for silicon on 6 × 6 × 6 (49 s on 24 threads).

**On the command line**, change the block in `k6-05-bse/bse.in` by hand:

```text
% BSEQptR
 1 | 16 |
%
```

then `vwf project submit k6-05-bse`, and `vwf project get k6-05-bse` once it has
ended. `vwf project results k6-05-bse` lists the lowest exciton at each Q.

Our run (on the converged GW, 24 threads: 49 s for the 16 BSEs):

```text
Exciton dispersion (16 Q-points; the lowest exciton at each, eV, in yambo's q-point list):
  Q1 (Γ) 3.08, Q2 2.62, Q3 2.19, Q4 (L) 2.03, Q5 2.18, Q6 1.61
  Q7 1.74, Q8 2.09, Q9 1.75, Q10 1.16, Q11 1.50, Q12 1.72
  Q13 (X) 1.15, Q14 1.73, Q15 2.09, Q16 1.75
  lowest of all: 1.15 eV at Q13 (X), 1.93 eV below Q = 0's: an indirect exciton (light alone cannot make it; with a phonon it can)
```

![The lowest exciton at each Q-point of the 6×6×6 grid](images/si-dispersion.png)

*The lowest exciton at each irreducible Q-point, the special ones and
those on the line from Γ to X named: Q5 is a third of the way to X, Q10
two thirds.*

How to read it:

- **The lowest exciton of all is at X**, 1.15 eV: an electron near the
  conduction bands' bottom, a hole at the valence top (Γ), the pair
  carrying the momentum between them. It lies 0.11 eV below the GW's gap
  on the grid from Γ to X (1.26 eV): the same binding as the excitons at
  Q = 0, as expected on the same grid.
- **Q10, two thirds of the way to X, is nearly as low** (1.16 eV): the
  conduction bands' true bottom lies between them, at 85 % of ΓX, so the
  lowest exciton of a finer grid would sit there, slightly lower still.
- **At Q = 0 the lowest is 1.93 eV higher** (3.08 eV): light, which
  carries almost no momentum, makes only those. The excitons at X are
  made only with a phonon's help: silicon's weak absorption below
  3.4 eV.
- **Against experiment:** silicon's lowest (indirect) exciton is measured
  at about 1.155 eV, 15 meV below its 1.17 eV gap. Our 1.15 eV agrees, but
  partly by luck: our GW gap at X is above the true minimum's (by about
  0.14 eV, part 5), and our binding too large (0.11 eV against 15 meV,
  the coarse grid's, part 6); the two errors nearly cancel.

**Visual Excitons** (with `k6-05-bse` selected, after **Get results ▾ ›
For Visual Excitons**) draws the dispersion along a path, and shows each
exciton's electron and hole in the Brillouin zone.

## 8. Against experiment

| | DFT (PBE) | GW | BSE | Experiment |
|---|---|---|---|---|
| Indirect gap | 0.57 eV (path) | 1.12 eV (1.26 on the grid, less DFT's 0.14 to the true minimum) | | 1.17 eV |
| Direct gap at Γ | 2.56 eV | 3.19 eV | | 3.4 eV |
| Lowest exciton (Q = 0) | | | 3.14 eV, bound by 0.06 eV | bound by about 15 meV |
| E₁, E₂ peaks | | | 3.30, 4.08 eV | 3.4, 4.25 eV |
| E₁, E₂ heights (Im ε) | | | 38, 49 | about 35, 47 |

![The converged absorption against the measured E₁ and E₂](images/si-absorption.png)

*The final BSE's absorption (12 × 12 × 12, on the converged GW's scissor),
with the measured E₁ and E₂: their positions, and their heights read from
Aspnes and Studna's ellipsometry, approximately.*

*(Experiment: the gaps at low temperature; the peaks and heights from
ellipsometry at room temperature, D. E. Aspnes and A. A. Studna, Phys.
Rev. B 27, 985 (1983); Lautenschlager et al., Phys. Rev. B 36, 4821
(1987).)*

What each method brings:

- **DFT** gives the bands' shapes, but gaps about half of experiment's.
- **GW** opens the indirect gap to within 0.05 eV of experiment. The direct
  gap at Γ stays 0.2 eV low: a known limit of a one-shot GW starting from
  PBE (G₀W₀@PBE) for silicon's direct transitions.
- **The BSE** turns the transitions into the measured spectrum's shape:
  without the electron–hole attraction E₁ would be far too weak, and here
  its height is within 10 % of experiment's. Its peaks sit 0.1–0.17 eV low,
  mostly the GW's direct gap carried over.
- **What is left**: the binding (0.06 eV, still shrinking with the grid
  towards a few meV, part 6), the spectrum's shape between E₁ and E₂
  (more k-points), and the direct gap (beyond one-shot GW: self-consistent
  GW, or a starting point other than PBE). Temperature also shifts the
  measured peaks by some tens of meV.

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

Next: [the hBN monolayer](2-hbn.md), a layer in vacuum.
