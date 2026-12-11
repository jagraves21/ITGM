"""Helpers shared by the readers and writers: opening files, errors and names."""

from __future__ import annotations

import os
import re
from collections.abc import Hashable, Iterator
from contextlib import contextmanager
from typing import IO

from itgm.errors import FormatError, GraphError
from itgm.graphs import Alphabets, Dataset, Edge, Graph, LabelMap, LabelMaps, Part

Source = str | os.PathLike | IO[str]
"""Where a reader gets its text: a path, or an open text file."""

Dest = str | os.PathLike | IO[str]
"""Where a writer puts its text: a path, or an open text file."""

_INT = re.compile(r"[0-9]+")


def _is_path(x: object) -> bool:
	return isinstance(x, (str, os.PathLike))


@contextmanager
def open_source(source: Source) -> Iterator[tuple[IO[str], str]]:
	"""Yield ``(file, name)``; files opened here are closed afterwards."""
	if _is_path(source):
		with open(source, encoding="utf-8") as f:
			yield f, os.fspath(source)
	else:
		yield source, getattr(source, "name", "<stream>")  # type: ignore[misc]


@contextmanager
def open_dest(dest: Dest) -> Iterator[IO[str]]:
	"""Yield a text file to write to; files opened here are closed afterwards."""
	if _is_path(dest):
		with open(dest, "w", encoding="utf-8", newline="\n") as f:
			yield f
	else:
		yield dest  # type: ignore[misc]


class Location:
	"""A file name and line number, for error messages."""

	def __init__(self, name: str) -> None:
		self.name = name
		self.line = 0

	def error(self, message: str, line: int | None = None) -> FormatError:
		line = self.line if line is None else line
		where = f"{self.name}, line {line}" if line else self.name
		return FormatError(f"{where}: {message}")


def parse_int(token: str, loc: Location, what: str) -> int:
	"""Parse a non-negative decimal integer or raise :class:`FormatError`."""
	if not _INT.fullmatch(token):
		raise loc.error(f"{what} must be an integer >= 0, got {token!r}")
	return int(token)


def as_dataset(data: Graph | Dataset) -> Dataset:
	if isinstance(data, Graph):
		return Dataset(data)
	if isinstance(data, Dataset):
		return data
	raise GraphError(f"expected a Graph or a Dataset, got {data!r}")


class Names:
	"""Numbers label names ``0, 1, 2, ...`` in order of first appearance."""

	def __init__(self) -> None:
		self._index: dict[Hashable, int] = {}

	def __call__(self, name: Hashable) -> int:
		i = self._index.get(name)
		if i is None:
			i = self._index[name] = len(self._index)
		return i

	def __len__(self) -> int:
		return len(self._index)

	def label_map(self) -> LabelMap | None:
		return LabelMap(self._index) if self._index else None


class Assembler:
	"""Collects graphs read from a foreign format into one :class:`Dataset`.

	Label names are numbered per part, shared by every graph, and all graphs get
	the same alphabets: one label per name seen.
	"""

	def __init__(self) -> None:
		self.names = {part: Names() for part in Part}
		self._graphs: list[tuple[int, list[frozenset[int]], list[Edge], str]] = []

	def label(self, part: Part, name: Hashable) -> int:
		return self.names[part](name)

	def add(
		self, n: int, vertex_labels: list[frozenset[int]], edges: list[Edge], where: str
	) -> None:
		"""Add a graph; ``where`` names it in error messages."""
		self._graphs.append((n, vertex_labels, edges, where))

	def __len__(self) -> int:
		return len(self._graphs)

	def build(self, single: bool, error=FormatError) -> Dataset:
		alphabets = Alphabets(*(len(self.names[p]) for p in Part))
		graphs = []
		for n, vlabels, edges, where in self._graphs:
			try:
				graphs.append(Graph(n, edges, vlabels, alphabets))
			except GraphError as exc:
				raise error(f"{where}: {exc}") from None
		if not graphs:
			raise error("no graphs found")
		maps = LabelMaps(*(self.names[p].label_map() for p in Part))
		return Dataset(graphs[0] if single else graphs, maps)


def label_text(label: int, labels: LabelMap | None) -> str:
	"""The name of ``label`` as one whitespace-free token."""
	text = str(label if labels is None else labels.name(label))
	if not text or any(c.isspace() for c in text):
		raise GraphError(
			f"label name {text!r} is empty or contains whitespace; write a dataset "
			"without label maps to use the label integers instead"
		)
	return text
