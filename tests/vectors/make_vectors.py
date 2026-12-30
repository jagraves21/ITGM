"""Build the shared test vectors that the C++ tests check against Python.

Run from the repository root: ``python -m tests.vectors.make_vectors``. It
rewrites every file listed in :data:`FILES` (the thesis examples have their own
script, ``make_thesis_examples``). ``tests/vectors/test_vectors.py`` checks
that Python still produces exactly these files, so a change that alters a
codeword, a length, a file format or a tool's output fails one of the two
suites until the vectors are regenerated on purpose.

Paths inside the vectors are relative to the repository root, with ``/``.
"""

from __future__ import annotations

import io
import json
import math
import random
from collections.abc import Callable
from pathlib import Path

from itgm import (
	Alphabets,
	Dataset,
	DirectedEdge,
	Directedness,
	Graph,
	GraphType,
	Labeling,
	Part,
	UndirectedEdge,
)
from itgm import (
	io as itgm_io,
)
from itgm.codes import (
	COUNT_CODES,
	INTEGER_CODES,
	BitWriter,
	CodeConfig,
	GraphCode,
	GraphStats,
	view_offset,
)
from itgm.codes.integers import (
	quasi_uniform_encode,
	uniform_encode,
)
from itgm.codes.subsets import (
	binomial,
	ceil_lg_binomial,
	lg_binomial,
	rank_subset,
	subset_encode,
)
from itgm.compression import Mode
from itgm.errors import CodeError, GraphError
from tests.itgm.compression.helpers import thesis_data, thesis_pattern
from tests.vectors import compression_vectors, itgad_vectors, mining_vectors
from tests.vectors.forms import (
	config_name,
	dataset_json,
	graph_json,
	real,
	type_json,
)

ROOT = Path(__file__).resolve().parents[2]
VECTORS = Path(__file__).resolve().parent
INPUTS = VECTORS / "io" / "inputs"


def rel(path: Path) -> str:
	return path.relative_to(ROOT).as_posix()


# -- integers --------------------------------------------------------------------------


def bits_of(write: Callable[[BitWriter], None]) -> str:
	w = BitWriter()
	write(w)
	return str(w.bits())


def integers() -> dict:
	values = list(range(1, 41))
	for k in (6, 7, 8, 15, 16, 31, 32, 40, 52, 60):
		values += [(1 << k) - 1, 1 << k, (1 << k) + 1]
	rng = random.Random(6)
	values += [rng.randrange(1, 1 << 48) for _ in range(20)]
	values = sorted(set(values))
	cases = []
	for n in values:
		case = {"n": n}
		for code in INTEGER_CODES:
			case[code.name] = bits_of(lambda w, c=code, n=n: c.encode(w, n))
		case["quasi_uniform"] = bits_of(lambda w, n=n: quasi_uniform_encode(w, n))
		cases.append(case)
	uniform = []
	for n in (1, 2, 3, 4, 5, 7, 8, 9, 100, 1000, 1 << 20):
		for value in sorted({0, n // 2, n - 1}):
			uniform.append(
				{
					"n": n,
					"value": value,
					"bits": bits_of(lambda w, v=value, n=n: uniform_encode(w, v, n)),
					"theoretical": real(math.log2(n)),
				}
			)
	return {
		"description": "Elias gamma, delta and omega and the quasi-uniform code of "
		"integers n >= 1, and the fixed-length code U_n.",
		"integers": cases,
		"uniform": uniform,
	}


# -- subsets ---------------------------------------------------------------------------


def subsets() -> dict:
	pairs = [(0, 0), (1, 0), (1, 1), (5, 2), (10, 4), (52, 5), (64, 32), (100, 50)]
	pairs += [(1000, 500), (1024, 1), (1024, 512), (1025, 1), (2048, 1), (4096, 2)]
	pairs += [(5000, 37), (100000, 3), (1 << 20, 1), (1 << 20, 2), (3000, 1500)]
	# Large enough for the C++ code's jumps over runs of binomial steps.
	pairs += [(100000, 700), (6000000, 300)]
	binomials = [
		{
			"n": n,
			"k": k,
			"binomial": str(binomial(n, k)),
			"ceil_lg": ceil_lg_binomial(n, k),
			"lg": real(lg_binomial(n, k)),
		}
		for n, k in pairs
	]
	rng = random.Random(3)
	ranks = []
	for n, k in [(10, 4), (1, 1), (8, 0), (8, 8), (30, 7), (200, 20), (300, 150)]:
		for _ in range(3):
			subset = sorted(rng.sample(range(n), k))
			ranks.append(
				{
					"n": n,
					"subset": subset,
					"rank": str(rank_subset(subset, n)),
					"bits": bits_of(lambda w, s=subset, n=n: subset_encode(w, s, n)),
				}
			)
	# Large subsets, where the C++ code jumps over runs of binomial steps: spread
	# out, dense, and in clusters with long gaps between them.
	clustered = sorted({*range(50, 400), *range(90000, 90300), *range(150000, 150500)})
	for n, subset in [
		(200000, sorted(rng.sample(range(200000), 400))),
		(40000, sorted(rng.sample(range(40000), 2500))),
		(100000, sorted(rng.sample(range(100000), 1000))),
		(200000, clustered),
	]:
		ranks.append(
			{
				"n": n,
				"subset": subset,
				"rank": str(rank_subset(subset, n)),
				"bits": bits_of(lambda w, s=subset, n=n: subset_encode(w, s, n)),
			}
		)
	ranks.append(
		{
			"n": 10,
			"subset": [1, 2, 4, 6],
			"rank": str(rank_subset([1, 2, 4, 6], 10)),
			"bits": bits_of(lambda w: subset_encode(w, [1, 2, 4, 6], 10)),
		}
	)
	return {
		"description": "Binomials, ceil(lg C(n, k)) and lg C(n, k), and subset ranks "
		"with their codewords in U_[S]^k.",
		"binomials": binomials,
		"ranks": ranks,
	}


# -- random graphs ---------------------------------------------------------------------


def random_graph(rng: random.Random, n_max: int, e_max: int) -> Graph:
	n = rng.randint(1, n_max)
	directedness = rng.choice(list(Directedness))
	hyper = rng.random() < 0.3
	loops = rng.random() < 0.3
	labelings = [rng.choice(list(Labeling)) for _ in Part]
	sizes = [rng.randint(1, 5) for _ in Part]

	def labels(part: Part) -> frozenset[int]:
		labeling, size = labelings[part_index(part)], sizes[part_index(part)]
		if labeling is Labeling.NONE:
			return frozenset()
		if labeling is Labeling.SINGLE:
			return frozenset({rng.randrange(size)})
		return frozenset(rng.sample(range(size), rng.randint(1, size)))

	def vertex_set(limit: int) -> set[int]:
		k = rng.randint(1, min(n, limit))
		return set(rng.sample(range(n), k))

	edges = []
	for _ in range(rng.randint(0, e_max)):
		directed = (
			directedness is Directedness.DIRECTED
			or directedness is Directedness.MIXED
			and rng.random() < 0.5
		)
		limit = 4 if hyper else (2 if not directed else 1)
		if directed:
			tail, head = vertex_set(limit), vertex_set(limit)
			if not loops:
				head -= tail
				if not head:
					continue
			edges.append(DirectedEdge(tail, head, labels(Part.DIRECTED)))
		else:
			vs = vertex_set(limit)
			if not loops and len(vs) == 1:
				if n == 1:
					continue
				vs.add(rng.choice([v for v in range(n) if v not in vs]))
			edges.append(UndirectedEdge(vs, labels(Part.UNDIRECTED)))
		if edges and rng.random() < 0.15:
			edges.append(edges[-1])
	vertex_labels = [labels(Part.VERTEX) for _ in range(n)]
	return Graph(n, edges, vertex_labels, Alphabets(*sizes))


def part_index(part: Part) -> int:
	return list(Part).index(part)


def codewords(g: Graph, t: GraphType, configs: list[CodeConfig]) -> dict:
	out = {}
	for config in configs:
		code = GraphCode(t, code_alphabets(g, t), config)
		h = g.as_type(t)
		out[config_name(config)] = {
			"bits": str(code.encode(h)),
			"length": code.length(h),
			"theoretical": real(code.length(h, theoretical=True)),
		}
	return out


def code_alphabets(g: Graph, t: GraphType) -> Alphabets:
	sizes = []
	for part in Part:
		size = g.alphabets.size(part)
		if t.labeling(part) is not Labeling.NONE:
			size = max(size, 1)
		sizes.append(size)
	return Alphabets(*sizes)


def random_graphs() -> dict:
	rng = random.Random(2022)
	all_configs = [
		CodeConfig(cc, "refined", ic) for ic in INTEGER_CODES for cc in COUNT_CODES
	]
	cases = []
	for i in range(160):
		big = i >= 140
		g = random_graph(rng, 40 if big else 7, 60 if big else 9)
		t = g.minimal_type()
		configs = list(all_configs)
		if g.num_vertices <= 6:
			configs.append(CodeConfig(canonical_form="lexmin"))
		if t.multi or not g.edges:
			configs = [c for c in configs if c.count_code.name != "k" or g.edges]
		configs = [c for c in configs if _encodable(g, t, c)]
		cases.append(
			{
				"graph": graph_json(g),
				"minimal_type": type_json(t),
				"codewords": codewords(g, t, configs),
				"general": codewords(g, GraphType.general(), [CodeConfig()]),
			}
		)
	return {
		"description": "Seeded random graphs of every graph type: the minimal type, "
		"and codewords and lengths under the minimal type (several code settings) "
		"and under the general type. Under the general type, the code's alphabets "
		"are the graph's, with at least one label in each part.",
		"graphs": cases,
		"stats": stats_cases(),
		"view_offsets": view_offsets(),
	}


def _encodable(g: Graph, t: GraphType, c: CodeConfig) -> bool:
	try:
		GraphCode(t, code_alphabets(g, t), c).length(g.as_type(t))
	except CodeError:
		return False
	return True


def stats_cases() -> list[dict]:
	"""Lengths from counts alone, for graphs too large to store."""
	rng = random.Random(11)
	types = [
		GraphType(),
		GraphType(directedness=Directedness.DIRECTED, multi=True),
		GraphType(
			directedness=Directedness.MIXED,
			hyper=True,
			vertex_labeling=Labeling.SINGLE,
			undirected_labeling=Labeling.MULTI,
		),
		GraphType.general(),
	]
	cases = []
	for n, nu, nd in [(2000, 5000, 0), (300, 0, 900), (50000, 120000, 3000)]:
		for t in types:
			has_u = t.directedness is not Directedness.DIRECTED
			has_d = t.directedness is not Directedness.UNDIRECTED
			u = nu if has_u else 0
			d = nd if has_d else 0
			if not has_u and not d:
				d = nu
			if u + d == 0:
				continue
			size = 40
			label_sizes = {}
			for part, count in (
				(Part.VERTEX, n),
				(Part.UNDIRECTED, u),
				(Part.DIRECTED, d),
			):
				labeling = t.labeling(part)
				if labeling is Labeling.NONE or not count:
					label_sizes[part] = ((0, count),) if count else ()
				elif labeling is Labeling.SINGLE:
					label_sizes[part] = ((1, count),)
				else:
					a = rng.randint(1, count)
					label_sizes[part] = tuple(
						sorted({(1, a), (rng.randint(2, 9), count - a)})
					)
					label_sizes[part] = tuple(p for p in label_sizes[part] if p[1])
			stats = GraphStats(
				num_vertices=n,
				num_undirected=u,
				num_directed=d,
				ones_plus=u * 2 + d + rng.randint(0, u + d),
				ones_minus=d + rng.randint(0, d) if d else 0,
				label_sizes=label_sizes,
			)
			alphabets = Alphabets(size, size, size)
			for config in (CodeConfig(), CodeConfig(integer_code=INTEGER_CODES[1])):
				code = GraphCode(t, alphabets, config)
				cases.append(
					{
						"type": type_json(t),
						"alphabets": [size, size, size],
						"config": config_name(config),
						"stats": {
							"num_vertices": n,
							"num_undirected": u,
							"num_directed": d,
							"ones_plus": stats.ones_plus,
							"ones_minus": stats.ones_minus,
							"label_sizes": {
								p.value: [list(x) for x in label_sizes[p]] for p in Part
							},
						},
						"length": code.length_of(stats),
						"theoretical": real(code.length_of(stats, theoretical=True)),
					}
				)
	return cases


def view_offsets() -> list[dict]:
	rng = random.Random(5)
	out = []
	for _ in range(40):
		values = [
			rng.choice(list(Directedness)),
			*(rng.random() < 0.5 for _ in range(3)),
			*(rng.choice(list(Labeling)) for _ in range(3)),
		]
		t1 = GraphType(*values)
		t2 = t1 | GraphType(
			rng.choice(list(Directedness)),
			*(rng.random() < 0.5 for _ in range(3)),
			*(rng.choice(list(Labeling)) for _ in range(3)),
		)
		out.append(
			{"from": type_json(t1), "to": type_json(t2), "offset": view_offset(t1, t2)}
		)
	return out


# -- file formats ----------------------------------------------------------------------


def _writes(d: Dataset) -> dict:
	out = {}
	for name, fmt in (
		("itgm", itgm_io.native.format_dataset),
		("labels", lambda d: _format_labels(d)),
		("subdue", itgm_io.subdue.format_subdue),
		("gspan", itgm_io.gspan.format_gspan),
		("edgelist", itgm_io.edgelist.format_edgelist),
	):
		try:
			out[name] = {"text": fmt(d)}
		except GraphError as exc:
			out[name] = {"error": str(exc)}
	return out


def _format_labels(d: Dataset) -> str:
	buf = io.StringIO()
	itgm_io.write_label_maps(d.label_maps, buf)
	return buf.getvalue()


def io_cases() -> dict:
	docs = ROOT / "docs" / "examples"
	cli = ROOT / "tests" / "itgm" / "cli" / "examples"
	reads = []

	def add(reader: str, path: Path, options: dict, d: Dataset) -> None:
		reads.append(
			{
				"reader": reader,
				"path": rel(path),
				"options": options,
				"dataset": dataset_json(d),
				"writes": _writes(d),
			}
		)

	itgm_files = sorted(docs.glob("*/*.itgm")) + sorted(cli.glob("*.itgm"))
	itgm_files.append(INPUTS / "dataset.itgm")
	for path in itgm_files:
		labels = path.with_suffix(".labels")
		options = {"labels": rel(labels)} if labels.exists() else {}
		d = itgm_io.read_dataset(path, labels=labels if labels.exists() else None)
		add("itgm", path, options, d)
	for name, options in (
		("sample.g", {}),
		("sample.g", {"negative": True}),
		("sample.g", {"e_directed": False}),
		("single.g", {}),
	):
		add(
			"subdue",
			INPUTS / name,
			options,
			itgm_io.read_subdue(INPUTS / name, **options),
		)
	add(
		"gspan",
		INPUTS / "sample.gspan",
		{},
		itgm_io.read_gspan(INPUTS / "sample.gspan"),
	)
	for name, options in (
		("sample.edges", {}),
		("sample.edges", {"directed": True}),
		("labeled.csv", {}),
	):
		add(
			"edgelist",
			INPUTS / name,
			options,
			itgm_io.read_edgelist(INPUTS / name, **options),
		)
	add("tu", INPUTS / "TOY", {}, itgm_io.read_tudataset(INPUTS / "TOY"))
	return {
		"description": "Files in each format, the dataset each holds, and what each "
		"writer writes for that dataset (or the error it raises); and .instances "
		"files for one data graph and pattern, with the text written for the "
		"instances they hold, or the error.",
		"reads": reads,
		"errors": read_errors(),
		"instances": instance_files(),
	}


# Malformed inputs read from a stream (named "<stream>"), and the error message.
BAD_INPUTS = {
	"itgm": [
		"",
		"itgm graph 2\n",
		"hello\n",
		"itgm graph 1\nalphabets 1 1\ngraph 1\n",
		"itgm graph 1\ngraph 2\nu 0 2\n",
		"itgm graph 1\ngraph 2\nu 0 1 : 0 : 1\n",
		"itgm graph 1\ngraph 2\nu 0 1 :\n",
		"itgm graph 1\ngraph 2\nd 0 1\n",
		"itgm graph 1\ngraph 2\nd 0 -> \n",
		"itgm graph 1\ngraph 2\nu 0 -> 1\n",
		"itgm graph 1\ngraph 2\nv 1 0\n",
		"itgm graph 1\ngraph 2\nv 0 0\n",
		"itgm graph 1\ngraph 2\nv 0 0\nv 1\n",
		"itgm graph 1\ngraph 2\ngraph 1\n",
		"itgm graph 1\ngraph 0\n",
		"itgm graph 1\ngraph x\n",
		"itgm graph 1\nu 0 1\n",
		"itgm graph 1\ngraph 2\nq 0\n",
		"itgm graph 1\n",
		"itgm graph 1\nalphabets 1 0 0\ngraph 1\nv 0 3\n",
		"itgm graph 1\ngraph 1\nalphabets 1 0 0\n",
	],
	"labels": [
		"",
		"itgm labels 2\n",
		"itgm labels 1\n0 C\n",
		"itgm labels 1\n[vertex]\n1 C\n",
		"itgm labels 1\n[vertex]\n0\n",
		"itgm labels 1\n[edges]\n",
		"itgm labels 1\n[vertex\n",
		"itgm labels 1\n[vertex]\n[vertex]\n",
		"itgm labels 1\n[vertex]\n0 C\n1 C\n",
	],
	"subdue": [
		"",
		"v 1 C\nv 3 C\n",
		"v 1 C\nu 1 2 x\n",
		'v 1 "open\n',
		"v 1 C\\",
		"XP x\n",
		"v 1\n",
		"w 1 2\n",
		"XN\nv 1 C\n",
		"XP\n",
	],
	"gspan": [
		"v 0 1\n",
		"t 0\n",
		"t # 0\nv 1 a\n",
		"t # 0\nv 0 a\ne 0 1 b\n",
		"t # 0\nt # 1\nv 0 a\n",
		"t # 0\nv 0 a\nt # -1\nv 0 a\n",
		"t # 0\nx\n",
	],
	"edgelist": [
		"",
		"# only comments\n",
		"1 2 3 4\n",
	],
}


def read_errors() -> list[dict]:
	readers = {
		"itgm": itgm_io.read_dataset,
		"labels": itgm_io.read_label_maps,
		"subdue": itgm_io.read_subdue,
		"gspan": itgm_io.read_gspan,
		"edgelist": itgm_io.read_edgelist,
	}
	out = []
	for fmt, texts in BAD_INPUTS.items():
		for text in texts:
			try:
				readers[fmt](io.StringIO(text))
			except GraphError as exc:
				out.append({"reader": fmt, "text": text, "error": str(exc)})
			else:
				raise AssertionError(f"no error reading {fmt}: {text!r}")
	return out


INSTANCE_FILES = [
	"",
	"i 0 1 2 3\n",
	*(
		f"itgm instances 1\n{rest}"
		for rest in (
			"",
			"i 0 1 2 3 : 1 2 3 4\ni 7 8 9 10 : 10 11 12 13\n",
			"\n# two\ni 0 1 2 3 # first\ni 7 8 9 10",
			"i 0 1 2 3:1 2 3 4\r\ni 4 5 2 3\r\n",
			"x 0\n",
			"graph 0\ni 0 1 2 3\n",
			"i 0 1 a 3\n",
			"i 0 1 2 3 :\n",
			"i 0 1 2 3 : 1 : 2\n",
			"i 0 1 2 3 : 1 2 3 -4\n",
			"i 0 1 2 99\n",
			"i 0 1 2\n",
			"i 0 1 2 : 1 2 3 4\n",
			"i 0 1 2 3 : 1 2 3\n",
			"i 0 1 2 4\n",
			"i 0 1 2 0 : 1 2 3 4\n",
			"i 0 1 2 3 : 1 2 3 5\n",
			"i 0 1 2 3 : 1 2 3 99\n",
			"i 0 1 2 3\ni 0 2 1 3 : 2 1 4 3\n",
		)
	),
]


# Read as the instances in a collection of twice the same graph.
COLLECTION_FILES = [
	"",
	*(
		f"itgm instances 1\n{rest}"
		for rest in (
			"",
			"graph 1\ni 0 1 2 3\n",
			"graph 1\ni 7 8 9 10 # last\n\ngraph 0\ni 0 1 2 3\ngraph 1\ni 0 1 2 3",
			"i 0 1 2 3\n",
			"graph\n",
			"graph 0 1\n",
			"graph 2\n",
			"graph -1\n",
			"graph x\n",
			"graph : 0\n",
			"graph 0\ni 0 1 2 99\n",
			"graph 1\ni 0 1 2 4\n",
		)
	),
]


def instance_files() -> dict:
	data, pattern = thesis_data(), thesis_pattern()
	cases = []
	for text in INSTANCE_FILES:
		try:
			found = itgm_io.read_instances(io.StringIO(text), data, pattern)
		except GraphError as exc:
			cases.append({"text": text, "error": str(exc)})
		else:
			buf = io.StringIO()
			itgm_io.write_instances(found, buf)
			cases.append({"text": text, "written": buf.getvalue()})
	collections = []
	for text in COLLECTION_FILES:
		try:
			found = itgm_io.read_collection_instances(
				io.StringIO(text), [data, data], pattern
			)
		except GraphError as exc:
			collections.append({"text": text, "error": str(exc)})
		else:
			buf = io.StringIO()
			itgm_io.write_collection_instances(found, buf)
			collections.append({"text": text, "written": buf.getvalue()})
	return {
		"data": itgm_io.native.format_dataset(Dataset(data)),
		"pattern": itgm_io.native.format_dataset(Dataset(pattern)),
		"cases": cases,
		"collections": collections,
	}


# -- command-line tools ----------------------------------------------------------------


def cli_arguments() -> list[tuple[list[str], str]]:
	"""Command lines (run from the repository root) and their standard input."""
	docs = ROOT / "docs" / "examples"
	cli = ROOT / "tests" / "itgm" / "cli" / "examples"
	files = [rel(p) for p in sorted(docs.glob("*/*.itgm")) + sorted(cli.glob("*.itgm"))]
	cases: list[tuple[list[str], str]] = []
	for f in files:
		cases += [
			(["info", f], ""),
			(["encode", f], ""),
			(["encode", f, "--parts"], ""),
			(["length", f], ""),
			(["length", f, "--exact"], ""),
			(["length", f, "--theoretical", "--precision", "6"], ""),
			(["encode", f, "--general"], ""),
			(["length", f, "--mixed", "--vertex-labels", "multi"], ""),
			(["encode", f, "--integer-code", "gamma", "--count-code", "k"], ""),
			(["encode", f, "--integer-code", "omega", "--count-code", "k+1"], ""),
			(["convert", f, "-", "--to", "subdue"], ""),
			(["convert", f, "-", "--to", "gspan"], ""),
			(["convert", f, "-", "--to", "edgelist"], ""),
			(["convert", f, "-"], ""),
		]
		if "toy" not in f:
			cases.append((["encode", f, "--canonical", "lexmin"], ""))
	dataset = rel(INPUTS / "dataset.itgm")
	cases += [
		(["info", dataset], ""),
		(["encode", dataset], ""),
		(["encode", dataset, "--parts"], ""),
		(["length", dataset], ""),
		(["length", dataset, "--graph", "2"], ""),
		(["encode", dataset, "--graph", "1", "--parts"], ""),
		(["encode", dataset, "--graph", "3"], ""),
		(["encode", dataset, "--graph=-1"], ""),
		(["convert", dataset, "-", "--to", "subdue"], ""),
		(["info", rel(INPUTS / "sample.g")], ""),
		(["info", rel(INPUTS / "sample.g"), "--negative"], ""),
		(["convert", rel(INPUTS / "sample.g"), "-"], ""),
		(["encode", rel(INPUTS / "sample.gspan")], ""),
		(["convert", rel(INPUTS / "sample.gspan"), "-", "--to", "gspan"], ""),
		(["length", rel(INPUTS / "sample.edges")], ""),
		(["info", rel(INPUTS / "sample.edges"), "--edgelist-directed"], ""),
		(["convert", rel(INPUTS / "labeled.csv"), "-"], ""),
		(["info", rel(INPUTS / "TOY")], ""),
		(["encode", rel(INPUTS / "TOY"), "--from", "tu"], ""),
		(["convert", rel(INPUTS / "TOY"), "-", "--to", "edgelist"], ""),
		(["info", "-"], "itgm graph 1\ngraph 3\nu 0 1\nd 1 -> 2\n"),
		(["encode", "-", "--from", "subdue"], "v 1 a\nv 2 b\nu 1 2 x\n"),
		(["length", "-", "--from", "gspan"], "t # 0\nv 0 a\nv 1 a\ne 0 1 b\n"),
		(["info", "-", "--from", "edgelist"], "a b\nb c\n"),
		(["info", "-"], "itgm graph 1\ngraph 2\nu 0 5\n"),
		(["info", "-"], "not a graph\n"),
		(["info", "-", "--labels", "x.labels", "--from", "gspan"], "t # 0\nv 0 a\n"),
		(["info", "-", "--from", "tu"], ""),
		(["info", "missing.itgm"], ""),
		(["info", "graph.xyz"], ""),
		(["convert", files[0], "out.xyz"], ""),
		(["convert", files[0], "-", "--to", "edgelist", "--out-labels", "x"], ""),
		(["convert", rel(INPUTS / "dataset.itgm"), "-", "--to", "edgelist"], ""),
		(["convert", rel(INPUTS / "dataset.itgm"), "-", "--to", "gspan"], ""),
	]
	g = rel(docs / "graph" / "graph.itgm")
	word = "0111001110011100100001000010110110111101"
	cases += [
		(["decode", word, "--alphabets", "0,0,0"], ""),
		(["decode", word, "--alphabets", "0, 0 ,0"], ""),
		(["decode", word, word, "--alphabets", "0,0,0"], ""),
		(["decode", "--alphabets", "0,0,0"], f"# a comment\n{word}\n\n0111 0011\n"),
		(["decode", "--alphabets", "0,0,0", "--input", "-"], f"{word}\n"),
		(["decode", word, "--alphabets", "0,0,0", "--to", "subdue"], ""),
		(["decode", word, "--alphabets", "0,0,0", "--to", "edgelist"], ""),
		(["decode", "0101", "--alphabets", "0,0,0"], ""),
		(["decode", word + "1", "--alphabets", "0,0,0"], ""),
		(["decode", word, "0101", "--alphabets", "0,0,0"], ""),
		(["decode", "01x", "--alphabets", "0,0,0"], ""),
		(["decode", "--alphabets", "0,0,0"], ""),
		(["decode", word, "--alphabets", "0,0,0", "--input", "x"], ""),
		(["decode", "--alphabets", "0,0,0", "--input", "missing.txt"], ""),
		(["decode", word, "--alphabets", "0,0,0", "-o", "x.unknown"], ""),
		(["decode", word, "--alphabets", "0,0,0", "--to", "tu"], ""),
		(["decode", word, "--alphabets", "0,0,0", "--labels", "missing.labels"], ""),
		(["decode", word, "--alphabets", "1,0,0", "--vertex-labels", "single"], ""),
		(["decode", word, "--alphabets", "0,0,0", "--general"], ""),
		(["length", g, "--mixed", "--vertex-labels", "multi", "--exact"], ""),
		(["length", g, "--alphabets", "2,3,4", "--vertex-labels", "single"], ""),
		(["encode", g, "--alphabets", "0,0,0", "--vertex-labels", "single"], ""),
		(["encode", g, "--directed"], ""),
		(["encode", g, "--directed", "--loops", "--hyper", "--multi"], ""),
		(["length", g, "--prec", "1"], ""),
	]
	cases += compression_arguments()
	cases += mining_arguments()
	# Command-line errors: only the exit status is compared.
	cases += [
		([], ""),
		(["frobnicate"], ""),
		(["encode"], ""),
		(["encode", g, "--integer-code", "zeta"], ""),
		(["encode", g, "--alphabets", "1,2"], ""),
		(["encode", g, "--graph", "x"], ""),
		(["length", g, "--exact", "--theoretical"], ""),
		(["length", g, "--precision", "-1"], ""),
		(["length", g, "--precision"], ""),
		(["encode", g, "--bogus"], ""),
		(["decode", word], ""),
		(["encode", g, "--parts=yes"], ""),
		(["convert", g], ""),
		(["score", g], ""),
		(["score", g, g, "--limit", "-1"], ""),
		(["score", g, g, "--mode", "most"], ""),
		(["compress", g, g, "--mode", "all"], ""),
		(["compress", g, g, "--method", "best"], ""),
		(["compress", g, g, "--theoretical"], ""),
		(["decompress", word, "--alphabets", "0,0,0"], ""),
		(["decompress", word, "--pattern", g], ""),
		(["instances", g, g, "--max-instances", "x"], ""),
		(["instances", g, g, "--pattern-graph", "x"], ""),
		(["mine", g, "--top", "-1"], ""),
		(["mine", g, "--max-disk", "lots"], ""),
		(["mine", g, "--max-disk", "0"], ""),
		(["mine", g, "--max-disk", "1__0KB"], ""),
		(["mine", g, "--selection", "best"], ""),
		(["mine", g, g], ""),
		(["results"], ""),
		(["results", "print", "x"], ""),
		(["results", "info"], ""),
		(["results", "info", "x", "3"], ""),
		(["results", "show", "x"], ""),
		(["results", "show", "x", "y"], ""),
		(["results", "list", "x", "--sort", "name"], ""),
	]
	return cases


def compression_arguments() -> list[tuple[list[str], str]]:
	"""Command lines of ``score``, ``compress``, ``decompress`` and ``instances``."""
	docs = ROOT / "docs" / "examples"
	cli = ROOT / "tests" / "itgm" / "cli" / "examples"
	data = rel(docs / "compression-data" / "compression-data.itgm")
	pattern = rel(docs / "compression-pattern" / "compression-pattern.itgm")
	path, labeled = rel(cli / "path.itgm"), rel(cli / "labeled-path.itgm")
	multi = rel(docs / "multigraph" / "multigraph.itgm")
	dataset, subdue = rel(INPUTS / "dataset.itgm"), rel(INPUTS / "sample.g")
	both = [data, pattern]
	rings = [
		rel(cli / "collection" / "rings.itgm"),
		rel(cli / "collection" / "ring.itgm"),
	]
	modes = [m.value for m in Mode]
	cases = [
		(["score", *both], ""),
		(["score", *both, "--mode", "all"], ""),
		(["score", *both, "--mode", "all", "--theoretical", "--precision", "6"], ""),
		(["score", *both, "--general"], ""),
		(["score", *both, "--hyper", "--loops", "--integer-code", "gamma"], ""),
		(["score", *both, "--count-code", "k", "--alphabets", "5,4,9"], ""),
		(["score", *both, "--method", "greedy", "--objective", "size"], ""),
		(["score", *both, "--method", "swaps", "--save-instances", "-"], ""),
		(["score", *both, "--method", "exact", "--limit", "0"], ""),
		(["score", *both, "--limit", "0"], ""),
		(["score", *both, "--limit", "9" * 30], ""),
		(["score", *both, "--no-select"], ""),
		(["score", *both, "--max-instances", "2"], ""),
		(["score", *both, "--max-instances", "3"], ""),
		(["score", *both, "--mode", "all", "--save-instances", "x"], ""),
		(["score", *both, "--instances", "missing.instances"], ""),
		(["score", *both, "--pattern-graph", "1"], ""),
		(["score", data, "-"], (ROOT / pattern).read_text(encoding="utf-8")),
		(["score", "-", "-"], ""),
		(["score", data, "missing.itgm"], ""),
		(["score", data, path], ""),
		(["score", data, subdue], ""),
		(["score", path, path], ""),
		(["score", path, path, "--no-select"], ""),
		(["score", path, path, "--vertex-labels", "single"], ""),
		(["score", path, labeled], ""),
		(["score", path, labeled, "--alphabets", "2,2,0"], ""),
		(["score", labeled, path], ""),
		(["score", multi, path], ""),
		(["score", dataset, path], ""),
		(["score", dataset, dataset, "--graph", "0", "--pattern-graph", "0"], ""),
		(["score", dataset, dataset, "--graph", "0"], ""),
		(["score", dataset, dataset, "--graph", "0", "--instances", "x"], ""),
		(["score", dataset, dataset, "--graph", "5"], ""),
		(["score", subdue, "-", "--graph", "0", "--pattern-from", "gspan"], "t # 0\n"),
		(["instances", *both], ""),
		(["instances", *both, "--max-instances", "2"], ""),
		(["instances", *both, "--general"], ""),
		(["instances", path, path], ""),
		(["instances", multi, "-"], "itgm graph 1\ngraph 2\nu 0 1\n"),
		(["instances", multi, "-"], "itgm graph 1\ngraph 1\n"),
		(["instances", dataset, dataset, "--graph", "0"], ""),
		(["compress", *both, "--save-graph", "-"], ""),
		(["score", *rings], ""),
		(["score", *rings, "--mode", "all"], ""),
		(["score", *rings, "--mode", "all", "--theoretical"], ""),
		(["score", *rings, "--general"], ""),
		(["score", *rings, "--objective", "size", "--method", "swaps"], ""),
		(["score", *rings, "--no-select", "--save-instances", "-"], ""),
		(["score", *rings, "--max-instances", "1"], ""),
		(["score", *rings, "--graph", "1"], ""),
		(["score", rings[0], "-"], "itgm graph 1\nalphabets 4 1 0\ngraph 1\nv 0 0\n"),
		(["score", dataset, dataset, "--pattern-graph", "0"], ""),
		(["instances", *rings], ""),
		(["compress", *rings, "--save-graph", "-"], ""),
		(["compress", *both, "--save-instances", "-"], ""),
		(["compress", *both, "--save-graph", "x.unknown"], ""),
		(["compress", *both, "--canonical", "lexmin"], ""),
		(["compress", *both, "--no-select"], ""),
	]
	flags = "--mixed --multi --vertex-labels single".split()
	flags += "--undirected-labels single --directed-labels single".split()
	flags += ["--alphabets", "3,1,3"]
	names = ["--labels", data.replace(".itgm", ".labels")]
	for mode in modes:
		compress = ["compress", *both, "--mode", mode]
		word = run_cli(compress, "")["stdout"].strip()
		rebuild = ["decompress", "--pattern", pattern, "--mode", mode, *flags, *names]
		cases += [
			(compress, ""),
			([*compress, "--general", "--integer-code", "omega"], ""),
			([*rebuild, word], ""),
			([*rebuild, "--to", "subdue"], f"# compressed\n{word}\n"),
		]
		if mode == "lossless":
			plain = [x for x in rebuild if x not in names]
			untyped = ["decompress", "--pattern", pattern]
			cases += [
				([*plain, word], ""),
				([*rebuild, word + "0"], ""),
				([*rebuild, word, word[:-1]], ""),
				([*rebuild, word, word], ""),
				([*rebuild, "012"], ""),
				([*untyped, word, "--alphabets", "3,1,3"], ""),
				([*untyped, word, "--alphabets", "0,0,0"], ""),
				(["decompress", "--pattern", "-", "--alphabets", "3,1,3"], ""),
			]
	for mode in modes:
		collection = ["compress", *rings, "--mode", mode]
		word = run_cli(collection, "")["stdout"].strip()
		rebuild_all = ["decompress", "--pattern", rings[1], "--mode", mode]
		rebuild_all += "--vertex-labels single --undirected-labels single".split()
		rebuild_all += ["--alphabets", "4,1,0", "--graphs"]
		cases += [
			(collection, ""),
			([*collection, "--general"], ""),
			([*rebuild_all, "4", word], ""),
			([*rebuild_all, "4", word, word[:-1]], ""),
			([*rebuild_all, "3", word], ""),
			([*rebuild_all, "0", word], ""),
		]
	return cases


def mining_arguments() -> list[tuple[list[str], str]]:
	"""Command lines of ``mine`` and ``results`` that need no folder; the others are in
	``mining/folders.json``."""
	docs = ROOT / "docs" / "examples"
	data = rel(docs / "compression-data" / "compression-data.itgm")
	graph, subdue = rel(docs / "graph" / "graph.itgm"), rel(INPUTS / "sample.g")
	examples = ROOT / "tests" / "itgm" / "cli" / "examples"
	rings = rel(examples / "collection" / "rings.itgm")
	return [
		(["mine", data], ""),
		(["mine", data, "--top", "3", "--max-size", "3"], ""),
		(["mine", data, "--theoretical", "--precision", "1"], ""),
		(["mine", data, "--mode", "collapsing", "--min-instances", "3"], ""),
		(["mine", data, "--selection", "exact", "--duplicates", "lookup"], ""),
		(["mine", data, "--automorphisms", "lookup", "--integer-code", "omega"], ""),
		(["mine", data, "--general", "--max-size", "2"], ""),
		(["mine", data, "--alphabets", "9,9,9", "--max-size", "2"], ""),
		(["mine", data, "--alphabets", "0,0,0"], ""),
		(["mine", data, "--search", "beam", "--beam-width", "1"], ""),
		(["mine", data, "--search", "beam", "--top", "3"], ""),
		(["mine", data, "--search", "beam", "--beam-width", "0"], ""),
		(["mine", data, "--search", "deep"], ""),
		(["mine", data, "--beam-width", "3"], ""),
		(["mine", data, "--rescore", "1", "--top", "2"], ""),
		(["mine", data, "--rescore", "0"], ""),
		(["mine", data, "--rescore", "3", "--selection", "auto"], ""),
		(["mine", data, "--search", "best-first", "--max-patterns", "30"], ""),
		(["mine", data, "--search", "depth-first", "--max-size", "3"], ""),
		(["mine", data, "--search", "depth-first", "--max-patterns", "5"], ""),
		(["mine", "--resume", "missing", "--max-patterns", "3"], ""),
		(["mine", data, "--max-patterns", "3"], ""),
		(["mine", data, "--search", "random", "--max-patterns", "40"], ""),
		(["mine", data, "--search", "random", "--seed", "7", "--draws", "1"], ""),
		(["mine", data, "--search", "random", "--draws", "0"], ""),
		(["mine", data, "--seed", "7"], ""),
		(["mine", graph], ""),
		(["mine", subdue], ""),
		(["mine", subdue, "--graph", "0", "--max-size", "2"], ""),
		(["mine", rings], ""),
		(["mine", rings, "--min-graphs", "2", "--top", "2"], ""),
		(["mine", rings, "--min-graphs", "3"], ""),
		(["mine", rings, "--graph", "1", "--min-graphs", "2"], ""),
		(["mine", rings, "--graph", "1"], ""),
		(["mine", rings, "--min-graphs", "0"], ""),
		(["mine", rings, "--search", "best-first", "--max-size", "3"], ""),
		(["mine", rings, "--theoretical", "--mixed"], ""),
		(["mine", "-"], "itgm dataset 1\ngraph 2\nv 0 1\ngraph 1\n"),
		(["mine", "-"], "itgm graph 1\ngraph 2\nu 0 1\n"),
		(["mine", "missing.itgm"], ""),
		(["mine"], ""),
		(["mine", data, "--top", "0"], ""),
		(["mine", data, "--min-instances", "0"], ""),
		(["mine", data, "--resume", "x"], ""),
		(["mine", "--resume", "x", "--extension-graph", "--top", "3"], ""),
		(["mine", "--resume", "missing"], ""),
		(["mine", data, "--extension-graph"], ""),
		(["mine", data, "--max-disk", "1_0.5e1 kb"], ""),
		(["mine", data, "-o", "docs"], ""),
		(["results", "info", "missing"], ""),
		(["results", "combine", "docs"], ""),
		(["results", "check", "docs"], ""),
	]


def run_cli(argv: list[str], stdin: str) -> dict:
	import os

	from tests.itgm.cli.run import run

	old = Path.cwd()
	os.chdir(ROOT)
	try:
		result = run(argv, stdin)
	finally:
		os.chdir(old)
	case = {"args": argv, "stdin": stdin, "status": result.status}
	if result.status != 2:
		case["stdout"] = result.out
		case["stderr"] = result.err
	return case


def cli_cases() -> dict:
	return {
		"description": "Command lines of the itgm tool, run from the repository root, "
		"with their standard input, exit status, and output. For status 2 (a bad "
		"command line) only the status is given, since the usage text differs.",
		"cases": [run_cli(argv, stdin) for argv, stdin in cli_arguments()],
	}


# -- writing ---------------------------------------------------------------------------

FILES: dict[str, Callable[[], dict]] = {
	"codes/integers.json": integers,
	"codes/subsets.json": subsets,
	"codes/random_graphs.json": random_graphs,
	"compression/examples.json": compression_vectors.examples,
	"compression/random_graphs.json": compression_vectors.random_graphs,
	"compression/collections.json": compression_vectors.collections,
	"compression/instances.json": compression_vectors.instances,
	"compression/selection.json": compression_vectors.selection,
	"mining/searches.json": mining_vectors.searches,
	"mining/collections.json": mining_vectors.collections,
	"mining/symmetries.json": mining_vectors.symmetries,
	"mining/folders.json": mining_vectors.folders,
	"itgad/anomalies.json": itgad_vectors.anomalies,
	"itgad/cli.json": itgad_vectors.cli,
	"io/cases.json": io_cases,
	"cli/cases.json": cli_cases,
}


def dumps(data: dict) -> str:
	return json.dumps(data, indent="\t", ensure_ascii=False) + "\n"


def main() -> None:
	for name, build in FILES.items():
		(VECTORS / name).write_text(dumps(build()), encoding="utf-8", newline="\n")


if __name__ == "__main__":
	main()
