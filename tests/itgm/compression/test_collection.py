"""Tests for src/itgm/compression/collection.py."""

from itertools import combinations
from math import ceil, comb, log2

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm import (
	Alphabets,
	Dataset,
	DirectedEdge,
	Graph,
	GraphError,
	GraphType,
	Labeling,
	Part,
	UndirectedEdge,
)
from itgm.codes import GraphCode
from itgm.codes.canonical import canonical_order, relabel
from itgm.compression import (
	Instance,
	Method,
	Mode,
	Objective,
	collection_length,
	collection_score,
	compressed_length,
	decode_collection,
	encode_collection,
	find_in_collection,
	find_instances,
	mdl_score,
	select_in_collection,
	select_instances,
)
from itgm.compression.collection import list_length, used_type
from itgm.errors import CompressionError, DecodeError
from tests.itgm.compression.helpers import (
	thesis_data,
	thesis_instances,
	thesis_pattern,
)
from tests.strategies import collection_cases

MODES = pytest.mark.parametrize("mode", list(Mode), ids=lambda m: m.value)
LOSSLESS = [m for m in Mode if m.lossless]
ALPHABETS = Alphabets(4, 1, 0)


def ring(n, extra=()):
	"""A ring of ``n`` vertices labeled 0, with a path of ``extra`` labels at it."""
	edges = [(v, (v + 1) % n) for v in range(n)]
	edges += [(v - 1, v) for v in range(n, n + len(extra))]
	return Graph(
		n + len(extra),
		[UndirectedEdge(e, 0) for e in edges],
		[0] * n + list(extra),
		ALPHABETS,
	)


def path(labels):
	edges = [UndirectedEdge((v, v + 1), 0) for v in range(len(labels) - 1)]
	return Graph(len(labels), edges, labels, ALPHABETS)


RING = ring(5)
COLLECTION = [
	ring(5, [1, 2, 3]),
	path([1, 2, 3, 1, 2, 3, 0, 1]),
	ring(5, [3, 2]),
	path([2, 2, 1, 0, 3, 1]),
]


def canonical_form(g):
	return relabel(g, *canonical_order(g))


def select(data, pattern, **options):
	found = find_in_collection(data, pattern)
	return select_in_collection(data, pattern, found, **options)


# -- what is compressed ----------------------------------------------------------------


def test_graphs_without_the_pattern_are_sent_as_they_are():
	s = select(COLLECTION, RING)
	assert s.compressed == (0, 2) and s.optimal and s.method is Method.EXACT
	assert [len(x) for x in s.instances] == [1, 0, 1, 0]
	t = Dataset(COLLECTION).minimal_type()
	code = GraphCode(t, ALPHABETS)
	compressed = [
		compressed_length(COLLECTION[i], RING, s.instances[i], graph_type=t)
		for i in (0, 2)
	]
	# 5 choices of how many, and 6 pairs of graphs.
	assert list_length(4, 2) == 3 + 3
	assert s.length == 6 + sum(compressed) + sum(
		code.length(COLLECTION[i]) for i in (1, 3)
	)
	every = collection_length(COLLECTION, RING, s.instances, range(4))
	assert every - s.length > 0


def test_the_length_of_the_list():
	for n in range(2, 40):
		for m in range(n + 1):
			assert list_length(n, m) == ceil(log2(n + 1)) + ceil(log2(comb(n, m)))
			assert list_length(n, m, True) == pytest.approx(
				log2(n + 1) + log2(comb(n, m))
			)
	assert list_length(1, 1) == list_length(1, 0) == 0
	with pytest.raises(CompressionError, match="cannot compress 3 of 2 graphs"):
		list_length(2, 3)


@MODES
@given(case=collection_cases(), theoretical=st.booleans())
def test_no_other_choice_of_graphs_is_shorter(case, theoretical, mode):
	data, pattern, _ = case
	found = find_in_collection(data, pattern)
	options = {"mode": mode, "theoretical": theoretical}
	s = select_in_collection(data, pattern, found, **options)
	best = [
		select_instances(
			g, pattern, x, mode, Dataset(data).minimal_type(), theoretical=theoretical
		).instances
		if len(data) == 1
		else None
		for g, x in zip(data, found, strict=True)
	]
	if len(data) == 1:
		assert s.instances == tuple(best)
		return
	if not s.compressed and not any(found):
		return
	# With each graph's own best instances, try every set of graphs.
	each = [
		select_in_collection(
			data,
			pattern,
			[x if j == i else [] for j in range(len(data))],
			objective=Objective.LENGTH,
			**options,
		)
		for i, x in enumerate(found)
	]
	lists = [each[i].instances[i] or s.instances[i] for i in range(len(data))]
	for m in range(len(data) + 1):
		for graphs in combinations(range(len(data)), m):
			chosen = [x if i in graphs else () for i, x in enumerate(lists)]
			length = collection_length(data, pattern, chosen, graphs, **options)
			assert s.length <= length + 1e-6


@given(collection_cases())
def test_the_list_costs_at_most_its_count_more_than_compressing_every_graph(case):
	data, pattern, _ = case
	found = find_in_collection(data, pattern)
	if len(data) == 1 or not any(found):
		return
	t = Dataset(data).minimal_type()
	s = select_in_collection(data, pattern, found)
	used = used_type(Dataset(data), t)
	every = sum(
		select_instances(g, pattern, x, graph_type=used).length
		for g, x in zip(data, found, strict=True)
	)
	header = collection_score(data, pattern, s.instances, s.compressed).uncompressed
	header -= sum(GraphCode(used, data[0].alphabets).length(g) for g in data)
	assert s.length <= header + every + ceil(log2(len(data) + 1))


def test_the_objective_size_compresses_every_graph_with_an_instance():
	single = Graph(1, (), [0], ALPHABETS)
	found = find_in_collection(COLLECTION, single)
	s = select_in_collection(COLLECTION, single, found, objective="size")
	assert [len(x) for x in s.instances] == [len(x) for x in found] == [5, 1, 5, 1]
	assert s.compressed == (0, 1, 2, 3)
	short = select_in_collection(COLLECTION, single, found)
	assert short.length < s.length


def test_methods():
	for method in ("greedy", "swaps", "exact"):
		s = select(COLLECTION, RING, method=method)
		assert s.method is Method(method) and s.optimal == (method == "exact")
		assert s.compressed == (0, 2)
	found = [[Instance([v], []) for v in range(g.num_vertices)] for g in COLLECTION]
	with pytest.raises(CompressionError, match="graph 0: candidate 5: "):
		select_in_collection(COLLECTION, Graph(1, (), [0], ALPHABETS), found)


# -- one graph -------------------------------------------------------------------------


@MODES
def test_one_graph_is_compressed_as_if_it_were_alone(mode):
	data, pattern = thesis_data(), thesis_pattern()
	found = find_instances(data, pattern)
	assert find_in_collection([data], pattern) == [found]
	for t in (None, GraphType.general()):
		alone = select_instances(data, pattern, found, mode, t)
		s = select_in_collection([data], pattern, [found], mode, t)
		assert (s.instances, s.compressed) == ((alone.instances,), (0,))
		assert (s.length, s.method, s.optimal) == (
			alone.length,
			alone.method,
			alone.optimal,
		)
		args = (pattern, thesis_instances(), mode, t)
		assert collection_score(
			[data], pattern, [thesis_instances()], None, mode, t
		) == mdl_score(data, *args)
		assert collection_length(
			Dataset(data), pattern, [thesis_instances()], mode=mode, graph_type=t
		) == compressed_length(data, *args)


# -- codewords -------------------------------------------------------------------------


@MODES
@given(case=collection_cases(), general=st.booleans())
def test_codewords_have_the_measured_length_and_decode(case, general, mode):
	data, pattern, _ = case
	t = Dataset(data).minimal_type()
	if general:
		t = GraphType.general()
		data = [g.as_type(t) for g in data]
		pattern = pattern.as_type(t)
	found = find_in_collection(data, pattern)
	s = select_in_collection(data, pattern, found, mode, t)
	args = (data, pattern, s.instances, s.compressed, mode, t)
	bits = encode_collection(*args)
	assert len(bits) == s.length == collection_length(*args)
	alphabets = data[0].alphabets
	if not mode.lossless:
		with pytest.raises(CompressionError, match="lossy"):
			decode_collection(bits, len(data), pattern, t, alphabets, mode=mode)
		return
	back = decode_collection(bits, len(data), pattern, t, alphabets, mode=mode)
	assert [canonical_form(g) for g in back] == [canonical_form(g) for g in data]


@pytest.mark.parametrize("mode", LOSSLESS, ids=lambda m: m.value)
@given(case=collection_cases())
def test_the_declared_type_changes_nothing(case, mode):
	"""Every pattern and choice of graphs pays the same for a more general type, so L(D)
	and L(D | H) grow together."""
	data, pattern, lists = case
	if len(data) == 1:
		return
	general = GraphType.general()
	t = Dataset(data).minimal_type()
	alphabets = general_alphabets(data, t)

	# An unlabeled part must have no unused labels.
	def view(g, t):
		g = g.as_type(t)
		return Graph(g.num_vertices, g.edges, g.vertex_labels, alphabets)

	seen = set()
	for chosen in ([], range(len(data)), None):
		instances = lists if chosen != [] else [[]] * len(data)
		a = collection_score(
			[view(g, t) for g in data], view(pattern, t), instances, chosen, mode
		)
		b = collection_score(
			[view(g, general) for g in data],
			view(pattern, general),
			instances,
			chosen,
			mode,
			general,
		)
		seen.add((b.data - a.data, b.uncompressed - a.uncompressed))
	assert len(seen) == 1 and len(set(*seen)) == 1


def general_alphabets(data, t):
	sizes = {
		p.value: 1 if t.labeling(p) is Labeling.NONE else data[0].alphabets.size(p)
		for p in Part
	}
	return Alphabets(**sizes)


def test_bad_codewords():
	s = select(COLLECTION, RING)
	t = Dataset(COLLECTION).minimal_type()
	bits = str(encode_collection(COLLECTION, RING, s.instances, s.compressed))
	args = (RING, t, ALPHABETS)
	with pytest.raises(DecodeError, match="1 bits left after the codeword"):
		decode_collection(bits + "0", 4, *args)
	with pytest.raises(DecodeError):
		decode_collection(bits[:-1], 4, *args)
	with pytest.raises(DecodeError, match="value 7 is not in 0 .. 4"):
		decode_collection("111", 4, *args)
	for count in (0, True, "4"):
		with pytest.raises(CompressionError, match="count must be an int >= 1"):
			decode_collection(bits, count, *args)
	loop = Graph(1, [UndirectedEdge((0,), 0)], [0], ALPHABETS)
	with pytest.raises(DecodeError, match="a pattern that does not fit it"):
		decode_collection(bits, 4, loop, t, ALPHABETS)


# -- the type --------------------------------------------------------------------------


def test_graphs_of_different_types_share_the_smallest_that_fits_all():
	a = Alphabets(1, 1, 1)
	undirected = Graph(
		3, [UndirectedEdge((0, 1), 0), UndirectedEdge((1, 2), 0)], [0] * 3, a
	)
	directed = Graph(2, [DirectedEdge(0, 1, 0), DirectedEdge(0, 1, 0)], [0] * 2, a)
	empty = Graph(2, (), [0] * 2, a)
	data = [undirected, directed, empty]
	edge = Graph(2, [DirectedEdge(0, 1, 0)], [0, 0], a)
	assert [len(x) for x in find_in_collection(data, edge)] == [0, 2, 0]
	for mode in LOSSLESS:
		s = select(data, edge, mode=mode, objective="size")
		assert s.compressed == (1,)
		t = Dataset(data).minimal_type()
		assert t.multi and t.directedness.name == "MIXED"
		bits = encode_collection(data, edge, s.instances, s.compressed, mode)
		back = decode_collection(bits, 3, edge, t, a, mode=mode)
		assert [canonical_form(g) for g in back] == [canonical_form(g) for g in data]


def test_a_part_labeled_in_some_graphs_only_is_refused():
	a = Alphabets(2, 1, 0)
	labeled = Graph(2, [UndirectedEdge((0, 1), 0)], [0, 1], a)
	bare = Graph(2, [UndirectedEdge((0, 1), 0)], None, a)
	plain = Graph(2, [UndirectedEdge((0, 1))], [0, 1], a)
	no_edges = Graph(2, (), [0, 1], a)
	with pytest.raises(GraphError, match="the vertices of graph 0 are labeled, but"):
		find_in_collection([labeled, bare], labeled)
	with pytest.raises(
		GraphError,
		match="the undirected edges of graph 1 are labeled, but those of graph 0 ",
	):
		find_in_collection([plain, labeled], labeled)
	assert find_in_collection([no_edges, labeled], labeled)[1]


def test_a_pattern_that_no_graph_has_the_features_for():
	loop = Graph(1, [UndirectedEdge((0,), 0)], [0], ALPHABETS)
	with pytest.raises(CompressionError, match="does not fit the data type"):
		find_in_collection(COLLECTION, loop)
	general = GraphType.general()
	nothing = [[]] * 4
	s = select_in_collection(COLLECTION, loop, nothing, graph_type=general)
	assert s.compressed == () and not any(s.instances)
	bits = encode_collection(COLLECTION, loop, nothing, graph_type=general)
	assert len(bits) == s.length
	assert len(decode_collection(bits, 4, loop, general, ALPHABETS)) == 4
	with pytest.raises(CompressionError, match="does not occur in any graph"):
		encode_collection(COLLECTION, loop, nothing, [0], graph_type=general)


# -- finding and errors ----------------------------------------------------------------


@given(collection_cases())
def test_finding_looks_in_each_graph(case):
	data, pattern, lists = case
	found = find_in_collection(data, pattern)
	for g, x, planted in zip(data, found, lists, strict=True):
		if pattern.can_view_as(g.minimal_type()):
			assert x == find_instances(g, pattern)
		else:
			assert x == [] == planted
	total = sum(map(len, found))
	assert find_in_collection(data, pattern, limit=total) == found
	if total:
		with pytest.raises(CompressionError, match=f"more than {total - 1} instances"):
			find_in_collection(data, pattern, limit=total - 1)


def test_bad_arguments():
	s = select(COLLECTION, RING)
	with pytest.raises(CompressionError, match="3 lists of instances for 4 graphs"):
		collection_length(COLLECTION, RING, s.instances[:3])
	with pytest.raises(CompressionError, match="there is no graph 4; the collection"):
		collection_length(COLLECTION, RING, s.instances, [0, 2, 4])
	with pytest.raises(CompressionError, match="graph 2 has instances, but is not"):
		collection_length(COLLECTION, RING, s.instances, [0])
	twice = [s.instances[0] * 2, (), (), ()]
	with pytest.raises(CompressionError, match="graph 0: vertex 0 is used by"):
		collection_length(COLLECTION, RING, twice)
	with pytest.raises(GraphError, match="at least one graph"):
		find_in_collection([], RING)
