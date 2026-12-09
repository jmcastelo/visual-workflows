# Tutorial 2: an hBN monolayer

[← Tutorials](README.md)

<!-- DRAFT, to be followed on a fresh run: every "TO FILL" takes that run's
numbers. Hints from the first hBN test (2026-11-25, 15×15×1, 20 Å, bands
3–6, 24 bands) are given in comments; they are not results. -->

A single layer of hexagonal boron nitride (hBN): boron and nitrogen atoms
in a honeycomb, one atom thick. It is a wide-gap insulator whose
absorption is dominated by one strongly bound exciton. Where silicon's
excitons are bound by a few meV, hBN's lowest is bound by about 2 eV: in
a single layer, little material surrounds the electron and the hole to
screen their attraction.

This tutorial assumes [silicon's](1-silicon.md): the project, the chain,
submitting, studies, Spectra and Visual Excitons work the same way, and are
only recalled here. It dwells on what a layer changes:

- **the vacuum**: a layer is computed as a stack of layers far apart; how
  far, and which results depend on it;
- **the Coulomb cutoff and RIM-W**: what they correct, and that the
  program sets them for you;
- **the band window**: chosen from the bands once the SAVE is there,
  before the GW and the BSE run;
- **a strongly bound exciton**: how to recognise it, and how its binding
  converges.

| Part | What you do | Time |
|---|---|---|
| [1. The question](#1-the-question) | What is measured on a monolayer, and what to compute | reading |
| [2. The structure](#2-the-structure) | A layer with vacuum, the scf input | minutes |
| [3. The chain](#3-the-chain) | The steps, with the cutoff and RIM-W | minutes |
| [4. The band window, then the rest](#4-the-band-window-then-the-rest) | Submit the SAVE first, fit the window, then the GW and BSE | about 45 minutes of computing, plus the queue |
| [5. The results](#5-the-results) | Bands, the vacuum state, the GW gap, the bright exciton | minutes |
| [6. Convergence](#6-convergence) | The vacuum, the GW, the k-grid, the BSE | <!-- TO FILL --> |
| [7. Against experiment](#7-against-experiment) | The numbers against measurements and other calculations | reading |
| [8. All the commands](#8-all-the-commands) | Parts 2–4 on the command line | |

## 1. The question

Light falling on an hBN monolayer is barely absorbed below about 6 eV;
there it meets a strong, sharp peak. That peak is not the band gap: it is
an exciton, an electron and a hole bound to each other, lying well below
the gap. Measured on monolayers, the peak is at about 6.1 eV
(Elias et al., Nature Communications 10, 2639 (2019); the layers there lie
on a substrate, which screens and so shifts it a little).
<!-- TO CHECK: the reference and the value. -->

Calculations of a free-standing monolayer (GW for the gap, the BSE for
the excitons) put the gap at K at about 7.2–7.8 eV and the lowest exciton
at about 5.3–5.7 eV, bound by about 2 eV.
<!-- TO CHECK: these ranges are from memory of published G₀W₀ + BSE work,
not from a specific paper; cite one, or say so in the text. -->

The aim: compute the gap and the exciton, see the 2 eV of binding, and
learn which settings a layer needs that a bulk crystal does not.

## 2. The structure

### The structure file

Save this as `hBN.vasp`: the hexagonal cell, a = 2.504 Å, one boron and
one nitrogen atom, and 20 Å along c, most of it vacuum:

```text
hBN monolayer
1.0
   2.504000000   0.000000000   0.000000000
  -1.252000000   2.168527149   0.000000000
   0.000000000   0.000000000  20.000000000
B N
1 1
Direct
   0.000000000   0.000000000   0.500000000
   0.333333333   0.666666667   0.500000000
```

**Or from a database.** The pw.x editor's **Structure › From a
database…** (below), with `BN`, finds this layer in Materials Cloud's MC2D
(one entry) and in 2DMatpedia and JARVIS-DFT; on the command line,
`vwf find-structure BN --database mc2d`, then
`vwf get-structure mc2d 04b28fdc-d42b-4904-95b1-efb3627236f7 -o hBN.cif`.
The file saved says where it came from and what to cite. MC2D's layer is
computed, relaxed by DFT: a = 2.509 Å, 0.2 % above the measured 2.504 Å
used here. Either works for this tutorial, which keeps the measured value.
<!-- TO CHECK with the experts: measured or relaxed lattice constants for
GW and BSE (docs/expert-questions.md). -->

**On the command line**, `vwf structure hBN.vasp` tells what the program
sees in it:

```text
BN (hBN.vasp): 2 atoms, 108.600 Å³
Space group P-6m2 (187), point group -6m2, HEX lattice
Vacuum along c: one k-point there; Yambo's Coulomb cutoff along z (CUTGeo = "slab z")
k-points for 0.2 Å⁻¹: 15 15 1 0 0 0 (pw.x computes 27)
```

The third line is what matters: the program has found the vacuum, and
from now on treats the structure as a layer.

> **The physics: a layer in a periodic code.** pw.x and Yambo work with
> crystals, repeated in all three directions. A layer is computed as a
> stack of layers, far enough apart that they barely touch: the cell's
> height (here 20 Å, 3.3 Å of which is the layer's own thickness) is the
> distance between copies. Two things follow. One k-point across the layer
> is enough (nothing changes along c), so the grids are 15 × 15 × 1. And
> the copies still feel each other through the long-range Coulomb
> interaction, unless it is cut off (part 3).

### A new project and the scf input

**In the window**, as for silicon: **New project…** `hBN-tutorial`; **Add ▾
› QE chain to excitons…**; in **1. scf**, **Make the scf input…**:

1. **Structure › Import structure…**: `hBN.vasp` (or **From a
   database…**, above). The editor shows space
   group P-6m2 (187) and writes the cell as `ibrav = 4`.
2. **Pseudopotentials › PseudoDojo…**: PBE, scalar relativistic, standard,
   for B and N; then **Use suggested cutoffs**.
   <!-- TO FILL: the cutoffs it suggests. -->
3. **k-points › Grid from spacing**, 0.2 Å⁻¹: 15 × 15 × 1.
4. **Settings**: `prefix` `hbn`.

**On the command line:**

```bash
vwf project new hBN-tutorial --cluster Lynx
cd hBN-tutorial
vwf pseudos get --from ../hBN.vasp
vwf structure ../hBN.vasp --input --prefix hbn > scf.in
```

> **Why 15 × 15 × 1, and why it matters that 15 is a multiple of 3.**
> hBN's gap is at K, the corner of the hexagonal Brillouin zone, a third of
> the way along each reciprocal vector. An unshifted n × n grid contains K
> only when n is a multiple of 3: 12, 15, 18, 24, 30 do; 16 or 20 would
> miss the very point where the gap and the exciton are. Every grid in
> this tutorial is a multiple of 3.

## 3. The chain

**2. nscf and p2y:** Grid 15 × 15 × 1, **Bands (nbnd) 200**. The line below
reads "4 occupied + 196 empty". hBN has 8 valence electrons per cell
(boron 3, nitrogen 5), four bands' worth.

> **Why 200 bands, against silicon's 100.** The GW sums over empty
> bands. In a layer many of them are states of the vacuum, spread between
> the layers; the sums need more bands to reach the same energy above the
> gap. Part 6's band studies go up to 200.

**3. Band structure:** ticked, **Path** empty: the line shows `G M K G`,
the lattice's standard path kept to the layer's plane. (Points above the
plane, A, L, H, would show flat lines: a single layer's bands do not change
across it.) Bands (nbnd) 12.

**4. GW and BSE:** **Yambo, after p2y**, GW, BSE on the GW's energies.
Leave the bands at their default for now: part 4 chooses them from the
bands themselves. Leave **RIM-W in a layer's BSE kernel** ticked.

**5. Resources:** as for silicon: magma, 1 node, 8 MPI tasks, 16G, 1:00:00;
the GW and BSE steps 1 task × 24 threads.

**Tag and name:** the defaults, `k15x15x1` and `15×15×1 · GW + BSE +
bands`. **Add steps**: `k15x15x1-01-scf` to `k15x15x1-06-bands`.

**On the command line:**

```bash
vwf project add-qe-chain scf.in --nscf-grid 15 15 1 --nscf-nbnd 200 --bands-nbnd 12 \
    --gw --bse gw --partition magma --tasks-per-node 8 --mem 16G --time 1:00:00 \
    --yambo-tasks-per-node 1 --yambo-cpus-per-task 24
```

**What the program set for a layer.** Select `k15x15x1-04-gw` and look at
its **Input**:

- `rim_cut`, `CUTGeo = "slab z"`, `RandQpts`, `RandGvec`: the **Coulomb
  cutoff**, along the vacuum's direction;
- `rim_w`, `RandGvecW = 15 RL`: **RIM-W**;
- `NGsBlkXp` raised above silicon's 3 Ry, so that the screening covers the
  G-vectors RIM-W reaches;
- `LongDrXp` along x, in the layer's plane.

The BSE step has the same, with `BLongDir` in the plane.

> **The physics: the Coulomb cutoff and RIM-W.** In the stack of layers,
> an electron in one layer feels the copies of every other through the
> Coulomb interaction, which reaches far. The **cutoff** (`CUTGeo = "slab
> z"`) switches the interaction off beyond half the cell's height: each
> layer then sees only itself, as a free-standing one would. But a layer
> screens differently from a bulk crystal: its screening fades as the
> electron and the hole move apart in the plane (small q), and a coarse
> k-grid samples that region poorly. **RIM-W** averages the screened
> interaction W around each q-point, as RIM does the bare one: without it,
> a layer's GW gap comes out far too large on a coarse grid (Yambo's MoS₂
> tutorial: 4.12 eV with the cutoff alone, 2.81 eV with RIM-W). The light's
> direction (`LongDrXp`, `BLongDir`) is set in the plane: light falling
> across a layer barely excites it.
>
> Read more: Yambo's 2D tutorials (hBN, MoS₂) on the
> [Yambo wiki](https://wiki.yambo-code.eu/wiki/index.php?title=Tutorials).

## 4. The band window, then the rest

For silicon the window, bands 2 to 7, was set from the start, from what
we knew of its degeneracies. Here we let the bands say it.

**Submit the SAVE first.** Select `k15x15x1-01-scf`, `-02-nscf` and
`-03-p2y`, and **Submit 3**. When they have completed, select `-03-p2y`,
**Get results**, and **Bands**.

**Fit the window.** In the Bands window, **Details**, then **Fit the
project's windows**. At the k-points of the valence top, the conduction
bottom and the lowest direct transition, it finds the bands that share
the top valence band's energy and the bottom conduction band's (a
degenerate set), and grows the GW's `QPkrange` and the BSE's `BSEBands`
to hold them whole, never shrinking them. For hBN:

```text
Nothing to fit: every yambo window already holds bands 4–5 (the top valence and bottom conduction bands are each alone at the gap's edges: no degenerate set to keep whole).
```

The gap is direct, 4.70 eV at K (the corner of the hexagonal zone: k27
of the 27 irreducible k-points), and there band 4, the top valence band,
and band 5, the bottom conduction band, stand alone: nothing shares their
energies. So the window the chain made, bands 3–6 (two valence, two
conduction), already holds them, and stays. Silicon was different: three
valence bands meet at its top at Γ, so its window had to start at band 2.

On the command line: `vwf project bands --fit`.

**Then the rest:** **Submit all**, in the top bar: it submits every step
not done yet, so the GW, the BSE and the band structure, and not the
three that have run. (Selecting the chain's group and **Submit** would
submit all six again: chosen steps are submitted whatever they did
before.)

In our run, on one node, the first three steps took about a minute
(scf 6 s, nscf 51 s, p2y 9 s). Then the GW took 44 minutes, 90 % of it
the self-energy summed over 200 bands; the BSE 2 minutes after it; and
the band structure 21 s, alongside the GW. The GW and the BSE ran on 24
CPUs.

## 5. The results

### The DFT bands, and a state in the vacuum

<!-- TO CHECK: the numbers of this part are from a run on MC2D's layer (a =
2.509 Å), while part 2 says the tutorial keeps the measured 2.504 Å: run
again on 2.504 Å, or make MC2D's layer the tutorial's. -->

**Bands** on `k15x15x1-06-bands`, **Band structure** tab:

![hBN's DFT band structure along Γ M K Γ, with the density of states](images/hbn-bands.png)

*The **Band structure** tab of **Bands** for `k15x15x1-06-bands`: valence
bands blue, conduction bands red, the gap shaded, its edges joined (4.70
eV, at K).*

In our run, the DFT gap is **4.70 eV**, direct, at K, on the grid and
along the path alike. PBE's gap is too small, as for silicon; GW corrects
it below.

Look at Γ, at both ends of the path. The lowest conduction band there,
at 4.71 eV, is only 15 meV above the one at K. That state is not hBN's
own: it is a **nearly free electron state**, spread into the vacuum
between the layers. Its energy depends on how much vacuum there is (part
6), so with another height it can come out below K's, and the DFT gap
becomes "indirect", from K to Γ. The gap that matters for the absorption
is the direct one at K: light makes an electron and a hole at the same
k-point.

### GW

**Results** on `k15x15x1-04-gw`:

```text
GW (plasmon pole, Newton solver): bands 3–6 at 27 k-points
  The correction E_QP − E_KS of each band: its mean over the k-points (from the lowest to the highest)
    band 3, valence:    -1.51 eV (-1.93 to -1.12)
    band 4, valence:    -1.31 eV (-1.67 to -1.02)
    band 5, conduction: +1.26 eV (+0.58 to +1.89)
    band 6, conduction: +0.92 eV (+0.33 to +1.74)
  Quasiparticle weight Z: 0.79–0.95 (1: a particle that keeps its whole weight; 0.7–0.8 is usual)
  Gap on the grid: 4.70 eV (DFT) → 6.31 eV (GW), K → Γ
  Lowest direct transition: 4.70 → 7.19 eV, at K
```

GW opens the direct gap at K by **2.5 eV**, from 4.70 to **7.19 eV**,
against silicon's 0.5 eV: a single layer screens weakly, so the
correction is large.

The gap on the grid, though, is now **6.31 eV, from K to Γ**. The
corrections differ from one k-point to another, and most of all for the
vacuum state: the bottom conduction band moves up by 1.48 eV at K but by
only 0.58 eV at Γ (the lowest of band 5's range above). So in GW the
vacuum state at Γ ends up 0.88 eV below K's conduction band. It does not
change the absorption, which starts at K, but it is a warning: this
state's energy depends on the vacuum and on the GW's settings, and part 6
follows it.
<!-- TO CHECK with the experts: is a much smaller GW correction for the
nearly free electron state at Γ expected, or a sign that the vacuum or the
GW's bands (200 here) are not converged for it? Published monolayer hBN
G₀W₀ gaps, direct at K and K → Γ, to compare. -->

### The bright exciton

**Results** on `k15x15x1-05-bse`:

```text
BSE at Q = 0, bands 3–6, on the GW's energies
  900 excitons (one per transition: 2 valence × 2 conduction bands × 225 k-points), at 587 energies (degenerate ones together, within 0.2 meV): 4 bright, 583 weak or dark (under 5% of the strongest)
  Lowest exciton: 5.29 eV, bright
  Binding energy: 1.91 eV, the lowest exciton below the lowest direct transition (7.19 eV)
  Absorption peaks, with their heights relative to the highest (the spectrum rebuilt from the excitons, 0.1 eV broadening):
    5.29 eV (1.00), 6.17 eV (0.33), 6.57 eV (0.11), 13.82 eV (0.05), 14.61 eV (0.05), 15.35 eV (0.09)
```

How to read it:

- **The lowest exciton is bright, and comes as a pair** with the same
  energy: the two valleys, K and K', give two equivalent excitons. The
  Results window's **Excitons** tab shows the pair as one energy, 5.29
  eV, with 2 excitons: in our run they are 0.11 meV apart, within the 0.2
  meV the window counts as one energy.
- **Its binding energy** is **1.91 eV**: 5.29 eV against the GW's direct
  gap of 7.19 eV. The electron and the hole stay a few ångströms apart,
  held by an attraction the single layer barely screens. Silicon's lowest
  exciton was bound by a few meV.
- **The spectrum** has one dominant peak, this exciton. The next bright
  pair, at 6.17 eV, absorbs a third as much; the continuum of free
  electron–hole pairs starts only near the GW gap, 1.9 eV above the first
  peak.
<!-- TO CHECK with the experts: is the 6.17 eV pair the next exciton of
the same series (2s-like), as in published hBN work? -->

**Spectra** draws it; **Visual Excitons** (after **Get results ▾ › For
Visual Excitons**) shows the exciton in the Brillouin zone. It opens on
the layer's path, Γ M K Γ, in the plane of the layer. The lowest exciton's
weight is largest at K and K′: the electron and the hole come from the
bands' edges there, where the gap is smallest.

## 6. Convergence

As for silicon ([its part 6](1-silicon.md#6-convergence)): one setting at
a time, the tolerance 0.05 eV for gaps and exciton energies, 0.1 eV for
peaks; studies for the GW's and the BSE's own settings, new chains for
what changes the SAVE. A layer adds one setting, the vacuum, and makes
the k-grid matter more.

### The vacuum: new chains, one per height

The cell's height changes the structure, so each height is a chain of its
own, from the scf up. For each height, 15, 25 and 30 Å:

1. **Add ▾ › QE chain to excitons…**; in **1. scf**, **From a step…** and
   `k15x15x1-01-scf`, then **Edit the scf input…**.
2. In the pw.x editor's **Structure** tab, **Lengths**: set **c** to the
   height, and press Enter. For a layer, c is the cell's height: only the
   vacuum changes, the layer stays where it was, in the middle, and the
   line below says how much vacuum there is now. **OK**.
3. **Tag** `v15` (`v25`, `v30`); the rest as the first chain, but untick
   **3. Band structure**. The band window, 3–6, is the one part 4 kept.

On the command line, the same structure written to a file of its own:
`vwf structure ../hBN.vasp --c 15 -o ../hBN-15.vasp` (see part 8).

<!-- TO FILL: the four heights' numbers. -->

| Height | DFT direct gap at K | GW direct gap at K | Lowest exciton | The vacuum state at Γ (DFT) |
|---|---|---|---|---|
| 15 Å | | | | |
| 20 Å (`k15x15x1`) | | | | |
| 25 Å | | | | |
| 30 Å | | | | |

What to look for: with the cutoff, what happens at K (the gap, the
exciton) should barely move with the height; the vacuum state at Γ goes
on falling as the vacuum grows. The height to keep is the first where K's
numbers agree with the next within the tolerances, whatever Γ's state
does: it plays no part in the absorption near the exciton.

### The GW's settings

Studies on `k15x15x1-04-gw`, one after another, each value set in the
step before the next ([how](1-silicon.md#running-a-study)):

| Order | Variable | Values to try |
|---|---|---|
| 1 | `EXXRLvcs` | 10, 20, 40, 80 Ry |
| 2 | `NGsBlkXp` | from the chain's value up: e.g. 4, 6, 8, 10 Ry |
| 3 | `BndsRnXp` | 50, 100, 150, 200 |
| 4 | `GbndRnge` | 50, 100, 150, 200 |

Read them with the GW's direct gap at K (`gw-direct`), not the gap on the
grid, which goes to Γ's vacuum state. `NGsBlkXp` cannot go below what
RIM-W needs: the checks refuse a value too small, and say which.

<!-- TO FILL: the four studies. -->

### The k-grid: new chains

As for silicon: chains on 12 × 12 × 1, 18 × 18 × 1, 24 × 24 × 1 and
30 × 30 × 1 (multiples of 3: K on every one), with a scissor fitted to the
converged GW, and the band window of part 4. With few bands in the window,
even 30 × 30 × 1 makes a small BSE: the full solver will do.

<!-- TO FILL: the four grids, in Spectra; the exciton's binding against the
grid. -->

A layer's exciton is small in real space, so spread wide in k-space: the
grid converges it faster than silicon's. But RIM-W samples the screening
near q = 0 differently on each grid: both together are what this
comparison checks.

### RIM-W in the BSE, or not

The program puts RIM-W in a layer's BSE as in its GW, so that both treat
the screened interaction alike. On the first test it raised the exciton by
0.30 eV (from 5.25 to 5.55 eV, 15 × 15 × 1). Whether that difference
shrinks as the grid grows is open (for the experts too,
[expert-questions.md](../expert-questions.md)): on the grid kept, one
more chain with **RIM-W in a layer's BSE kernel** unticked tells.

<!-- TO FILL: with and without, on the grid kept. -->

### The BSE's settings

Studies on the BSE step of the grid kept: `BSENGexx`, `NGsBlkXs` (from
RIM-W's minimum up), and `BSEBands` (the window of part 4, and one wider,
whole sets kept).

<!-- TO FILL: the three studies. -->

## 7. Against experiment

<!-- TO FILL: the converged numbers. -->

| | DFT (PBE) | GW | BSE | Other calculations | Experiment |
|---|---|---|---|---|---|
| Direct gap at K | | | | about 7.2–7.8 eV | |
| Lowest exciton | | | | about 5.3–5.7 eV | about 6.1 eV (on a substrate) |
| Its binding | | | | about 2 eV | |

## 8. All the commands

```bash
vwf project new hBN-tutorial --cluster Lynx
cd hBN-tutorial
vwf pseudos get --from ../hBN.vasp
vwf structure ../hBN.vasp --input --prefix hbn > scf.in
vwf project add-qe-chain scf.in --nscf-grid 15 15 1 --nscf-nbnd 200 --bands-nbnd 12 \
    --gw --bse gw --partition magma --tasks-per-node 8 --mem 16G --time 1:00:00 \
    --yambo-tasks-per-node 1 --yambo-cpus-per-task 24
vwf project check --on-cluster
vwf project submit k15x15x1-01-scf k15x15x1-02-nscf k15x15x1-03-p2y
vwf project watch
vwf project get k15x15x1-03-p2y
vwf project bands --fit
vwf project submit
vwf project watch
vwf project get
vwf project results

# Part 6, the vacuum: a chain per height
for h in 15 25 30; do
    vwf structure ../hBN.vasp --c $h --input --prefix hbn > scf-v$h.in
    vwf project add-qe-chain scf-v$h.in --tag v$h --nscf-grid 15 15 1 --nscf-nbnd 200 --no-bands \
        --gw --bse gw --partition magma --tasks-per-node 8 --mem 16G --time 1:00:00 \
        --yambo-tasks-per-node 1 --yambo-cpus-per-task 24
done
```

Next: [the MoS₂ monolayer](README.md), spin–orbit coupling and its A and B
excitons (to come).
