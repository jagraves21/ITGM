"""The graph formats the tools read and write, chosen by name or file extension.

A format name is one of :data:`FORMATS`. ``-`` as a path means standard input or
standard output. A ``.itgm`` file's label names live in a ``.labels`` file: the
tools read ``x.labels`` beside ``x.itgm`` when it exists, and write one beside
the output when the graphs have label names.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

from itgm import io
from itgm.errors import GraphError
from itgm.graphs import Dataset, LabelMaps, Part

STDIO = "-"


@dataclass(frozen=True)
class Format:
	"""A graph format: its name, file extensions and whether it can be written."""

	name: str
	extensions: tuple[str, ...]
	writable: bool = True
	folder: bool = False
	networkx: bool = False


FORMATS: dict[str, Format] = {
	f.name: f
	for f in (
		Format("itgm", (".itgm",)),
		Format("subdue", (".g",)),
		Format("gspan", (".gspan",)),
		Format("edgelist", (".edges", ".tsv", ".csv")),
		Format("tu", (), writable=False, folder=True),
		Format("graphml", (".graphml",), networkx=True),
		Format("gml", (".gml",), networkx=True),
	)
}


def add_input_options(
	parser: argparse.ArgumentParser,
	name: str = "input",
	what: str = "graph file, TU dataset folder, or - for stdin",
) -> None:
	"""Add the input path, shown as ``name``, and the options for reading it."""
	parser.add_argument("input", metavar=name.upper(), help=what)
	group = parser.add_argument_group("input")
	group.add_argument(
		"--from",
		dest="from_format",
		choices=list(FORMATS),
		help="input format (default: from the extension; itgm for stdin)",
	)
	group.add_argument(
		"--labels",
		metavar="FILE",
		help="label names for an itgm input (default: the .labels file beside it)",
	)
	add_reading_options(group)
	group.add_argument(
		"--negative",
		action="store_true",
		help="read a SUBDUE file's negative examples instead of the positive ones",
	)


def add_reading_options(group: argparse._ArgumentGroup) -> None:
	"""Add the options that say how to read files of some formats."""
	group.add_argument(
		"--edgelist-directed",
		action="store_true",
		help="read an edge list's edges as directed",
	)
	group.add_argument(
		"--vertex-label",
		default="label",
		metavar="KEY",
		help="GraphML or GML vertex attribute holding labels (default: %(default)s)",
	)
	group.add_argument(
		"--edge-label",
		default="label",
		metavar="KEY",
		help="GraphML or GML edge attribute holding labels (default: %(default)s)",
	)


def detect(path: str, given: str | None, writing: bool = False) -> Format:
	"""The format named ``given``, or the one ``path``'s extension implies."""
	if given is not None:
		fmt = FORMATS[given]
	elif path == STDIO:
		fmt = FORMATS["itgm"]
	elif not writing and Path(path).is_dir():
		fmt = FORMATS["tu"]
	else:
		suffix = Path(path).suffix.lower()
		matches = [f for f in FORMATS.values() if suffix in f.extensions]
		if not matches:
			option = "--to" if writing else "--from"
			raise GraphError(
				f"cannot tell the format of {path!r} from its extension; "
				f"use {option} with one of: {', '.join(FORMATS)}"
			)
		fmt = matches[0]
	if writing and not fmt.writable:
		raise GraphError(f"the {fmt.name} format can only be read")
	if fmt.folder and path == STDIO:
		raise GraphError(f"the {fmt.name} format reads a folder, not stdin")
	return fmt


def _networkx():
	try:
		import networkx
	except ImportError:
		raise GraphError(
			'GraphML and GML need networkx: pip install "itgm[networkx] @ '
			'git+https://github.com/jagraves21/ITGM.git"'
		) from None
	return networkx


def _label_file(path: str, given: str | None) -> str | None:
	if given is not None:
		return given
	if path == STDIO:
		return None
	sibling = Path(path).with_suffix(".labels")
	return str(sibling) if sibling.is_file() else None


def read_input(args: argparse.Namespace) -> Dataset:
	"""Read the dataset that ``args.input`` names, with the input options."""
	return read_file(args.input, args.from_format, args.labels, args, args.negative)


def read_file(
	path: str,
	from_format: str | None,
	labels: str | None,
	args: argparse.Namespace,
	negative: bool = False,
) -> Dataset:
	"""Read the dataset at ``path``, with the reading options in ``args``."""
	fmt = detect(path, from_format)
	source = sys.stdin if path == STDIO else path
	if fmt.name == "itgm":
		return io.read_dataset(source, labels=_label_file(path, labels))
	if labels is not None:
		raise GraphError("--labels applies only to an itgm input")
	if fmt.name == "subdue":
		return io.read_subdue(source, negative=negative)
	if fmt.name == "gspan":
		return io.read_gspan(source)
	if fmt.name == "edgelist":
		return io.read_edgelist(source, directed=args.edgelist_directed)
	if fmt.name == "tu":
		return io.read_tudataset(path)
	nx = _networkx()
	read = nx.read_graphml if fmt.name == "graphml" else nx.read_gml
	return io.from_networkx(
		read(sys.stdin.buffer if path == STDIO else path),
		vertex_label=args.vertex_label,
		edge_label=args.edge_label,
	)


def has_names(maps: LabelMaps) -> bool:
	return any(maps.get(part) is not None for part in Part)


def write_output(
	data: Dataset,
	path: str,
	fmt: Format,
	labels: str | None = None,
	vertex_label: str = "label",
	edge_label: str = "label",
) -> list[str]:
	"""Write ``data`` to ``path`` in ``fmt``; return the files written.

	An itgm output also gets a ``.labels`` file, at ``labels`` or beside it, when
	the dataset has label names. Standard output gets one only if ``labels`` is
	given.
	"""
	dest = sys.stdout if path == STDIO else path
	written = [] if path == STDIO else [path]
	if fmt.name == "itgm":
		if labels is None and path != STDIO and has_names(data.label_maps):
			labels = str(Path(path).with_suffix(".labels"))
		io.write_dataset(data, dest, labels=labels)
		if labels is not None:
			written.append(labels)
		return written
	if labels is not None:
		raise GraphError("--out-labels applies only to an itgm output")
	if fmt.name == "subdue":
		io.write_subdue(data, dest)
	elif fmt.name == "gspan":
		io.write_gspan(data, dest)
	elif fmt.name == "edgelist":
		io.write_edgelist(data, dest)
	else:
		nx = _networkx()
		if not data.is_single:
			raise GraphError(f"the {fmt.name} format holds one graph only")
		G = io.to_networkx(data, vertex_label=vertex_label, edge_label=edge_label)
		write = nx.write_graphml if fmt.name == "graphml" else nx.write_gml
		write(G, sys.stdout.buffer if path == STDIO else path)
	return written
