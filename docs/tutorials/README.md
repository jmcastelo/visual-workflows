# Tutorials

[← Documentation](../../README.md#documentation)

Each tutorial takes one material from its crystal structure to its excitons,
explaining the physics where each step needs it. Each step shows how to do it
in the window first, then the same with `vwf` on the command line. The
numbers given are the ones we got; yours should agree with them closely.

1. [Silicon](1-silicon.md): a bulk semiconductor. The whole path: DFT, GW,
   BSE, convergence studies and the excitons' dispersion. Complete, from
   its own run; under review.
2. [hBN monolayer](2-hbn.md): a layer in vacuum, with the Coulomb cutoff
   and RIM-W, and a strongly bound exciton. A draft, to be followed.
3. MoS₂ monolayer (to come): spin–orbit coupling and its A and B excitons.

Do them in order: each one builds on the one before it.

## Before you start

- **The program installed** ([Installation](../installation.md)).
- **A cluster profile** that connects, with the partitions found by
  **Discover**, and the `qe` and `yambo` modules chosen and passing **Check
  modules** ([Clusters](../clusters.md)). The tutorials use Lynx's `magma`
  partition; on another cluster, use your own partition and memory and keep
  the rest.
- **Little compute time:** silicon's first part computes in 2 minutes on
  Lynx, its convergence studies in about an hour and a half (an hour with
  the fast BSE solver for the k-grids), its dispersion in under a minute.
  The jobs are small (one node, 16 GB); waiting in the queue, which
  depends on the cluster's load, can take longer than the computing.

The physics explanations are written for newcomers to QE and Yambo, and are
being reviewed by experts. Each block ends with where to read more.

## On Lynx: yambo on one MPI task, 24 threads

On Lynx, yambo on several MPI tasks spends minutes waiting on file locks
of the NFS home ([Troubleshooting](../troubleshooting.md#yambo-on-several-mpi-tasks-is-slow-on-lynx)).
The tutorials therefore give their GW and BSE steps 1 MPI task with OpenMP
threads. On a cluster with a parallel filesystem, MPI tasks are fine.

How many threads: a resources study of silicon's converged GW (`vwf project
add-study k6-04-gw threads 8 16 24 48`) ran in 11 min 45 s, 7 min 48 s,
4 min 18 s and 3 min 45 s. **24 threads**, one of a magma node's two
sockets, is the sweet spot: 48 is only 13 % faster for twice the cores,
which are better left to other jobs. The tutorials were run on 16; 24 is
what to choose now. (The copies ran on two nodes, two at a time: a cleaner
measurement would pin them to one node and run them one by one.)

For a BSE on a dense grid made only to check the k-grid, the **fast
solver** (Haydock's spectrum and SLEPc's lowest excitons) took 4 minutes
where the full diagonalisation took 28, with the same results
([Projects](../projects.md#the-bses-solver-full-or-fast)).

Whether MPI pays, tested on silicon's converged GW on one node (novas03,
the only one with a disk of its own for node scratch), 24 cores shared out
as tasks × threads (`vwf project add-study k6-04-gw layout 1x24 4x6 24x1`):

| Layout | Node scratch | yambo's time |
|---|---|---|
| 1 task × 24 threads | yes | 7 min 21 s |
| 4 tasks × 6 threads | yes | 4 min 17 s |
| 24 tasks × 1 thread | yes | 3 min 47 s |
| 24 tasks × 1 thread | no (the NFS home) | 4 min 10 s |

The results are the same in all four (gap 1.26 eV, direct 3.19 eV). **For
a GW, MPI tasks pay on Lynx, node scratch or not**: 24 tasks took about
half the time of 24 threads. On the NFS home the screening's database waited
once on a lock, 30 s (yambo's report: `io_X` 30.6 s against 1.5 s on the
node's disk), which a GW of minutes hardly feels. (On compute05, 24
threads took 4 min 18 s, against 7 min 21 s on novas03: compare layouts on
one node only.)

A BSE is another matter. The same test on the fast-solver BSE of 12×12×12
(`k12b-04-bse`), on novas03:

| Layout | Node scratch | The NFS home |
|---|---|---|
| 1 task × 24 threads | 5 min 18 s | (one task: no locks) |
| 4 tasks × 6 threads | **2 min 45 s** | 6 min 44 s |
| 24 tasks × 1 thread | 2 min 55 s | 21 min 09 s |

The results are the same in all five (the lowest exciton 3.14 eV, the
peaks to the hundredth). SLEPc gains from MPI tasks (4 min on 1 task, 36 s
on 24), not from threads; the kernel does the opposite, and is written in
about 1,700 pieces per task. On the NFS home every one of those writes can
wait on a lock, and the tasks wait for each other: the kernel took 19 min
on 24 tasks against 1 min 30 s on the node's disk. **So, for a BSE on
Lynx: 4 tasks × 6 threads with node scratch (novas03), else 1 task with
threads.**
