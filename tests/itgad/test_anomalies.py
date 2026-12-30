"""find_anomalies: small examples, and a comparison with a brute-force search."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

import itgad
from itgad import AnomalyError, Change, ChangeCode, ChangeKind, Costs, find_anomalies
from itgad.near import near_matches
from itgm import (
	Alphabets,
	Dataset,
	DirectedEdge,
	Graph,
	Labeling,
	Part,
	UndirectedEdge,
)
from itgm.codes.canonical import is_isomorphic, relabel
from itgm.errors import CompressionError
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
	with pytest.raises(AnomalyError, match="must be one graph, got 2"):
		find_anomalies(Dataset([data, data]), NORM)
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

	other = relabel(data, vertices, edges)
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
	from itgad import _backend

	data, norm = case
	assert _backend.near_matches(
		data, norm, max_changes, overlap, None
	) == near_matches(data, norm, max_changes, overlap, None)


def test_brute_force_finds_exact_instances():
	assert [r[1] for r in readings(NORM, NORM, 1)].count(0) == 1
	assert NORM.minimal_type().labeling(Part.VERTEX) is Labeling.SINGLE
