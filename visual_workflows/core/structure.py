"""Crystal structures for pw.x inputs: read from files (ASE), their symmetry
(spglib), and written as pw.x cards.

New structures are written with ibrav = 0, their exact cell in
CELL_PARAMETERS (Å) and positions in crystal coordinates, as ASE does: pw.x
finds the same symmetry as with an ibrav (it looks for the operations of the
cell it is given), without re-expressing the positions in QE's own choice of
cell vectors. Cells read from experiment carry noise that hides symmetry:
`primitive()` gives spglib's primitive, idealised cell. The Bravais lattice
is named as the YamboPy fork names it (lattice_data_for_cell: the
Setyawan–Curtarolo variants), as the Brillouin-zone paths are.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

# spglib wants absolute tolerances; these are relative to the longest cell vector
DEFAULT_SYMPREC = 1e-5


def element(label: str) -> str:
    """The element of a species label (Fe, Fe1, Fe_up, W2 -> Fe, Fe, Fe, W)."""
    from ase.data import chemical_symbols
    import re
    letters = re.match(r"[A-Za-z]+", label)
    if letters:
        word = letters.group()
        for candidate in (word[:2].capitalize(), word[:1].upper()):
            if candidate in chemical_symbols[1:]:
                return candidate
    raise StructureError(f"species {label!r}: no element in its name")


def _shells(energies: np.ndarray) -> np.ndarray:
    """Sorted |G|² with each shell's vectors given one value: lengths equal to
    1e-5 bohr⁻¹ make a shell, as yambo's G_shells_finder.F groups them."""
    g = np.sqrt(energies)
    first = np.concatenate([[True], np.diff(g) > 1e-5])
    return energies[np.flatnonzero(first)[np.cumsum(first) - 1]]


class StructureError(ValueError):
    """A file that is not a structure ASE can read, or a structure without a cell."""


@dataclass
class Symmetry:
    """What spglib finds in a structure (in its own cell)."""
    number: int                      # space group, 1-230
    international: str               # e.g. "Fd-3m"
    point_group: str                 # e.g. "m-3m"
    operations: int                  # in the cell given (pw.x's count, without fractional ones dropped)
    fractional: int                  # of those, with a fractional translation
    lattice: str = ""                # Bravais lattice, e.g. "FCC", "HEX" ("" when not covered)

    @property
    def symmorphic(self) -> bool:
        """No operation needs a fractional translation (in this cell): p2y takes it as it is."""
        return self.fractional == 0


# Lattices with an ibrav (spglib's holohedry, from a one-atom crystal on the
# cell -> QE's ibrav), as the YamboPy fork's lattice_data_for_cell; monoclinic
# and triclinic ones are not there yet
_HOLOHEDRY_TO_IBRAV = {221: 1, 225: 2, 229: 3, 191: 4, 166: 5, 123: 6, 139: 7, 47: 8, 65: 9, 69: 10,
                       71: 11}
_SETTINGS = {1: (1,), 2: (2,), 3: (3, -3), 4: (4,), 5: (5, -5), 6: (6,), 7: (7,), 8: (8,),
             9: (9, -9), 10: (10,), 11: (11,)}


@dataclass
class QeLattice:
    """A cell as pw.x builds it from an ibrav: ibrav and celldm (bohr, ratios,
    cosines; QE's meaning for each ibrav)."""
    ibrav: int
    celldm: list                     # celldm(1)..: only those the ibrav uses, the rest 0

    def cell(self) -> np.ndarray:
        """The cell pw.x builds (rows, Å)."""
        from ..yambopy_ext.qepy.lattice import BOHR_ANGSTROM, latgen
        return np.array(latgen(self.ibrav, list(self.celldm))) * BOHR_ANGSTROM


@dataclass
class Structure:
    cell: np.ndarray                 # lattice vectors as rows, Å
    symbols: list[str]
    positions: np.ndarray            # fractional (crystal) coordinates
    name: str = ""
    periodic: tuple = field(default=(True, True, True))
    # Species labels where they differ from the elements (Fe1, Fe2: two kinds of
    # Fe, as pw.x's ATOMIC_SPECIES has them): symmetry tells kinds apart
    labels: list = field(default_factory=list)

    # -- reading ------------------------------------------------------------------------

    @classmethod
    def read(cls, path, format: str | None = None) -> "Structure":
        """A structure from a file ASE reads (CIF, POSCAR, XYZ with a cell, a pw.x
        input or output...), the last image if there are several."""
        import ase.io
        path = Path(path)
        try:
            atoms = ase.io.read(path, format=format, index=-1)
        except Exception as e:
            raise StructureError(f"{path.name}: not a structure ASE can read ({e})") from None
        return cls.from_atoms(atoms, name=path.stem)

    @classmethod
    def from_pw_input(cls, text: str, name: str = "") -> "Structure":
        """The structure of a pw.x input, as pw.x builds it: any ibrav, celldm or
        A, B, C, positions in any units (QE's latgen, ported: ASE reads only
        ibrav = 0)."""
        from ..yambopy_ext.qepy.pw_input import PwInputError, read_pw_input
        try:
            pw = read_pw_input(text)
        except PwInputError as e:
            raise StructureError(f"the pw.x input's structure cannot be read ({e})") from None
        return cls.from_pw(pw, name)

    @classmethod
    def from_pw(cls, pw, name: str = "") -> "Structure":
        """The structure of a pw.x input already read (a PwInput)."""
        from ..yambopy_ext.qepy.lattice import BOHR_ANGSTROM, LatticeError, pw_cell, pw_positions
        from ..yambopy_ext.qepy.pw_input import PwInputError
        try:
            cell, _ = pw_cell(pw)
            labels, cartesian = pw_positions(pw)
        except (PwInputError, LatticeError, ValueError, IndexError) as e:
            raise StructureError(f"the pw.x input's structure cannot be read ({e})") from None
        cell = np.array(cell) * BOHR_ANGSTROM
        positions = np.array(cartesian) * BOHR_ANGSTROM @ np.linalg.inv(cell)
        symbols = [element(label) for label in labels]
        return cls(cell, symbols, positions % 1.0, name,
                   labels=list(labels) if labels != symbols else [])

    @classmethod
    def from_atoms(cls, atoms, name: str = "") -> "Structure":
        if not np.any(atoms.cell.array):
            raise StructureError("the structure has no cell (a molecule?): give it a box first")
        return cls(np.array(atoms.cell.array, dtype=float), list(atoms.get_chemical_symbols()),
                   np.array(atoms.get_scaled_positions(wrap=True), dtype=float), name,
                   tuple(bool(x) for x in atoms.pbc))

    def to_atoms(self):
        from ase import Atoms
        return Atoms(symbols=self.symbols, scaled_positions=self.positions, cell=self.cell,
                     pbc=True)

    # -- what it is ---------------------------------------------------------------------

    @property
    def species(self) -> list[str]:
        """Each element once, in order of appearance (ATOMIC_SPECIES)."""
        return list(dict.fromkeys(self.symbols))

    @property
    def formula(self) -> str:
        return self.to_atoms().get_chemical_formula(mode="hill")

    @property
    def volume(self) -> float:
        return float(abs(np.linalg.det(self.cell)))

    def vacuum_axes(self, min_gap: float = 7.0) -> tuple:
        """Along each cell vector, whether the atoms leave a gap of at least
        `min_gap` Å (measured across the layers): vacuum, as around a 2D
        material or a slab, even when the file says the cell is periodic."""
        normals = np.linalg.inv(self.cell).T          # rows: b_i / 2π
        found = []
        for i in range(3):
            spacing = 1.0 / np.linalg.norm(normals[i])  # distance between the planes of a_i's ends
            x = np.sort(self.positions[:, i] % 1.0)
            gaps = np.diff(np.concatenate([x, [x[0] + 1.0]]))
            found.append(bool(gaps.max() * spacing >= min_gap))
        return tuple(found)

    def slab_direction(self) -> tuple[str | None, str]:
        """For a layer (vacuum along one cell vector): the cartesian axis
        ("x", "y", "z") Yambo's slab cutoff takes, and a note. Yambo's
        `cutoff_slab.F` works in cartesian coordinates: the vacuum vector must
        lie along that axis and the other two in the plane across it. (None,
        why) otherwise: tilted, a wire, a molecule, no vacuum."""
        vacuum = [i for i, v in enumerate(self.vacuum_axes()) if v]
        if not vacuum:
            return None, ""
        if len(vacuum) > 1:
            kind = "a wire" if len(vacuum) == 2 else "a molecule"
            return None, (f"vacuum along {len(vacuum)} cell vectors ({kind}): Yambo's cylinder or box "
                          "cutoff (CUTGeo with CUTRadius or CUTBox) is not set; its size is yours to choose")
        i = vacuum[0]
        a = self.cell[i]
        d = int(np.argmax(np.abs(a)))
        # Yambo's own test (check_periodic_directions.F): each vector wholly along the cut
        # direction or wholly across it, to 1e-5 bohr; else it only warns, and cuts wrongly
        from ..yambopy_ext.qepy.lattice import BOHR_ANGSTROM
        tolerance = 1e-5 * BOHR_ANGSTROM
        along = all(abs(a[k]) <= tolerance for k in range(3) if k != d)
        flat = all(abs(self.cell[j][d]) <= tolerance for j in range(3) if j != i)
        if not (along and flat):
            return None, (f"vacuum along {'abc'[i]}, which does not lie along a cartesian axis with the other "
                          "two vectors across it: Yambo's slab cutoff needs that (vwf structure --turn turns "
                          "a layer to QE's standard orientation, its c along z); no cutoff set")
        return "xyz"[d], f"a layer, vacuum along {'abc'[i]} ({'xyz'[d]})"

    # -- changing it ---------------------------------------------------------------------

    @property
    def lengths(self) -> np.ndarray:
        """The cell vectors' lengths, Å."""
        return np.linalg.norm(self.cell, axis=1)

    @property
    def angles(self) -> tuple:
        """α (b, c), β (a, c), γ (a, b), degrees."""
        a = self.cell / self.lengths[:, None]
        return tuple(float(np.degrees(np.arccos(np.clip(a[j] @ a[k], -1, 1)))) for j, k in ((1, 2), (0, 2), (0, 1)))

    def layer_axis(self) -> int | None:
        """The cell vector along the vacuum of a layer (one such vector), else None."""
        vacuum = [i for i, v in enumerate(self.vacuum_axes()) if v]
        return vacuum[0] if len(vacuum) == 1 else None

    def _layer(self, axis: int) -> tuple[float, np.ndarray]:
        """The layer along `axis`: where it starts (a fraction of the vector,
        after the widest gap) and each atom's place in it from there."""
        x = np.sort(self.positions[:, axis] % 1.0)
        gaps = np.diff(np.concatenate([x, [x[0] + 1.0]]))
        start = x[(int(np.argmax(gaps)) + 1) % len(x)]
        return float(start), (self.positions[:, axis] - start) % 1.0

    def layer_thickness(self, axis: int) -> float:
        """From the layer's lowest atom to its highest, across the layer, Å."""
        spacing = 1.0 / np.linalg.norm(np.linalg.inv(self.cell).T[axis])
        return float(self._layer(axis)[1].max() * spacing)

    def vacuum_gap(self, axis: int) -> float:
        """The empty space between a layer and its copy along `axis`, across the layer, Å."""
        spacing = 1.0 / np.linalg.norm(np.linalg.inv(self.cell).T[axis])
        return spacing - self.layer_thickness(axis)

    def with_length(self, axis: int, length: float) -> "Structure":
        """Cell vector `axis` `length` Å long. Vectors as long as it change
        with it (a hexagonal layer's a and b, a cubic crystal's three), so
        the lattice keeps its symmetry, and the atoms keep their crystal
        coordinates: the lattice constant. A layer's vacuum vector is not
        among them (its own length is the height: with_height)."""
        if length <= 0:
            raise StructureError("a cell vector's length must be positive")
        layer = self.layer_axis()
        if axis == layer:
            return self.with_height(length)
        old = self.lengths
        together = [i for i in range(3) if i != layer and abs(old[i] - old[axis]) <= 1e-6 * old[axis]]
        cell = self.cell.copy()
        for i in together:
            cell[i] *= length / old[i]
        return Structure(cell, list(self.symbols), self.positions.copy(), self.name, self.periodic,
                         list(self.labels))

    def with_height(self, height: float, min_vacuum: float = 7.0) -> "Structure":
        """A layer's vacuum vector `height` Å long, the layer as it was: the
        atoms' distances to each other kept, the layer's middle where it was
        in the cell. StructureError if not a layer, or if less than
        `min_vacuum` Å would be left between the layer and its copy (the
        cell would no longer be taken for a layer)."""
        axis = self.layer_axis()
        if axis is None:
            raise StructureError("not a layer: no vacuum along a single cell vector")
        old = float(self.lengths[axis])
        start, inside = self._layer(axis)
        thickness = float(inside.max())
        middle = start + thickness / 2
        cell = self.cell.copy()
        cell[axis] *= height / old
        positions = self.positions.copy()
        positions[:, axis] = (middle + (inside - thickness / 2) * old / height) % 1.0
        new = Structure(cell, list(self.symbols), positions, self.name, self.periodic, list(self.labels))
        gap = new.vacuum_gap(axis)
        if gap < min_vacuum:
            raise StructureError(f"a height of {height:g} Å leaves {gap:.2f} Å of vacuum: under "
                                 f"{min_vacuum:g} Å the cell is no longer taken for a layer")
        return new

    def with_atoms(self, kinds: list[str], positions) -> "Structure":
        """The same cell with these atoms: kinds (B, N, or labels such as Fe1)
        and crystal coordinates. StructureError for an unknown element or
        atoms closer than 0.5 Å."""
        if not kinds:
            raise StructureError("no atoms")
        symbols = []
        for kind in kinds:
            try:
                symbols.append(element(kind))
            except StructureError:
                raise StructureError(f"{kind!r}: no element in its name (a species is named after its "
                                     "element: B, N, Fe1)") from None
        new = Structure(self.cell.copy(), symbols, np.asarray(positions, dtype=float) % 1.0, self.name,
                        self.periodic, list(kinds) if list(kinds) != symbols else [])
        close = new.closest_pair()
        if close is not None and close[2] < 0.5:
            i, j, d = close
            raise StructureError(f"atoms {i + 1} ({kinds[i]}) and {j + 1} ({kinds[j]}) are {d:.2f} Å apart")
        return new

    def closest_pair(self) -> tuple[int, int, float] | None:
        """The two closest atoms (from 0) and their distance, Å, through the
        cell's periodicity; None for a single atom."""
        if len(self.symbols) < 2:
            return None
        d = self.to_atoms().get_all_distances(mic=True)
        d[np.diag_indices_from(d)] = np.inf
        i, j = np.unravel_index(int(np.argmin(d)), d.shape)
        return int(min(i, j)), int(max(i, j)), float(d[i, j])

    def write(self, path, format: str | None = None):
        """Saved through ASE (the format from the file's extension: .vasp,
        .cif, .xyz...; POSCAR and CONTCAR by name)."""
        import ase.io
        path = Path(path)
        if format is None and (path.suffix == ".vasp" or path.name.upper() in ("POSCAR", "CONTCAR")):
            format = "vasp"
        try:
            ase.io.write(path, self.to_atoms(), format=format,
                         **({"direct": True} if format == "vasp" else {}))
        except Exception as e:
            raise StructureError(f"{path.name}: cannot be written ({e})") from None

    def g_shell_energies(self, count: int) -> np.ndarray:
        """|G|² (Ry, bohr⁻²) of the reciprocal lattice's vectors sorted, at
        least the first `count` and every vector of their last shell."""
        from ..yambopy_ext.qepy.lattice import BOHR_ANGSTROM
        cell = np.asarray(self.cell, float) / BOHR_ANGSTROM
        b = 2 * np.pi * np.linalg.inv(cell).T
        volume = abs(np.linalg.det(cell))
        radius = 2.0 * (6 * np.pi ** 2 * count / volume) ** (1 / 3) + float(np.max(np.linalg.norm(b, axis=1)))
        while True:
            # |n_i| <= |G| |a_i| / 2π for every G in the sphere
            n = [int(np.ceil(radius * np.linalg.norm(a) / (2 * np.pi))) for a in cell]
            grid = np.stack(np.meshgrid(*(np.arange(-k, k + 1) for k in n), indexing="ij"), -1).reshape(-1, 3)
            e = np.sort(((grid @ b) ** 2).sum(1))
            e = e[e <= radius ** 2]
            if len(e) > count and e[count - 1] < e[-1] - 1e-3:
                return _shells(e)
            radius *= 1.5

    def rim_w_screening(self, ng: int) -> tuple[int, float] | None:
        """For a layer: the G-vectors RIM-W reaches with its first `ng`
        (RandGvecW), as (count, Ry), the closed shell holding them, which
        the screening must hold or yambo stops ("G_max ... for RIM-W is
        higher than G_max ... of vX", QP_interpolate_W.F). Its interpolation
        folds a neighbouring q-point back by an in-plane reciprocal vector,
        which shifts the G-vectors by it. None if not a layer."""
        if self.slab_direction()[0] is None:
            return None
        from ..yambopy_ext.qepy.lattice import BOHR_ANGSTROM
        vacuum = [i for i, v in enumerate(self.vacuum_axes()) if v][0]
        cell = np.asarray(self.cell, float) / BOHR_ANGSTROM
        b = 2 * np.pi * np.linalg.inv(cell).T
        shells = self.g_shell_energies(max(ng, 1))
        last = shells[max(ng, 1) - 1]                # RandGvecW rounded to its closed shell
        radius = float(np.sqrt(last))
        n = [int(np.ceil(radius * np.linalg.norm(a) / (2 * np.pi))) for a in cell]
        grid = np.stack(np.meshgrid(*(np.arange(-k, k + 1) for k in n), indexing="ij"), -1).reshape(-1, 3)
        g = grid @ b
        g = g[(g ** 2).sum(1) <= last + 1e-6]
        shifts = [s * b[i] for i in range(3) if i != vacuum for s in (1, -1)]
        reach = max(float(((g + s) ** 2).sum(1).max()) for s in shifts)
        shells = self.g_shell_energies(max(ng, 1) * 4)
        while shells[-1] < reach + 1e-3:
            shells = self.g_shell_energies(len(shells) * 2)
        reach = float(shells[np.argmin(np.abs(shells - reach))])      # its shell's energy
        return int(np.searchsorted(shells, reach + 1e-8, side="right")), reach

    def g_count(self, ry: float) -> int:
        """The G-vectors yambo takes for a cutoff of `ry` Ry: rounded up to the
        closed shell holding it (3 Ry on an hBN layer: 87)."""
        count = 16
        while True:
            e = self.g_shell_energies(count)
            if e[-1] >= ry:
                above = e[e >= ry - 1e-8]
                return int(np.searchsorted(e, above[0] + 1e-8, side="right"))
            count *= 2

    @property
    def kinds(self) -> list[str]:
        """Each atom's kind: its species label, or its element."""
        return list(self.labels) if self.labels else list(self.symbols)

    def _spglib_cell(self):
        kinds = self.kinds
        order = list(dict.fromkeys(kinds))
        return (self.cell, self.positions, [order.index(k) + 1 for k in kinds])

    def _dataset(self, symprec: float):
        import spglib
        scale = float(np.max(np.linalg.norm(self.cell, axis=1)))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            dataset = spglib.get_symmetry_dataset(self._spglib_cell(), symprec=symprec * scale)
        if dataset is None:
            raise StructureError("spglib could not find this structure's symmetry")
        return dataset

    def symmetry(self, symprec: float = DEFAULT_SYMPREC) -> Symmetry:
        dataset = self._dataset(symprec)
        translations = np.asarray(dataset.translations)
        wrapped = translations - np.round(translations)
        fractional = int(np.sum(np.any(np.abs(wrapped) > 1e-6, axis=1)))
        lattice = ""
        try:
            from yambopy.bz.lattice_data import lattice_data_for_cell
            lattice = lattice_data_for_cell(self.cell, symprec=symprec)[1]
        except (ImportError, ValueError):
            pass                         # monoclinic, triclinic: no name there
        return Symmetry(dataset.number, dataset.international, dataset.pointgroup,
                        len(dataset.rotations), fractional, lattice)

    def pw_operations(self, nofrac: bool = False) -> list:
        """The operations pw.x will use for this cell as given, [(M, t)] in crystal
        coordinates (QE's own search, ported: only rotations of a lattice in
        QE's standard orientation, translations 0 or 1/n). Fewer than
        `symmetry().operations` when the cell is turned or a translation is odd."""
        from ..yambopy_ext.qepy.symmetry import pw_operations
        return pw_operations(self.cell.tolist(), self.positions.tolist(), self.kinds, nofrac=nofrac)

    def oriented_for_pw(self, symprec: float = DEFAULT_SYMPREC) -> "Structure":
        """The same cell and atoms, turned so that the lattice's symmetry axes lie
        along QE's (spglib's standard orientation): pw.x then finds all the
        crystal's operations. Crystal coordinates do not change; anything given
        in Cartesian axes (a magnetization's angles, an electric field) would
        need turning too."""
        rotation = np.asarray(self._dataset(symprec).std_rotation_matrix)
        return Structure(self.cell @ rotation.T, list(self.symbols), self.positions.copy(),
                         self.name, self.periodic, list(self.labels))

    def qe_lattice(self, ibrav: int | None = None,
                   symprec: float = DEFAULT_SYMPREC) -> tuple["Structure", QeLattice]:
        """The same crystal in the cell pw.x builds from an ibrav, and that
        ibrav with its celldm: the lattice's own (`ibrav` None), or the given
        one (3 or -3, 5 or -5, 9 or -9 choose QE's setting). The lattice comes
        out exact (from its constants); the atoms keep their places, in QE's
        lattice vectors and orientation (pw.x then finds every operation).
        Raises StructureError for a lattice without an ibrav here (monoclinic,
        triclinic) or an ibrav that is not the lattice's."""
        from itertools import permutations

        import spglib
        from yambopy.bz.lattice_data import find_basis_change

        from ..yambopy_ext.qepy.lattice import BOHR_ANGSTROM, LatticeError

        scale = float(np.max(np.linalg.norm(self.cell, axis=1)))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            empty = spglib.get_symmetry_dataset((self.cell, [[0.0, 0.0, 0.0]], [1]),
                                                symprec=symprec * scale)
        family = _HOLOHEDRY_TO_IBRAV.get(empty.number) if empty is not None else None
        if family is None:
            raise StructureError(
                "this lattice has no ibrav here yet (monoclinic or triclinic): use ibrav = 0")
        settings = _SETTINGS[family]
        if ibrav is not None:
            if ibrav not in settings:
                raise StructureError(f"ibrav = {ibrav} is not this lattice's (it is "
                                     f"{' or '.join(str(x) for x in settings)})")
            settings = (ibrav,)
        a, b, c = (float(x) / BOHR_ANGSTROM for x in np.linalg.norm(empty.std_lattice, axis=1))
        if family == 5:                  # spglib's hexagonal setting -> rhombohedral
            a, c = np.sqrt(a ** 2 / 3 + c ** 2 / 9), (2 * c ** 2 - 3 * a ** 2) / (2 * c ** 2 + 6 * a ** 2)
        orderings = sorted(set(permutations((a, b, c)))) if family in (8, 9, 10, 11) else [(a, b, c)]

        def celldm(setting, a, b, c):
            if family in (1, 2, 3):
                return [a, 0, 0, 0, 0, 0]
            if family in (4, 6, 7):
                return [a, 0, c / a, 0, 0, 0]
            if family == 5:
                return [a, 0, 0, c, 0, 0]          # c: cos(gamma) here
            return [a, b / a, c / a, 0, 0, 0]

        best = None
        for setting in settings:
            for constants in orderings:
                lattice = QeLattice(setting, [float(f"{x:.10g}") for x in celldm(setting, *constants)])
                try:
                    qe_cell = lattice.cell()
                except LatticeError:
                    continue
                m = find_basis_change(qe_cell, self.cell, rtol=max(10 * symprec, 1e-6))
                if m is None:
                    continue
                rank = 1 if np.array_equal(m, np.eye(3, dtype=int)) else 0
                if best is None or rank > best[0]:
                    best = (rank, lattice, qe_cell, m)
        if best is None:
            raise StructureError(f"this cell could not be related to QE's ibrav = {settings[0]} cell")
        _, lattice, qe_cell, m = best
        # cell = M qe_cell R^T with R a rotation, not a mirror (a chiral crystal
        # would become its enantiomer): -M is as good a basis change
        if np.linalg.det(self.cell) * np.linalg.det(m) * np.linalg.det(qe_cell) < 0:
            m = -m
        moved = Structure(qe_cell, list(self.symbols), (self.positions @ m) % 1.0, self.name,
                          self.periodic, list(self.labels))
        if moved.symmetry(symprec).number != self.symmetry(symprec).number:
            raise StructureError("the crystal changed in QE's cell (a bug): use ibrav = 0")
        return moved, lattice

    def primitive(self, symprec: float = DEFAULT_SYMPREC) -> "Structure":
        """spglib's primitive cell, idealised (exact symmetry, noise removed), in its
        standard orientation."""
        import spglib
        scale = float(np.max(np.linalg.norm(self.cell, axis=1)))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            found = spglib.standardize_cell(self._spglib_cell(), to_primitive=True,
                                            no_idealize=False, symprec=symprec * scale)
        if found is None:
            raise StructureError("spglib could not find a primitive cell")
        cell, positions, numbers = found
        kinds = list(dict.fromkeys(self.kinds))
        new_kinds = [kinds[n - 1] for n in numbers]
        symbols = [element(k) for k in new_kinds]
        return Structure(np.array(cell), symbols, np.array(positions) % 1.0, self.name,
                         self.periodic, labels=new_kinds if self.labels else [])

    # -- pw.x ---------------------------------------------------------------------------

    def pw_cards(self, digits: int = 10) -> str:
        """CELL_PARAMETERS (Å) and ATOMIC_POSITIONS (crystal), for ibrav = 0."""
        width = digits + 5
        lines = ["CELL_PARAMETERS angstrom"]
        lines += ["  " + " ".join(f"{x:{width}.{digits}f}" for x in row) for row in self.cell]
        lines.append("ATOMIC_POSITIONS crystal")
        lines += [f"  {k:<3}" + " ".join(f"{x:{width}.{digits}f}" for x in p)
                  for k, p in zip(self.kinds, self.positions)]
        return "\n".join(lines) + "\n"
