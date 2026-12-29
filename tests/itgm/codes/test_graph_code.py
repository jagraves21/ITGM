"""Tests for src/itgm/codes/graph_code.py."""

import json
import random
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm import (
	Alphabets,
	DirectedEdge,
	Directedness,
	Graph,
	GraphType,
	Labeling,
	Part,
	UndirectedEdge,
)
from itgm.codes.bits import BitReader, Bits, BitWriter
from itgm.codes.canonical import CANONICAL_FORMS, canonical_graph, relabel
from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode, decode, encode, length, view_offset
from itgm.codes.integers import INTEGER_CODES, EliasGamma
from itgm.codes.matrix import COUNT_CODES, K
from itgm.codes.subsets import rank_subset
from itgm.errors import CodeError, DecodeError, GraphTypeError
from tests.itgm.codes import thesis
from tests.strategies import graphs

CONFIGS = [
	CodeConfig(c, form, i)
	for c in COUNT_CODES
	for form in CANONICAL_FORMS
	for i in INTEGER_CODES
]
config_ids = [
	f"{c.count_code.name}-{c.canonical_form}-{c.integer_code.name}" for c in CONFIGS
]
# The thesis's code as corrected in Errata A, and as printed (k sent as is).
LEXMIN = CodeConfig(canonical_form="lexmin", integer_code=EliasGamma())
LEXMIN_GAMMA_K = CodeConfig(K(), "lexmin", EliasGamma())
D, L = Directedness, Labeling


def incidence(g: Graph) -> tuple[str, str]:
	"""I+ and I- (directed columns only) of ``g`` as row-major bit strings."""
	nd = len(g.directed_edges())
	plus = "".join(
		"1" if v in (e.vertices if isinstance(e, UndirectedEdge) else e.head) else "0"
		for v in range(g.num_vertices)
		for e in g.edges
	)
	directed = [g.edges[i] for i in g.directed_edges()]
	minus = "".join(
		"1" if v in e.tail else "0" for v in range(g.num_vertices) for e in directed
	)
	assert len(minus) == g.num_vertices * nd
	return plus, minus


def rank(bits: str) -> int:
	return rank_subset([i for i, x in enumerate(bits) if x == "1"], len(bits))


# -- the thesis's Chapter 6 examples ----------------------------------------------

# Canonical I+ and I- and their ranks, as printed in the thesis.
THESIS_MATRICES = {
	"simple": ("001010101110", 810, "", None),
	"directed": ("000001010100", 191, "100010000001", 33),
	"mixed": ("001001010010101000110100", 956_053, "100001010000", 35),
	"hypergraph": ("000100010010010010101011", 1_124_720, "", None),
	"multigraph": ("0001001111001110", 12_271, "", None),
}


@pytest.mark.parametrize("name", THESIS_MATRICES)
def test_thesis_canonical_matrices_and_ranks(name):
	plus, plus_rank, minus, minus_rank = THESIS_MATRICES[name]
	c = canonical_graph(thesis.EXAMPLES[name](), "lexmin")
	assert incidence(c) == (plus, minus)
	assert rank(plus) == plus_rank
	if minus:
		assert rank(minus) == minus_rank


# Every Chapter 6 codeword as corrected in Errata A: k is sent as gamma(k - n + 1),
# the library default, and the canonical form is the smallest incidence matrix
# ("lexmin"). Each Gamma is the count code, then the rank.
THESIS_CODEWORDS = {
	"simple": "00100 00100 [00100 1100101010]",
	"directed": "00100 00100 [1 10111111] [1 00100001]",
	"mixed": "00100 00100 00100 [00100 011101001011010010101] [1 00100011]",
	"hypergraph": "00110 00101 [00110 100010010100101110000]",
	"multigraph": "00100 00101 [00101 10111111101111]",
	"labeled_mixed": (
		"00100 00100 00100 [00100 011101001011010010101] [1 00100011] 1001 100"
	),
	"labeled_simple": "00100 00100 [00100 1100101010] 0110 100",
}

# The codewords as printed, which send k as gamma(k). They reproduce exactly, apart
# from errata 6.1 (the simple graphs print gamma(9) for k = 6).
PRINTED_CODEWORDS = {
	"directed": "00100 00100 011 10111111 011 00100001",
	"mixed": "00100 00100 00100 0001001 011101001011010010101 011 00100011",
	"hypergraph": "00110 00101 0001001 100010010100101110000",
	"multigraph": "00100 00101 0001000 10111111101111",
	"labeled_mixed": (
		"00100 00100 00100 0001001 011101001011010010101 011 00100011 1001 100"
	),
}


def _bits(s: str) -> Bits:
	return Bits.from_str(s.replace("[", "").replace("]", ""))


@pytest.mark.parametrize("name", THESIS_CODEWORDS)
def test_corrected_thesis_codewords(name):
	g = thesis.EXAMPLES[name]()
	expected = _bits(THESIS_CODEWORDS[name])
	code = GraphCode(g.minimal_type(), g.alphabets, LEXMIN)
	assert code.encode(g) == expected
	assert code.length(g) == len(expected)
	assert code.decode(expected) == canonical_graph(g, "lexmin")


@pytest.mark.parametrize("name", PRINTED_CODEWORDS)
def test_printed_thesis_codewords_with_gamma_k(name):
	g = thesis.EXAMPLES[name]()
	assert encode(g, config=LEXMIN_GAMMA_K) == _bits(PRINTED_CODEWORDS[name])


def test_thesis_directed_viewed_as_mixed():
	# gamma(|E|+1) = gamma(1) = 1 is inserted after gamma(|V|): one more bit.
	g = thesis.directed()
	mixed = replace(g.minimal_type(), directedness=D.MIXED)
	assert encode(g, mixed, LEXMIN) == _bits("00100 1 00100 [1 10111111] [1 00100001]")


def test_thesis_observations():
	# The five view offsets listed at the end of Chapter 6, on the mixed example.
	t = thesis.mixed().minimal_type()
	assert view_offset(replace(t, directedness=D.UNDIRECTED), t) == 1
	assert view_offset(replace(t, directedness=D.DIRECTED), t) == 1
	assert view_offset(t, replace(t, multi=True)) == 0
	labeled = replace(
		t,
		vertex_labeling=L.SINGLE,
		undirected_labeling=L.SINGLE,
		directed_labeling=L.SINGLE,
	)
	multi = replace(
		t,
		vertex_labeling=L.MULTI,
		undirected_labeling=L.MULTI,
		directed_labeling=L.MULTI,
	)
	assert view_offset(t, labeled) == 0
	assert view_offset(labeled, multi) == 3
	# Errata 6.16: unlabeled to multi-labeled is 3 bits too, not 0, because
	# gamma(1) is still sent for each labeled part.
	assert view_offset(t, multi) == 3
	g = thesis.mixed()
	assert length(g.as_type(multi), multi) == length(g) + 3


def test_thesis_multi_labels_of_an_empty_part():
	# Errata 6.15: max |phi| over a part with no edges is 1, so the part is gamma(1).
	g = Graph(2, [], [frozenset({0, 1}), frozenset({1})], Alphabets(2, 1, 1))
	t = replace(GraphType.general(), hyper=False, multi=False, loops=False)
	parts = dict(GraphCode(t, g.alphabets).parts(g.as_type(t)))
	assert str(parts["undirected labels"]) == "1"
	assert str(parts["directed labels"]) == "1"


def test_thesis_simple_default_and_view_as_mixed():
	g = thesis.simple()
	assert encode(g, config=LEXMIN) == Bits.from_str("00100 00100 00100 1100101010")
	assert length(g) == 25
	mixed = replace(g.minimal_type(), directedness=D.MIXED)
	assert length(g, mixed) == 26


def test_parts_are_named():
	names = [
		n
		for n, _ in GraphCode(GraphType.general(), Alphabets(1, 1, 1)).parts(
			thesis.mixed().as_type(GraphType.general())
		)
	]
	assert names == [
		"vertex count",
		"undirected edge count",
		"directed edge count",
		"I+",
		"I-",
		"vertex labels",
		"undirected labels",
		"directed labels",
	]


# -- shared test vectors -----------------------------------------------------------


def load_vectors(vectors_dir):
	return json.loads((vectors_dir / "codes" / "thesis_examples.json").read_text())


def graph_from_json(data) -> Graph:
	edges = []
	for e in data["edges"]:
		if "vertices" in e:
			edges.append(UndirectedEdge(e["vertices"], e["labels"]))
		else:
			edges.append(DirectedEdge(e["tail"], e["head"], e["labels"]))
	return Graph(
		data["num_vertices"],
		edges,
		data["vertex_labels"],
		Alphabets(*data["alphabets"]),
	)


def type_from_json(data) -> GraphType:
	return GraphType(
		directedness=D[data["directedness"]],
		hyper=data["hyper"],
		multi=data["multi"],
		loops=data["loops"],
		vertex_labeling=L[data["vertex_labeling"]],
		undirected_labeling=L[data["undirected_labeling"]],
		directed_labeling=L[data["directed_labeling"]],
	)


def test_shared_vectors(vectors_dir):
	data = load_vectors(vectors_dir)
	by_name = {
		f"{c.integer_code.name} {c.count_code.name} {c.canonical_form}": c
		for c in CONFIGS
	}
	assert data["examples"]
	for ex in data["examples"]:
		g = graph_from_json(ex["graph"])
		assert g == thesis.EXAMPLES[ex["name"]]()
		t = type_from_json(ex["type"])
		assert set(ex["codewords"]) == set(by_name)
		for name, expected in ex["codewords"].items():
			config = by_name[name]
			code = GraphCode(t, g.alphabets, config)
			assert str(code.encode(g)) == expected["bits"], (ex["name"], name)
			assert code.length(g) == expected["length"]
			assert code.length(g, theoretical=True) == pytest.approx(
				expected["theoretical"]
			)
			decoded = code.decode(Bits(expected["bits"]))
			assert decoded == canonical_graph(g, config.canonical_form)


# -- properties over random graphs -------------------------------------------------


@pytest.mark.parametrize("config", CONFIGS, ids=config_ids)
@given(graphs())
def test_round_trip(config, g):
	code = GraphCode(g.minimal_type(), g.alphabets, config)
	bits = code.encode(g)
	h = code.decode(bits)
	assert h == canonical_graph(g, config.canonical_form)
	assert code.encode(h) == bits
	assert len(bits) == code.length(g)
	assert code.length(g, theoretical=True) <= len(bits) + 1e-9


@pytest.mark.parametrize("config", CONFIGS, ids=config_ids)
@given(graphs(), st.integers(0, 2**32))
def test_general_type_round_trip_and_invariance(config, g, seed):
	t = GraphType.general()
	g = g.as_type(t)
	code = GraphCode(t, g.alphabets, config)
	rng = random.Random(seed)
	vs, es = list(range(g.num_vertices)), list(range(len(g.edges)))
	rng.shuffle(vs)
	rng.shuffle(es)
	assert code.encode(relabel(g, vs, es)) == code.encode(g)
	assert code.decode(code.encode(g)) == canonical_graph(g, config.canonical_form)


@pytest.mark.parametrize("config", CONFIGS, ids=config_ids)
@given(st.lists(graphs(max_vertices=4, max_edges=4), min_size=1, max_size=4))
def test_concatenated_codewords_decode(config, gs):
	t = GraphType.general()
	gs = [g.as_type(t) for g in gs]
	alphabets = Alphabets(*(max(g.alphabets.size(p) for g in gs) for p in Part))
	gs = [Graph(g.num_vertices, g.edges, g.vertex_labels, alphabets) for g in gs]
	code = GraphCode(t, alphabets, config)
	w = BitWriter()
	for g in gs:
		code.encode_to(w, g)
	r = BitReader(w.bits())
	form = config.canonical_form
	assert [code.decode_from(r) for _ in gs] == [canonical_graph(g, form) for g in gs]
	assert r.at_end()


def _without_unused_alphabets(g: Graph) -> Graph:
	"""``g`` with alphabets sized to the labels it uses (0 for unlabeled parts)."""
	return Graph(g.num_vertices, g.edges, g.vertex_labels)


types = st.builds(
	GraphType,
	directedness=st.sampled_from(D),
	hyper=st.booleans(),
	multi=st.booleans(),
	loops=st.booleans(),
	vertex_labeling=st.sampled_from(L),
	undirected_labeling=st.sampled_from(L),
	directed_labeling=st.sampled_from(L),
)


@pytest.mark.parametrize("config", CONFIGS, ids=config_ids)
@given(graphs(), types, types)
def test_view_offsets_are_constant(config, g, extra1, extra2):
	g = _without_unused_alphabets(g)
	t1 = g.minimal_type() | extra1
	if not g.can_view_as(t1):
		t1 = replace(t1, directedness=D.MIXED)
	t2 = t1 | extra2
	g1, g2 = g.as_type(t1), g.as_type(t2)
	l1 = GraphCode(t1, g1.alphabets, config).length(g1)
	l2 = GraphCode(t2, g2.alphabets, config).length(g2)
	assert l2 - l1 == view_offset(t1, t2)
	th1 = GraphCode(t1, g1.alphabets, config).length(g1, theoretical=True)
	th2 = GraphCode(t2, g2.alphabets, config).length(g2, theoretical=True)
	assert th2 - th1 == pytest.approx(view_offset(t1, t2))


def test_view_offset_table():
	base = GraphType()
	assert view_offset(base, replace(base, directedness=D.MIXED)) == 1
	assert view_offset(base, replace(base, hyper=True, multi=True, loops=True)) == 0
	single = replace(base, vertex_labeling=L.SINGLE, undirected_labeling=L.SINGLE)
	assert view_offset(base, single) == 0
	assert view_offset(single, replace(single, vertex_labeling=L.MULTI)) == 1
	assert view_offset(base, GraphType.general()) == 1 + 3
	with pytest.raises(CodeError):
		view_offset(GraphType.general(), base)


# -- errors ------------------------------------------------------------------------


def test_encode_rejects_wrong_type():
	g = thesis.directed()
	with pytest.raises(GraphTypeError):
		encode(g, GraphType())


def test_encode_rejects_labels_outside_code_alphabet():
	g = thesis.labeled_simple()
	code = GraphCode(g.minimal_type(), Alphabets(1, 2, 0))
	with pytest.raises(CodeError):
		code.encode(g)


def test_decode_errors():
	g = thesis.simple()
	code = GraphCode(g.minimal_type(), g.alphabets)
	bits = str(code.encode(g))
	with pytest.raises(DecodeError):
		code.decode(bits[:-1])  # truncated
	with pytest.raises(DecodeError):
		code.decode(bits + "0")  # leftover bits
	# One vertex, one edge, k = 1: rank among C(1, 1) = 1 has no bits. An I+ with
	# no 1s is impossible with KMinusNPlus1, so use k + 1 and k = 0, in gamma.
	from itgm.codes.matrix import KPlus1

	code = GraphCode(
		GraphType(loops=True),
		Alphabets(),
		CodeConfig(KPlus1(), integer_code=EliasGamma()),
	)
	with pytest.raises(DecodeError, match="empty"):
		code.decode("1" + "010" + "1")  # |V| = 1, |E| = 1, k = 0
	# A hyperedge in a non-hyper type: |V| = 3, |E| = 1, k = 3.
	code = GraphCode(GraphType(), Alphabets(), CodeConfig(integer_code=EliasGamma()))
	with pytest.raises(DecodeError, match="invalid"):
		code.decode("011" + "010" + "011")


def test_decode_function():
	g = thesis.mixed()
	t = g.minimal_type()
	assert decode(encode(g), t, g.alphabets) == canonical_graph(g)
	bits = encode(g, config=LEXMIN_GAMMA_K)
	# The decoder does not depend on the canonical form.
	assert decode(
		bits, t, g.alphabets, CodeConfig(K(), integer_code=EliasGamma())
	) == canonical_graph(g, "lexmin")


def test_default_integer_code_is_delta():
	# A path on 100 vertices: delta sends |V|, |E| + 1 and k - n + 1 in fewer bits.
	b = 100
	g = Graph(b, [UndirectedEdge({i, i + 1}) for i in range(b - 1)])
	gamma = CodeConfig(integer_code=EliasGamma())
	saved = 3 * ((2 * 6 + 1) - (6 + 2 * 2 + 1))  # gamma vs delta, 64 .. 127
	assert length(g) == length(g, config=gamma) - saved


def test_errors_count_the_bits_of_the_whole_codeword():
	g = Graph(3, [UndirectedEdge({0, 1})])
	code = GraphCode(GraphType.simple(), g.alphabets)
	bits = str(code.encode(g))
	reader = BitReader(bits + bits[:-1])
	code.decode_from(reader)
	with pytest.raises(DecodeError, match=f"ends after {len(reader._s)} bits"):
		code.decode_from(reader)
