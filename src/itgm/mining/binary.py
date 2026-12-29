"""The binary files of a results folder.

Every ``.bin`` file starts with the same 40-byte header:

======================================================  =====
Field                                                   Bytes
======================================================  =====
name of the format                                      8
byte-order mark, the number ``0x01020304``              4
format version                                          2
bytes per instance number, 0 if the file has none       2
number of records                                       8
position of the first record                            8
run number (see :mod:`~itgm.mining.settings`)           8
======================================================  =====

Its records all have the same length and are sorted by pattern ID, so a program can
search them without reading the whole file. Numbers are written in the byte order of
the machine, which the mark tells; a machine with the other order swaps the bytes as it
reads.

In an instance file (``.instances.bin``), the instances of one pattern after another
come first, each list starting at a multiple of 8 bytes. The records at the end are the
manifest: for each pattern its ID, the number of instances, the position of the first
one, the numbers per instance and a CRC-32 checksum of the list's bytes. An instance is
the data vertices that play pattern vertices ``0, 1, 2, ...``. The data edges that play
the pattern's edges follow only if some instance in the list has parallel edges to
choose from (see :class:`RowPacker`).
"""

from __future__ import annotations

import os
import sys
import zlib
from array import array
from bisect import bisect_left
from collections.abc import Callable, Iterable, Iterator, Sequence
from pathlib import Path
from struct import Struct
from typing import IO, NamedTuple

from itgm.errors import FormatError
from itgm.graphs.edges import Ends, edge_ends
from itgm.graphs.graph import Graph
from itgm.mining.store import InstanceList

VERSION = 1
MARK = 0x01020304
HEADER = "8sIHHQQQ"
HEADER_SIZE = 40

INSTANCES, PATTERNS = b"ITGMINST", b"ITGMPATT"
CHILDREN, PARENTS = b"ITGMCHLD", b"ITGMPRNT"
IMPORTANCES, SUPPORTS = b"ITGMIMPT", b"ITGMGRPH"

RECORDS = {
	INSTANCES: "QQQII",
	PATTERNS: "QQQQddII",
	CHILDREN: "QQ",
	PARENTS: "QQ",
	IMPORTANCES: "Qd",
	SUPPORTS: "QQ",
}
"""The fields of each format's records."""

MACHINE = "<" if sys.byteorder == "little" else ">"
"""This machine's byte order, as :mod:`struct` writes it."""

Write = Callable[[IO[bytes], bytes], object]
"""Writes bytes to a file. A run on disk counts them on the way."""


def _write(f: IO[bytes], data: bytes) -> None:
	f.write(data)


def sync(f: IO[bytes]) -> None:
	"""Wait until the disk has everything written to ``f``."""
	f.flush()
	os.fsync(f.fileno())


def header(
	name: bytes,
	run: int,
	order: str = MACHINE,
	width: int = 0,
	count: int = 0,
	first: int = HEADER_SIZE,
) -> bytes:
	return Struct(order + HEADER).pack(name, MARK, VERSION, width, count, first, run)


def number_width(data: Graph) -> int:
	"""The bytes per instance number: 2 if every vertex and edge number of ``data``
	fits, and 4 otherwise."""
	return 2 if max(data.num_vertices, data.num_edges()) <= 1 << 16 else 4


class ListRecord(NamedTuple):
	"""A manifest record."""

	id: int
	count: int
	position: int
	per_instance: int
	checksum: int


class RecordFile(Sequence[tuple]):
	"""The records of a ``.bin`` file, read one at a time.

	``length`` is how much of the file counts. It is given for a run that has not
	finished: its header does not know the number of records yet, and there may be
	unfinished work after them. ``run`` is the run number that the file must have.
	"""

	def __init__(
		self,
		path: Path,
		name: bytes,
		run: int | None = None,
		length: int | None = None,
	) -> None:
		self.path = path
		self.linked = name in (CHILDREN, PARENTS)
		self._file = open(path, "rb")
		try:
			self._read_header(name, run, length)
		except BaseException:
			self.close()
			raise

	def _read_header(self, name: bytes, run: int | None, length: int | None) -> None:
		size = os.fstat(self._file.fileno()).st_size
		head = self._file.read(HEADER_SIZE)
		if head[:8] != name[: len(head)]:
			raise self.error(f"is not an ITGM file of the kind {name.decode()}")
		if len(head) < HEADER_SIZE:
			raise self.error("is damaged: it ends inside its header")
		for order in "<>":
			_, mark, version, width, count, first, number = Struct(
				order + HEADER
			).unpack(head)
			if mark == MARK:
				break
		else:
			raise self.error("is damaged: its byte-order mark is wrong")
		if version != VERSION:
			raise self.error(
				f"has format version {version}, but this version of itgm reads "
				f"version {VERSION}"
			)
		self.order, self.width, self.run = order, width, number
		if run is not None and number != run:
			raise self.error(f"belongs to another run ({number:016x}, not {run:016x})")
		if width not in ((2, 4) if name == INSTANCES else (0,)):
			raise self.error(f"is damaged: it has {width}-byte instance numbers")
		self._struct = Struct(order + RECORDS[name])
		if length is not None:
			first, count = HEADER_SIZE, (length - HEADER_SIZE) // self._struct.size
		self.first, self._count = first, count
		if first < HEADER_SIZE or first + count * self._struct.size > size:
			raise self.error("is damaged: it ends before its last record")

	def error(self, message: str) -> FormatError:
		return FormatError(f"{self.path} {message}")

	def close(self) -> None:
		self._file.close()

	def __enter__(self):
		return self

	def __exit__(self, *_) -> None:
		self.close()

	def __len__(self) -> int:
		return self._count

	def bytes_at(self, position: int, length: int) -> bytes:
		self._file.seek(position)
		data = self._file.read(length)
		if len(data) != length:
			raise self.error("is damaged: it ends too early")
		return data

	def __getitem__(self, i: int) -> tuple:
		if not 0 <= i < self._count:
			raise IndexError(i)
		size = self._struct.size
		return self._struct.unpack(self.bytes_at(self.first + i * size, size))

	def __iter__(self) -> Iterator[tuple]:
		size, step = self._struct.size, 4096
		for i in range(0, self._count, step):
			count = min(step, self._count - i)
			data = self.bytes_at(self.first + i * size, count * size)
			yield from self._struct.iter_unpack(data)

	def starting_with(self, number: int) -> Iterator[tuple]:
		"""The records whose first field is ``number``, by binary search."""
		for i in range(bisect_left(self, number, key=lambda r: r[0]), self._count):
			record = self[i]
			if record[0] != number:
				return
			yield record

	def check(self) -> Iterator[str]:
		"""What is wrong with the order of the records."""
		last = None
		for record in self:
			key = record if self.linked else record[:1]
			if last is not None and key <= last:
				yield f"{self.path} is damaged: its records are not sorted"
				return
			last = key


def write_records(
	f: IO[bytes],
	name: bytes,
	run: int,
	records: Sequence[tuple],
	order: str = MACHINE,
	write: Write = _write,
) -> None:
	"""Write a whole file of records that are already sorted."""
	write(f, header(name, run, order, count=len(records)))
	write(f, pack_records(name, records, order))


def pack_records(name: bytes, records: Iterable[tuple], order: str = MACHINE) -> bytes:
	pack = Struct(order + RECORDS[name]).pack
	return b"".join([pack(*r) for r in records])


class InstanceWriter:
	"""Writes an instance file, one pattern after another.

	The file is open for reading too, so that a list just written can be loaded.
	:meth:`close` writes the manifest.
	"""

	def __init__(
		self,
		path: Path,
		run: int,
		width: int,
		order: str = MACHINE,
		write: Write = _write,
	) -> None:
		self.path, self.run, self.width, self.order = path, run, width, order
		self._write = write
		self.records: dict[int, ListRecord] = {}
		self._file = open(path, "w+b")
		self._end = 0
		try:
			self._put(header(INSTANCES, run, order, width))
		except BaseException:
			self._file.close()
			raise

	def _put(self, data: bytes) -> None:
		self._write(self._file, data)
		self._end += len(data)

	def _align(self) -> None:
		if self._end % 8:
			self._put(bytes(-self._end % 8))

	def add(self, number: int, per_instance: int, numbers: array) -> None:
		"""Write a pattern's instances, as :class:`RowPacker` gives them."""
		self._align()
		data = _to_bytes(numbers, self.width, self.order)
		self.records[number] = ListRecord(
			number,
			len(numbers) // per_instance,
			self._end,
			per_instance,
			zlib.crc32(data),
		)
		self._put(data)

	def load(self, number: int) -> tuple[int, array]:
		"""The numbers per instance and the numbers of a list written before."""
		r = self.records[number]
		self._file.seek(r.position)
		data = self._file.read(r.count * r.per_instance * self.width)
		self._file.seek(0, os.SEEK_END)
		return r.per_instance, _from_bytes(data, self.width, self.order)

	def close(self) -> None:
		"""Write the manifest and the header, and wait for the disk. The file is closed
		even if that fails."""
		with self._file:
			self._finish()

	def _finish(self) -> None:
		self._align()
		first = self._end
		records = [self.records[number] for number in sorted(self.records)]
		self._put(pack_records(INSTANCES, records, self.order))
		self._file.seek(0)
		self._file.write(
			header(INSTANCES, self.run, self.order, self.width, len(records), first)
		)
		sync(self._file)

	def abandon(self) -> None:
		"""Close the file as it is."""
		self._file.close()


class InstanceFile(RecordFile):
	"""Reads an instance file. Its records are the manifest."""

	def __init__(self, path: Path, run: int | None = None) -> None:
		super().__init__(path, INSTANCES, run)

	def __iter__(self) -> Iterator[ListRecord]:
		return map(ListRecord._make, super().__iter__())

	def record(self, number: int) -> ListRecord | None:
		"""The manifest record of a pattern, or ``None`` if it is not in the file."""
		found = next(self.starting_with(number), None)
		return None if found is None else ListRecord._make(found)

	def numbers(self, record: ListRecord) -> array:
		"""The numbers of one list, after comparing its checksum."""
		length = record.count * record.per_instance * self.width
		if record.position + length > self.first:
			raise self.error(f"is damaged: the list of pattern {record.id} is too long")
		data = self.bytes_at(record.position, length)
		if zlib.crc32(data) != record.checksum:
			raise self.error(
				f"is damaged: the instances of pattern {record.id} do not match "
				"their checksum"
			)
		return _from_bytes(data, self.width, self.order)


def copy_lists(
	source: InstanceFile, dest: InstanceWriter, wanted: Callable[[int], bool]
) -> None:
	"""Copy the lists of the ``wanted`` patterns. Only their positions change."""
	for record in source:
		if wanted(record.id):
			dest.add(record.id, record.per_instance, source.numbers(record))


def _to_bytes(numbers: array, width: int, order: str) -> bytes:
	if width == 2:
		numbers = array("H", numbers)
	if order != MACHINE:
		numbers = numbers[:]
		numbers.byteswap()
	return numbers.tobytes()


def _from_bytes(data: bytes, width: int, order: str) -> array:
	numbers = array("H" if width == 2 else "i")
	numbers.frombytes(data)
	if order != MACHINE:
		numbers.byteswap()
	return array("i", numbers) if width == 2 else numbers


class RowPacker:
	"""Leaves the edges out of instance lists where the vertices tell them, and fills
	them in again.

	The edge of the data that plays a pattern edge has its vertices, direction and
	labels. Usually only one does. A list in which some instance has a choice between
	parallel edges keeps all its edges.
	"""

	def __init__(self, data: Graph) -> None:
		self._data = data
		self._n = data.num_vertices
		alike: dict[Ends, list[int]] = {}
		for e, edge in enumerate(data.edges):
			alike.setdefault(edge_ends(edge), []).append(e)
		self._at = {ends: es[0] for ends, es in alike.items()}
		self._parallel = {e: es for es in alike.values() if len(es) > 1 for e in es}
		# Most edges have two ends. A dictionary for each pair of roles, with one
		# number for the two vertices, is faster than looking up their ends.
		self._pairs: dict[tuple[int, int], dict[int, int]] = {}
		for ends, e in self._at.items():
			if len(ends) == 2:
				for (u, r), (v, s) in (ends, ends[::-1]):
					self._pairs.setdefault((r, s), {})[u * self._n + v] = e

	def _fitting(self, e: int, labels: frozenset[int]) -> list[int]:
		"""The edges parallel to ``e``, itself included, that have the ``labels``."""
		edges = self._data.edges
		return [f for f in self._parallel.get(e, (e,)) if labels <= edges[f].labels]

	def pack(self, pattern: Graph, instances: InstanceList) -> tuple[int, array]:
		"""The numbers per instance, and the numbers."""
		n, width = instances.num_vertices, instances.width
		numbers = instances.numbers
		if self._parallel:
			for k, edge in enumerate(pattern.edges):
				if any(
					len(self._fitting(e, edge.labels)) > 1
					for e in set(numbers[n + k :: width])
				):
					return width, numbers
		if n == width:
			return n, numbers
		out = array("i", bytes(4 * n * len(instances)))
		for x in range(n):
			out[x::n] = numbers[x::width]
		return n, out

	def unpack(self, pattern: Graph, per_instance: int, numbers: array) -> InstanceList:
		"""The list that :meth:`pack` was given."""
		n, m = pattern.num_vertices, pattern.num_edges()
		if per_instance == n + m:
			return InstanceList.of(n, m, numbers)
		if per_instance != n:
			raise FormatError(
				f"an instance of a pattern with {n} vertices and {m} edges cannot "
				f"have {per_instance} numbers"
			)
		width = n + m
		out = array("i", bytes(4 * width * (len(numbers) // n)))
		columns = [numbers[x::n] for x in range(n)]
		for x, column in enumerate(columns):
			out[x::width] = column
		try:
			for k, edge in enumerate(pattern.edges):
				out[n + k :: width] = self._edges(edge, columns)
		except (KeyError, IndexError):
			raise FormatError("an instance uses an edge that the data lacks") from None
		return InstanceList.of(n, m, out)

	def _edges(self, edge, columns: list[array]) -> array:
		"""The data edges that play a pattern edge, one for each instance."""
		ends = edge_ends(edge)
		if len(ends) == 2:
			(x, r), (y, s) = ends
			at, n = self._pairs[r, s], self._n
			found = [at[u * n + v] for u, v in zip(columns[x], columns[y], strict=True)]
		else:
			roles = [role for _, role in ends]
			found = [
				self._at[tuple(sorted(zip(vertices, roles, strict=True)))]
				for vertices in zip(*(columns[x] for x, _ in ends), strict=True)
			]
		if self._parallel:
			found = [self._fitting(e, edge.labels)[0] for e in found]
		return array("i", found)
