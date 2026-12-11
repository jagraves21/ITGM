"""The label map file format (``.labels``).

A label map file holds the names behind the integer labels of a dataset: up to
three sections, one per part, each optional::

	itgm labels 1
	[vertex]
	0 C
	1 H
	[undirected]
	0 single bond

Each entry is ``<label> <name>``; the name is the rest of the line with
surrounding whitespace trimmed. Labels in a section run ``0, 1, 2, ...`` in
order. Lines starting with ``#`` and blank lines are ignored. Names are read
back as strings.
"""

from __future__ import annotations

from collections.abc import Hashable

from itgm.errors import GraphError
from itgm.graphs import LabelMap, LabelMaps, Part
from itgm.io._text import Dest, Location, Source, open_dest, open_source, parse_int

HEADER = "itgm labels 1"


def read_label_maps(source: Source) -> LabelMaps:
	"""Read a :class:`~itgm.graphs.labels.LabelMaps` from a ``.labels`` file."""
	with open_source(source) as (f, name):
		loc = Location(name)
		maps: dict[str, list[str]] = {}
		current: list[str] | None = None
		seen_header = False
		for number, raw in enumerate(f, 1):
			loc.line = number
			line = raw.strip()
			if not line or line.startswith("#"):
				continue
			if not seen_header:
				if line.split() != HEADER.split():
					raise loc.error(f"expected the header {HEADER!r}, got {line!r}")
				seen_header = True
				continue
			if line.startswith("["):
				part = _section(line, loc)
				if part.value in maps:
					raise loc.error(f"section [{part.value}] appears twice")
				current = maps[part.value] = []
				continue
			if current is None:
				raise loc.error("an entry must follow a section such as [vertex]")
			token, *rest = line.split(None, 1)
			label = parse_int(token, loc, "the label")
			if label != len(current):
				raise loc.error(f"expected label {len(current)}, got {label}")
			if not rest:
				raise loc.error(f"label {label} has no name")
			current.append(rest[0].strip())
		if not seen_header:
			raise loc.error(f"the file is empty; expected the header {HEADER!r}", 0)
		try:
			return LabelMaps(**{k: LabelMap(v) for k, v in maps.items()})
		except GraphError as exc:
			raise loc.error(str(exc), 0) from None


def _section(line: str, loc: Location) -> Part:
	if not line.endswith("]"):
		raise loc.error(f"bad section header {line!r}")
	try:
		return Part(line[1:-1].strip())
	except ValueError:
		names = ", ".join(f"[{p.value}]" for p in Part)
		raise loc.error(f"unknown section {line!r}; expected one of {names}") from None


def _check_name(name: Hashable, part: Part, label: int) -> str:
	text = str(name)
	bad = (
		not text
		or text != text.strip()
		or text.startswith("#")
		or "\n" in text
		or "\r" in text
	)
	if bad:
		raise GraphError(
			f"{part.value} label {label} has the name {text!r}, which cannot be "
			"written: names must be non-empty, on one line, not start with '#', "
			"and have no surrounding whitespace"
		)
	return text


def write_label_maps(maps: LabelMaps, dest: Dest) -> None:
	"""Write ``maps`` to a ``.labels`` file; parts without a map are left out.

	Names are written as ``str(name)``, so names that are not strings are read
	back as strings. Raises :class:`~itgm.errors.GraphError` if a name cannot be
	written or two names in one part print the same.
	"""
	if not isinstance(maps, LabelMaps):
		raise GraphError(f"expected a LabelMaps, got {maps!r}")
	lines = [HEADER]
	for part in Part:
		m = maps.get(part)
		if m is None:
			continue
		lines.append(f"[{part.value}]")
		seen: dict[str, int] = {}
		for label, name in enumerate(m):
			text = _check_name(name, part, label)
			if text in seen:
				raise GraphError(
					f"{part.value} labels {seen[text]} and {label} are both "
					f"written as {text!r}"
				)
			seen[text] = label
			lines.append(f"{label} {text}")
	with open_dest(dest) as f:
		f.write("\n".join(lines) + "\n")
