# Decisions and questions for the QE and Yambo experts

As of 2026-11-24.

Visual Workflows builds and runs the whole chain from a structure to
excitons (pw.x scf → nscf → p2y → GW → BSE) on a cluster, and opens the
result in Visual Excitons. The physics choices it makes were decided by its
developers from standard practice (Yambo's tutorials, the GW and BSE
literature), each with its reason below. Please correct any you disagree
with: a correction is quicker than a decision from scratch. A few questions
stay open at the end.

The [design](design.md) (Phase 5) tracks how each decision is built.

## The silicon test

We ran bulk Si through the chain on Lynx. It ran end to end, and we read the
results as right for an unconverged test.

Setup: PBE (PseudoDojo standard, norm-conserving), ecutwfc 36 Ry, ecutrho
144 Ry, a = 10.26 bohr; scf and nscf on an unshifted 6×6×6 grid (16
irreducible k-points), the nscf with 24 bands; yambo 5.2.4; GW with a
plasmon pole and a BSE on bands 3–6.

| Quantity | This run | Measured |
| --- | --- | --- |
| Indirect gap on the grid, DFT → GW | 0.70 → 0.97 eV | 1.17 eV |
| GW shift, valence bands 3–4 | +0.04 to +0.08 eV | |
| GW shift, conduction bands 5–6 | +0.62 to +0.68 eV | |
| Lowest direct transition, DFT → GW (Γ) | 2.55 → 3.03 eV | |
| Lowest exciton | 2.92 eV (a dark group) | |
| E₁ peak | 3.12 eV, the stronger | ≈ 3.4 eV |
| E₂ peak | 3.90 eV, 0.89 of E₁ | ≈ 4.25 eV, the stronger |

Our reading: the GW gap, short by about 0.2 eV, shifts every exciton down;
the 6×6×6 grid overbinds (about 0.1 eV, against silicon's 15 meV) and gets
the peaks' heights wrong; with only 4 BSE bands nothing above about 4.5 eV
means anything. The peak heights are rebuilt from yambo's residuals with
0.1 eV Lorentzians, not taken from yambo's own spectrum. The window 3–6 also
splits degenerate states at Γ (band 2 with 3–4 at the valence top, band 7
with 5–6 at 2.55 eV): see decision 2.

## The hBN monolayer test

Then a monolayer of hBN (a = 2.504 Å, 20 Å of cell along z; PBE,
PseudoDojo, the normal cutoff hint): scf and nscf on an unshifted 15×15×1
grid (27 irreducible k-points), 24 bands; GW and BSE on bands 3–6 with the
slab cutoff (decision 6), RIM-W in the GW (screening 3.8 Ry, raised so
RIM-W's G-vectors fit), none in the BSE (static screening 3 Ry, BSENGexx
10 Ry).

| Quantity | This run | Literature (G₀W₀ + BSE, converged) |
| --- | --- | --- |
| DFT gap | 4.70 eV, K → Γ; direct at K 4.71 eV | about 4.6–4.7 eV at K |
| GW direct gap at K | 7.46 eV | about 7.2–7.8 eV |
| GW gap, K → Γ | 6.00 eV | depends on the vacuum (see below) |
| Lowest exciton | 5.25 eV, bright, a degenerate pair | about 5.3–5.7 eV |
| Its binding | 2.21 eV | about 2 eV |
| Next bright pair | 6.15 eV, a third as strong | |

Our reading: the right physics, unconverged. The first exciton is the
doubly degenerate bright pair it should be, bound by about 2 eV, a hundred
times silicon's. Γ's lowest conduction state is a nearly free electron
state spread into the vacuum: its energy drops as the vacuum grows, which
makes the gap K → Γ and puts it lower than at K; it is not converged at
20 Å and 24 bands. Peaks above about 8 eV mean nothing with 4 BSE bands.
The literature ranges are from memory of published G₀W₀ + BSE studies, not
checked against a specific paper.

The BSE's screening and RIM-W, from the same GW (15×15, bands 3–6):

| Lowest bright exciton | `NGsBlkXs` 3.8 Ry | 5 Ry |
| --- | --- | --- |
| Without RIM-W | 5.246 eV | 5.244 eV |
| With RIM-W in the BSE | 5.547 eV | 5.546 eV |

The screening is converged (2 meV); RIM-W raises the exciton by 0.30 eV,
its binding from 2.21 to 1.91 eV. Both fall in the literature's range. We
read the change as the coarse grid's sampling of the screened interaction
near q = 0, which RIM-W averages, and made RIM-W the BSE's default too
(decision 6); a k-grid study (15, 21, 27) with and without it would say
which converges faster.

The tutorial's run (2026-12-09), the same grid and 20 Å of cell, but
MC2D's relaxed layer (a = 2.509 Å, against the measured 2.504 Å of the
first test), with the chain's defaults: 200 bands in the nscf, the GW's screening and its
self-energy (`BndsRnXp`, `GbndRnge`), screening 3.7 Ry, RIM-W in the GW
and the BSE.

| Quantity | First test (24 bands) | Tutorial (200 bands) |
| --- | --- | --- |
| DFT gap | 4.70 eV, K → Γ; at K 4.71 eV | 4.70 eV at K; Γ's vacuum state 15 meV above |
| GW direct gap at K | 7.46 eV | 7.19 eV |
| GW gap, K → Γ | 6.00 eV | 6.31 eV |
| Lowest exciton (RIM-W) | 5.55 eV | 5.29 eV, a bright pair 0.11 meV apart |
| Its binding | 1.91 eV | 1.91 eV |
| Next bright pair | | 6.17 eV, a third as strong |

The direct gap and the exciton both moved down by 0.27 eV, the binding not
at all; more bands is the main difference between the runs we know of (a 0.2 %
larger lattice constant is the other).
The GW correction to the bottom conduction band is +1.48 eV at K but only
+0.58 eV at Γ's vacuum state, which ends up 0.88 eV below K's.

## Decisions

| # | Decision | Reason |
| --- | --- | --- |
| 1 | With spin–orbit (spinor bands), the default band window counts twice the bands: 4 below and 4 above the gap. | A spinor band holds one electron, not two: the same states take twice the band numbers. |
| 2 | The default window (2 below, 2 above) grows to whole degenerate sets at the gap's edges: at the k-points of the valence top, the conduction bottom and the lowest direct transition, every band level with the top valence band and with the bottom conduction band. Done once the SAVE exists (`vwf project bands --fit`), as the chain makes its inputs before. Degeneracies away from the gap are listed, not followed. | A window keeping part of a degenerate set breaks the crystal's symmetry in the BSE (spurious splittings). Si: 3–6 becomes 2–7. Measured on Lynx (BSEBands 3:6, 2:7, 2:8): energies within 7 meV and the spectrum unchanged, but with 3:6 the lowest excitons form a group of four spread over 7 meV, which Si's symmetry forbids; with 2:7, clean groups of three and two. |
| 3 | GW: one-shot G₀W₀, Godby–Needs plasmon pole (PPAPntXp 27.21 eV, yambo's), Newton solver. | The standard first GW for sp semiconductors and insulators (Yambo's tutorials). Known to fall short with localised d electrons (ZnO, transition-metal oxides): multipole (MPA) or full frequency, and evGW, are planned as options. |
| 4 | BSE: its own static screening, SEX kernel (exchange and screened direct term), Tamm–Dancoff, full diagonalisation with eigenvectors kept. | Standard for semiconductors. Diagonalisation gives each exciton's wave function, which Visual Excitons needs (Haydock gives only the spectrum). Tamm–Dancoff can shift strongly bound excitons in small or 2D systems slightly. |
| 5 | Above about 20 000 transitions, the program warns and suggests SLEPc (lowest excitons, with eigenvectors), without switching by itself. | Diagonalisation's cost grows as the size cubed and its memory as the size squared. |
| 6 | For 2D materials (vacuum found along an axis): `rim_cut` with `CUTGeo = "slab <axis>"`, `RandQpts = 1000000`, `RandGvec = 100`, with a note that they are to converge. The axis is cartesian, as Yambo's slab cutoff is: a layer tilted in its cell gets no cutoff, with a note to turn it. The GW and the BSE also get RIM-W (`rim_w`, `RandGvecW = 15 RL`, yambo 5.2 and later), the screening raised to the G-vectors it reaches. The field (`LongDrX*`, `BLongDir`) lies in the layer's plane. | Without a cutoff a layer's electrons and holes feel its copies across the vacuum. The values are those of Yambo's 2D tutorials (hBN, MoS₂). With the cutoff alone a coarse k-grid misses the screening near q = 0: Yambo's MoS₂ GW tutorial gives 4.12 eV with it, 2.81 eV with RIM-W (2.48 eV without any cutoff). The tutorials' BSEs do not use RIM-W, though yambo supports it in the kernel; on our hBN run it raised the first exciton by 0.30 eV (below), and we keep the same screened interaction treated alike in GW and BSE. A k-grid study with and without it is still to run. |
| 7 | Convergence: GW in Yambo's tutorials' order (exchange cutoff; screening cutoff and its bands together; self-energy bands), the BSE's k-grid first, then BSENGexx and its bands. Tolerances: 0.05 eV on gaps and exciton energies, 0.1 eV on peak positions. | Common targets; studies of two variables together (screening cutoff with its bands) are planned. On Si (6×6×6), the BSE's screening cutoff (NGsBlkXs 1–5 Ry) moved the lowest bright exciton by 5 meV: converged from 1 Ry. |
| 8 | A scissor can be taken from a GW: the shift and stretching fitted to its `ndb.QP`, on the BSE's bands, with the fit's errors and the gaps it gives against the GW's. | The scissor stands in for GW; its sensible value is the GW's own correction (the fit yambo makes for bands a QP database lacks). On Si (bands 2–7): 0.464 eV, errors 0.06 eV typical; the lowest direct transition within 0.06 eV of GW's, the indirect gap 0.2 eV above it. |
| 9 | The Bruneval–Gonze terminator is offered (`GTermKind`), off by default until a study of the self-energy bands shows what it saves on Si. | It lets GW converge with far fewer empty bands, at little risk. |
| 10 | DFT defaults kept: PseudoDojo standard tables (semicore states included for most elements), the "normal" cutoff hint, ecutrho 4 × ecutwfc, the nscf with 4 × the occupied bands (at least 20 more) on the scf's grid, unshifted. | Adequate starting points; the cutoff matters less for GW than the bands and the screening. |
| 11 | The BSE at every Q (exciton dispersion) is offered, off by default. | Not needed for absorption, but Visual Excitons shows dispersions; it costs about nk_ibz BSEs. On Si (6×6×6, bands 2–7, 16 Q-points): the lowest exciton at Q13, 0.86 eV, 0.11 eV below the GW's indirect gap (Γ → k13, 0.97 eV) and 2.05 eV below the lowest at Q = 0, the same 0.11 eV overbinding as at Q = 0. |
| 12 | No ypp inputs. | Visual Excitons shows the excitons' amplitudes from the databases. |
| 13 | Not supported yet: spin-polarised systems (nspin = 2) and metals. | Rare for excitons; added when someone needs them. |
| 14 | The next test after Si: a 2D material (hBN or MoS₂), with decision 6. | A monolayer tests the cutoff. Yambo's tutorials give reference values for monolayer MoS₂ (GW gaps with and without the cutoff; the BSE's A and B excitons at 2.03 and 2.18 eV on an 18×18 grid), but for hBN only in bulk. |
| 15 | Excitons within 0.2 meV of a set's lowest count as one degenerate set (a setting: the Results window's "Degenerate excitons: within", `vwf project results --degenerate MEV`): counted once, their strengths summed, bright when the sum is at least 5 % of the strongest set's. | How a degenerate set's strength is shared among its excitons is arbitrary (SLEPc gave 10, 7 and 8 bright excitons for one spectrum), their sum is not. Si on Lynx (yambo in single precision): a set's excitons lie 0.01–0.06 meV apart, distinct sets 0.32 meV and more on 12×12×12 (a dark set of three 0.35 meV below a bright one); 0.01 meV split the sets (1944 excitons at 1365 energies on 6×6×6), 1 meV would join that dark and bright pair. On 6×6×6 the two are only 0.044 meV apart: no tolerance tells them apart there. A heuristic, hence a setting. |

## Open questions

- [ ] Does our reading of the silicon test hold, or does anything point to a
  wrong setup rather than poor convergence?
- [ ] Which materials does your group study? If d-electron materials
  (transition-metal oxides, ZnO, perovskites) are among them, the multipole
  (MPA) or full-frequency GW option comes next (decision 3).
- [ ] Is the exciton dispersion (decision 11) something your group would
  use?
- [ ] For your systems, what accuracy do your papers need: would "converged
  enough" presets per kind of system (bulk semiconductor, 2D layer) help, and
  with which values?
- [ ] Any decision above you would change?
- [ ] The tutorials' physics blocks ([silicon](tutorials/1-silicon.md)):
  are the explanations right, and at the right level for a newcomer?
- [ ] The chain's defaults for a first GW and BSE: the nscf's bands (4 ×
  the occupied, at least 20 more: 24 for silicon, too few for a GW band
  study, so the tutorial asks for 100) and the band window (2 below and 2
  above the gap, which splits silicon's degenerate sets at Γ, so the
  tutorial uses bands 2–7). Better defaults?
- [ ] The silicon tutorial's convergence ([part 6](tutorials/1-silicon.md#6-convergence)):
  - the screening's size, `NGsBlkXp`, swung on 6×6×6 (GW gap 1.02, 0.97,
    1.09, 1.09, 1.20 eV for 1, 2, 3, 4, 6 Ry: 9, 27, 51, 51, 89 G-vectors),
    and the tutorial now suggests up to 12 Ry. Is that range right for
    silicon, and is such a swing at small sizes what you expect?
  - the BSE's k-grid is studied with a scissor fitted to the 6×6×6 GW, on
    unshifted grids up to 12×12×12. Is the GW on 6×6×6 good enough to fit
    the scissor for the denser grids, and are unshifted grids a fair way to
    show the trend (the literature uses shifted or random grids for Si)?
  - the explanation of the binding on a coarse grid (0.11 eV on 6×6×6,
    0.07 eV on 8×8×8, about 15 meV in experiment): a poorly sampled
    attraction. Right, and is it the whole story?
  - the tutorial's run (scissor BSE, bands 2–7, unshifted grids): binding
    0.092, 0.075, 0.059, 0.047 eV on 6, 8, 10, 12 points per axis. A line
    in 1/n through them heads to 0.004 eV. Is a linear extrapolation in
    1/n fair for this, and is 12×12×12 a reasonable stopping point for a
    tutorial (E₁ and E₂ at 3.20 and 3.98 eV, heights 38 and 48 in Im ε,
    with a spurious peak between them that moves with the grid)?
  - a study's verdict: the first value from which every result is within
    the tolerance of the last one. Is the last value a fair reference, or
    should a study fit the trend (an extrapolation in 1/N for the bands)?
- [ ] The silicon tutorial's results ([part 8](tutorials/1-silicon.md#8-against-experiment)):
  - converged GW (EXXRLvcs 10 Ry, NGsBlkXp 10 Ry, BndsRnXp and GbndRnge
    100, 6×6×6, plasmon pole on PBE): gap on the grid 1.26 eV (Γ → X),
    about 1.12 eV at the true minimum against 1.17 measured; direct gap at
    Γ 3.19 eV against 3.4. Is the 0.2 eV at Γ the known shortfall of
    G₀W₀@PBE for silicon, or a sign of something left unconverged?
  - the final BSE (12×12×12, scissor fitted to that GW, bands 2–7): E₁
    and E₂ at 3.30 and 4.08 eV, heights 38 and 49 in Im ε, against about
    3.4 and 4.25 eV and 35 and 47 measured. Fair to say most of the peaks'
    shift is the GW's direct gap carried over?
  - the studies found each GW setting converged on its own while their
    errors added up to about 0.08 eV; the tutorial then keeps generous
    values (each within about 0.01 eV). Is that the advice you would give,
    or would you converge two settings together (NGsBlkXp with BndsRnXp)?
- [ ] Speed, from the tutorial's runs on Lynx (2026-12-01):
  - yambo on 1 MPI task with 8, 16, 24, 48 threads (the converged GW):
    11:45, 7:48, 4:18, 3:45 min; 24 threads (a socket) recommended. Does
    that match your experience with yambo's OpenMP?
  - the fast BSE solver (`BSSmod = "hs"`, `BSSNEig = 50`, `BEnSteps =
    1001`, Haydock's default threshold) on 12×12×12: 4 min against 28 for
    the full diagonalisation, the same lowest exciton and peaks within
    0.02 eV. Are these settings sound defaults for k-grid checks, and is
    50 excitons a reasonable default for other materials (layers with
    dark excitons below the first bright one)?
  - structures from databases (`vwf find-structure`, the pw.x editor's
    From a database…): computed ones were relaxed with each database's
    functional (MC2D's hBN: a = 2.509 Å, measured 2.504 Å). For GW and BSE,
    should a project start from the measured lattice constant, from one
    relaxed with its own functional and pseudopotentials (a vc-relax
    first), or from a database's, and should the program say which?
  - degenerate excitons (decision 15): is there a better way than an
    energy tolerance to tell a degenerate set from distinct levels close
    together (the crystal's symmetry, e.g. the irreducible representation
    of each exciton, or yambo in double precision), and is 0.2 meV a
    sensible default beyond silicon?
  - MPI against OpenMP, the converged GW on one node (2026-12-03), 24
    cores: 1 task × 24 threads 7:21, 4 × 6 4:17, 24 × 1 3:47 min (yambo's
    databases on the node's disk), 24 × 1 4:10 on the NFS home (one 30 s
    lock wait). Is MPI usually this much faster than OpenMP for yambo's
    GW (the self-energy), and is 4 × 6 or 24 × 1 the better default when
    memory allows?
  - The same for the fast BSE on 12×12×12 (2026-12-04), with node scratch:
    1 × 24 5:18, 4 × 6 2:45, 24 × 1 2:55 min, the same results. SLEPc
    went from 4:03 to 36 s with MPI tasks; the kernel from 38 s (1 task)
    to 51 s (4) and 1:30 (24), its writes from 1.6 s to 38 s even on the
    node's disk. Is a kernel slower on more tasks expected (the `BS_CPU`
    roles yambo chose: `2.2` and `4.6` over `eh.k`), or would other roles
    help? And is 4 tasks × 6 threads a sound default for a BSE?
- [ ] hBN's nearly free electron state at Γ (the tutorial's run, above):
  its GW correction is +0.58 eV against +1.48 eV for the conduction band
  at K, making the GW gap K → Γ 6.31 eV against 7.19 eV direct at K. Is a
  much smaller correction expected for a state spread into the vacuum, or
  a sign that the vacuum or the GW's bands are not converged for it? And
  is the 6.17 eV bright pair the next exciton of the same series
  (2s-like)?
- [ ] RIM for a bulk crystal's GW. Tested on silicon (2026-12-03, the
  converged GW): the GW correction to the gap +0.55 eV on 6×6×6 and on
  8×8×8 without RIM, +0.57 and +0.56 eV with it (`rim_cut`, `RandQpts =
  1000000`, `RandGvec = 100 RL`); the direct gap at Γ 3.19 against
  3.21–3.22 eV; each band's correction moved by about −0.15 eV with RIM,
  all alike. So the GW is converged in its grid, and RIM changes little
  here. Kept off by default for bulk: would you make it the default, for
  materials converging more slowly with the k-grid?

