"""find_anomalies: small examples, and a comparison with a brute-force search."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import itgad
from itgad import (
	AnomalyError,
	Change,
	ChangeCode,
	ChangeKind,
	Costs,
	ExtraCode,
	_backend,
	find_anomalies,
)
from itgad.extra import Attachment, attachment_of, extended
from itgm import (
	Alphabets,
	Dataset,
	DirectedEdge,
	Graph,
	Labeling,
	Part,
	UndirectedEdge,
)
from itgm.codes import Bits
from itgm.codes.canonical import is_isomorphic, relabel
from itgm.errors import CompressionError, GraphError
from itgm.mining import mine
from tests.itgad.helpers import brute_force, cases, readings, there

TRIANGLE = [(0, 1), (0, 2), (1, 2)]


def copies(*parts, alphabets=None) -> Graph:
	"""A graph with these parts side by side: ``(vertex labels, {ends: label})``."""
	labels, edges = [], []
	for vertex_labels, part in parts:
		start = len(labels)
		labels += vertex_labels
		edges += [
			UndirectedEdge({start + u, start + v}, x) for (u, v), x in part.items()
		]
	return Graph(len(labels), edges, labels, alphabets)


NORMAL = ([0, 1, 2], dict.fromkeys(TRIANGLE, 0))
NORM = copies(NORMAL, alphabets=Alphabets(4, 2, 0))


def test_a_changed_vertex_label():
	data = copies(NORMAL, NORMAL, ([0, 3, 2], NORMAL[1]), alphabets=NORM.alphabets)
	found = find_anomalies(data, NORM)
	assert (found.num_instances, found.num_covered) == (2, 6)
	(a,) = found.anomalies
	assert a.vertices == (6, 7, 8) and a.edges == (6, 7, 8)
	assert a.changes == (Change(ChangeKind.VERTEX_LABEL, 1, 1, 3),)
	assert (a.kind, a.frequency, a.cost, a.score) == ("changed", 1, 1, 1)
	# 1 for no missing edge, 4 for one changed label, 3 for which of 6, 2 for what it is
	assert a.bits == 10
	assert ChangeCode(NORM, data.minimal_type(), data.alphabets).decode(
		"1" + "0100" + "001" + "10"
	) == (Change(ChangeKind.VERTEX_LABEL, 1, 1, 3),)


def test_a_changed_edge_label():
	odd = {(0, 1): 0, (0, 2): 0, (1, 2): 1}
	data = copies(NORMAL, ([0, 1, 2], odd), alphabets=NORM.alphabets)
	(a,) = find_anomalies(data, NORM).anomalies
	assert a.changes == (Change(ChangeKind.EDGE_LABEL, 2, 0, 1),)


def test_a_missing_edge():
	open_ = {(0, 1): 0, (1, 2): 0}
	data = copies(NORMAL, ([0, 1, 2], open_), alphabets=NORM.alphabets)
	(a,) = find_anomalies(data, NORM).anomalies
	assert a.vertices == (3, 4, 5) and a.edges == (3, None, 4)
	assert a.changes == (Change(ChangeKind.MISSING_EDGE, 1),)
	assert a.kind == "missing"
	# 4 for one missing edge, 2 for which of 3, 1 for no changed label
	assert a.bits == 7


def test_a_missing_vertex_goes_with_its_edge():
	norm = copies(([0, 1, 2], {(0, 1): 0, (1, 2): 0}), alphabets=NORM.alphabets)
	data = copies(([0, 1], {(0, 1): 0}), alphabets=NORM.alphabets)
	(a,) = find_anomalies(data, norm).anomalies
	assert a.vertices == (0, 1, None) and a.edges == (0, None)
	assert [c.kind for c in a.changes] == [
		ChangeKind.MISSING_VERTEX,
		ChangeKind.MISSING_EDGE,
	]
	assert a.cost == 2  # as GBAD counts them


def test_costs_set_the_order_but_not_what_is_found():
	data = copies(
		NORMAL,
		([0, 3, 2], NORMAL[1]),
		([0, 1, 2], {(0, 1): 0, (1, 2): 0}),
		alphabets=NORM.alphabets,
	)
	plain = find_anomalies(data, NORM)
	assert [a.score for a in plain.anomalies] == [1, 1]
	first = find_anomalies(data, NORM, costs=Costs(missing_edge=0.5)).anomalies
	assert [(a.kind, a.score) for a in first] == [("missing", 0.5), ("changed", 1)]
	last = find_anomalies(data, NORM, costs=Costs(missing_edge=2)).anomalies
	assert [(a.kind, a.score) for a in last] == [("changed", 1), ("missing", 2)]
	assert {a.vertices for a in first} == {a.vertices for a in last}
	bits = find_anomalies(data, NORM, score="bits").anomalies
	assert [(a.kind, a.score) for a in bits] == [("missing", 7), ("changed", 10)]


def test_a_common_difference_scores_higher_than_a_rare_one():
	odd, usual = ([0, 3, 2], NORMAL[1]), ([3, 1, 2], NORMAL[1])
	data = copies(NORMAL, usual, usual, usual, odd, alphabets=NORM.alphabets)
	found = find_anomalies(data, NORM).anomalies
	assert [(a.frequency, a.score) for a in found] == [(1, 1), (3, 3), (3, 3), (3, 3)]


def test_overlapping_an_instance():
	# Vertex 3 makes a second triangle on the edge 0-1, with a wrong label.
	edges = {**NORMAL[1], (0, 3): 0, (1, 3): 0}
	data = copies(([0, 1, 2, 3], edges), alphabets=NORM.alphabets)
	assert find_anomalies(data, NORM).anomalies == ()
	(a,) = find_anomalies(data, NORM, overlap=True).anomalies
	assert a.vertices == (0, 1, 3)


def test_a_star_is_laid_once_for_all_its_symmetries():
	star = Graph(10, [UndirectedEdge({0, x}) for x in range(1, 10)], [0] + [1] * 9)
	data = Graph(10, star.edges, [0] + [1] * 8 + [2])
	(a,) = find_anomalies(data, star).anomalies
	assert a.vertices[0] == 0 and sorted(a.vertices) == list(range(10))
	assert a.kind == "changed"


def test_labels_missing_in_multi_labeled_data():
	norm = Graph(2, [UndirectedEdge({0, 1})], [{0, 1}, {2}], Alphabets(4, 0, 0))
	data = Graph(
		4,
		[UndirectedEdge({0, 1}), UndirectedEdge({2, 3})],
		[{0, 1, 3}, {2}, {0, 3}, {2}],
		norm.alphabets,
	)
	(a,) = find_anomalies(data, norm).anomalies
	assert a.vertices == (2, 3)
	assert a.changes == (Change(ChangeKind.VERTEX_LABEL, 0, 1),)


def test_two_steps_from_mining():
	odd = ([0, 1, 2], {(0, 1): 0, (0, 2): 0, (1, 2): 1})
	data = Dataset(copies(*[NORMAL] * 5, odd))
	result = mine(data)
	found = itgad.find_anomalies(data, result.patterns[0])
	assert found.norm == result.patterns[0].graph
	assert [set(a.vertices) for a in found.anomalies] == [{15, 16, 17}]


def tail_of(data: Graph, *edges: UndirectedEdge, labels=()) -> Graph:
	"""The data with more vertices, with these labels, and more edges."""
	n = data.num_vertices + len(labels)
	all_labels = [*data.vertex_labels, *labels]
	return Graph(n, [*data.edges, *edges], all_labels, data.alphabets)


def test_extra_edges():
	# Three triangles have a vertex labeled 3 at their vertex 2, and one has an edge to
	# a vertex labeled 0 at its vertex 1.
	data = tail_of(
		copies(*[NORMAL] * 4, alphabets=NORM.alphabets),
		UndirectedEdge({2, 12}, 0),
		UndirectedEdge({5, 13}, 0),
		UndirectedEdge({8, 14}, 0),
		UndirectedEdge({10, 15}, 1),
		labels=[3, 3, 3, 0],
	)
	found = find_anomalies(data, NORM)
	assert found.anomalies == ()
	assert [(a.kind, a.extra_edge, a.frequency, a.share) for a in found.extras] == [
		("extra", 15, 1, 0.25),
		("extra", 12, 3, 0.75),
		("extra", 13, 3, 0.75),
		("extra", 14, 3, 0.75),
	]
	a = found.extras[0]
	assert a.vertices == (9, 10, 11) and a.edges == (9, 10, 11)
	assert a.changes == (
		Change(ChangeKind.EXTRA_VERTEX, 15),
		Change(ChangeKind.EXTRA_EDGE, 15),
	)
	# With GBAD's costs, the score is the share.
	assert (a.cost, a.score) == (2, 0.25)
	# 2 to say that it is extra, 1 for one vertex of the norm, 2 for which of 3, 4 for
	# one new vertex, 1 for the edge's label and 2 for the vertex's.
	assert a.bits == 12
	code = ExtraCode(NORM, data.minimal_type(), data.alphabets)
	word = "11" + "1" + "01" + "0100" + "1" + "00"
	attachment = Attachment(False, ((1, 0),), ((0, (0,)),), (1,))
	assert code.encode(attachment) == Bits(word)
	assert code.decode(word) == attachment


def test_costs_of_extra_parts():
	# An edge between the instance's own vertices has no new vertex.
	square = copies(
		([0, 1, 2, 3], {(0, 1): 0, (1, 2): 0, (2, 3): 0, (0, 3): 0}),
		alphabets=Alphabets(4, 2, 0),
	)
	data = tail_of(square, UndirectedEdge({0, 2}, 0), labels=[])
	data = tail_of(data, UndirectedEdge({1, 4}, 0), labels=[3])

	def order(**costs):
		found = find_anomalies(data, square, costs=Costs(**costs))
		return [(a.extra_edge, a.score) for a in found.extras]

	assert order() == [(4, 0.5), (5, 0.5)]
	assert order(extra_vertex=0.5) == [(5, 0.375), (4, 0.5)]
	assert order(extra_edge=3) == [(5, 1), (4, 1.5)]


def test_an_edge_between_two_instances_is_reported_once():
	data = tail_of(
		copies(NORMAL, NORMAL, NORMAL, alphabets=NORM.alphabets),
		UndirectedEdge({0, 4}, 0),  # 0 of one and 1 of the other
		UndirectedEdge({6, 9}, 0),  # a new vertex labeled 1, as seen from vertex 0
		labels=[1],
	)
	found = find_anomalies(data, NORM).extras
	# The more common reading of the first one is the one that the second has too.
	assert [(a.extra_edge, a.vertices, a.frequency) for a in found] == [
		(9, (0, 1, 2), 2),
		(10, (6, 7, 8), 2),
	]


def test_an_edge_of_another_instance_is_not_extra():
	# Two triangles that share the vertex labeled 0.
	edges = {**NORMAL[1], (0, 3): 0, (0, 4): 0, (3, 4): 0}
	data = copies(([0, 1, 2, 1, 2], edges), alphabets=NORM.alphabets)
	assert find_anomalies(data, NORM).extras == ()
	found = find_anomalies(data, NORM, overlap=True).extras
	assert {a.extra_edge for a in found} == {0, 1, 3, 4}


def test_kinds():
	data = tail_of(
		copies(
			NORMAL,
			([0, 3, 2], NORMAL[1]),
			([0, 1, 2], {(0, 1): 0, (1, 2): 0}),
			alphabets=NORM.alphabets,
		),
		UndirectedEdge({0, 9}, 0),
		labels=[3],
	)

	def kinds(*names):
		found = find_anomalies(data, NORM, kinds=names)
		assert (found.num_instances, found.num_covered) == (1, 3)
		return [a.kind for a in (*found.anomalies, *found.extras)]

	assert sorted(kinds("changed", "missing", "extra")) == [
		"changed",
		"extra",
		"missing",
	]
	assert kinds("changed") == ["changed"]
	assert kinds("missing") == ["missing"]
	assert kinds("extra") == ["extra"]
	assert kinds() == []
	assert find_anomalies(data, NORM, kinds="extra").anomalies == ()
	with pytest.raises(AnomalyError, match="a kind is one of changed, missing, extra"):
		kinds("mixed")
	everything = find_anomalies(data, NORM).by_bits()
	assert [(a.kind, a.bits) for a in everything] == [
		("missing", 7),
		("changed", 10),
		("extra", 12),
	]
	assert [a.score for a in find_anomalies(data, NORM, score="bits").by_bits()] == [
		7,
		10,
		12,
	]


def test_a_collection():
	"""The graphs count together, and each place has its own graph's numbers."""
	odd = ([0, 3, 2], NORMAL[1])
	more = ([0, 1, 2, 3], {**NORMAL[1], (2, 3): 1})
	parts = [(NORMAL, NORMAL), (NORMAL, odd), (odd,), (more,)]
	graphs = [copies(*p, alphabets=NORM.alphabets) for p in parts]
	found = find_anomalies(Dataset(graphs), NORM)
	assert (found.num_instances, found.num_covered, found.num_graphs) == (4, 12, 3)
	places = [(a.graph, a.vertices, a.edges, a.frequency) for a in found.anomalies]
	assert places == [(1, (3, 4, 5), (3, 4, 5), 2), (2, (0, 1, 2), (0, 1, 2), 2)]
	(a,) = found.extras
	assert (a.graph, a.vertices, a.extra_edge) == (3, (0, 1, 2), 3)
	assert [c.where for c in a.changes] == [3, 3]


def test_a_collection_is_searched_as_one_graph_with_its_parts():
	data = copies(NORMAL, ([0, 3, 2], NORMAL[1]), alphabets=NORM.alphabets)
	one = find_anomalies(data, NORM)
	assert one.num_graphs == 1
	assert find_anomalies(Dataset(data), NORM) == one
	twice = find_anomalies(Dataset([data, data]), NORM)
	assert [(a.graph, a.vertices) for a in twice.anomalies] == [
		(i, a.vertices) for i in range(2) for a in one.anomalies
	]


def test_errors():
	data = copies(NORMAL, ([0, 3, 2], NORMAL[1]), alphabets=NORM.alphabets)
	for norm, message in [
		("x", "norm must be a Graph"),
		(Graph(1, [], [0]), "must have an edge"),
		(Graph(3, [UndirectedEdge({0, 1}, 0)], [0, 1, 2]), "must be connected"),
	]:
		with pytest.raises(AnomalyError, match=message):
			find_anomalies(data, norm)
	with pytest.raises(CompressionError, match="does not fit the data type"):
		find_anomalies(data, Graph(2, [DirectedEdge(0, 1, 0)], [0, 1]))
	with pytest.raises(AnomalyError, match="data must be a Graph"):
		find_anomalies("x", NORM)
	with pytest.raises(GraphError, match="vertices of graph 0 are labeled"):
		find_anomalies(Dataset([data, Graph(1, alphabets=NORM.alphabets)]), NORM)
	for options, message in [
		({"max_changes": 0}, "max_changes must be an int >= 1"),
		({"max_changes": True}, "max_changes must be an int >= 1"),
		({"limit": -1}, "limit must be an int >= 0 or None"),
		({"score": "x"}, "score must be 'cost' or 'bits'"),
		({"costs": 2}, "costs must be a Costs"),
	]:
		with pytest.raises(AnomalyError, match=message):
			find_anomalies(data, NORM, **options)
	for bad in (0, -1, float("inf"), float("nan"), True, "1"):
		with pytest.raises(AnomalyError, match="cost edge_label must be a number"):
			Costs(edge_label=bad)
	assert len(find_anomalies(data, NORM, limit=None).anomalies) == 1
	with pytest.raises(AnomalyError, match="more than 1 near matches"):
		both = copies(NORMAL, *[([0, 3, 2], NORMAL[1])] * 2, alphabets=NORM.alphabets)
		find_anomalies(both, NORM, limit=1)


@settings(max_examples=150)
@given(cases(max_extra_edges=4), st.booleans())
def test_extra_edges_are_the_same_as_brute_force(case, overlap):
	data, norm = case
	exact = [
		(tuple(f[x] for x in range(norm.num_vertices)), set(g.values()))
		for _, count, _, f, g in readings(data, norm, 1)
		if count == 0
	]
	normal = set().union(*(edges for _, edges in exact))
	ways = {}
	for vertices, edges in exact:
		for e, edge in enumerate(data.edges):
			if e in edges or (e in normal and not overlap):
				continue
			if not edge.all_vertices() & set(vertices):
				continue
			graph = extended(norm, data, attachment_of(data, vertices, e))
			ways.setdefault(e, []).append(graph)
	found = find_anomalies(data, norm, overlap=overlap, kinds=["extra"])
	assert {a.extra_edge for a in found.extras} == set(ways)
	assert len(found.extras) == len(ways)

	def frequency(graph):
		return sum(any(is_isomorphic(graph, g) for g in gs) for gs in ways.values())

	code = ExtraCode(norm, data.minimal_type(), data.alphabets)
	for a in found.extras:
		e = a.extra_edge
		assert (a.vertices, set(a.edges)) in exact
		here = attachment_of(data, a.vertices, e)
		assert a.frequency == frequency(extended(norm, data, here))
		assert a.frequency == max(map(frequency, ways[e]))
		assert a.share == a.score == a.frequency / len(ways)
		word = code.encode(here)
		assert len(word) == code.length(here) == a.bits
		assert code.length(here, theoretical=True) <= a.bits
		assert code.decode(word) == here


@settings(max_examples=150)
@given(cases(), st.integers(1, 2), st.booleans())
def test_the_same_as_brute_force(case, max_changes, overlap):
	data, norm = case
	found = find_anomalies(data, norm, max_changes=max_changes, overlap=overlap)
	exact, best = brute_force(data, norm, max_changes, overlap)
	assert found.num_instances == len(exact)
	assert found.num_covered == len(set().union(*exact))
	places = [frozenset(a.vertices) - {None} for a in found.anomalies]
	assert len(set(places)) == len(places)
	assert set(places) == set(best)
	graphs = []
	for a, place in zip(found.anomalies, places, strict=True):
		count, options = best[place]
		assert len(a.changes) == a.cost == count[0]
		assert a.edges.count(None) == count[1]
		f = {x: v for x, v in enumerate(a.vertices) if v is not None}
		g = {k: e for k, e in enumerate(a.edges) if e is not None}
		graph = there(data, norm, f, g)
		assert any(is_isomorphic(graph, other) for other in options)
		graphs.append(graph)
	for a, graph in zip(found.anomalies, graphs, strict=True):
		assert a.frequency == sum(is_isomorphic(graph, other) for other in graphs)
		assert a.score == a.frequency * a.cost


@given(cases(), st.integers(1, 2), st.booleans(), st.data())
def test_numbering_does_not_matter(case, max_changes, overlap, draw):
	data, norm = case
	vertices = draw.draw(st.permutations(range(data.num_vertices)))
	edges = draw.draw(st.permutations(range(data.num_edges())))
	costs = Costs(1, 3, 7, 20)

	def summary(graph, number):
		found = find_anomalies(
			graph, norm, max_changes=max_changes, overlap=overlap, costs=costs
		)
		return sorted(
			(
				a.cost,
				a.bits,
				a.frequency,
				sorted(number[v] for v in a.vertices if v is not None),
			)
			for a in found.anomalies
		)

	def extras(graph, number):
		found = find_anomalies(graph, norm, overlap=overlap, costs=costs)
		return sorted((number[a.extra_edge], a.score, a.bits) for a in found.extras)

	other = relabel(data, vertices, edges)
	assert extras(data, range(data.num_edges())) == extras(other, edges)
	assert summary(data, range(data.num_vertices)) == summary(other, vertices)


@given(cases(), st.integers(1, 3))
def test_codewords(case, max_changes):
	data, norm = case
	t = data.minimal_type()
	code = ChangeCode(norm, t, data.alphabets)
	words = {}
	for a in find_anomalies(
		data, norm, max_changes=max_changes, overlap=True
	).anomalies:
		word = code.encode(a.changes)
		assert len(word) == code.length(a.changes) == a.bits
		assert code.length(a.changes, theoretical=True) <= a.bits
		assert code.decode(word) == a.changes
		words[a.changes] = str(word)
	for changes, word in words.items():
		for others, other in words.items():
			assert changes == others or not other.startswith(word)


@given(cases(), st.integers(1, 2), st.booleans())
def test_the_backends_agree(case, max_changes, overlap):

	data, norm = case
	args = (data, norm, max_changes, True, overlap, None)
	assert _backend.search(*args) == _backend.search_in_python(*args)


def test_brute_force_finds_exact_instances():
	assert [r[1] for r in readings(NORM, NORM, 1)].count(0) == 1
	assert NORM.minimal_type().labeling(Part.VERTEX) is Labeling.SINGLE
