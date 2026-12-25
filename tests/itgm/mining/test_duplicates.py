"""Tests for src/itgm/mining/duplicates.py."""

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Alphabets, Graph, _backend
from itgm.codes import canonical_graph
from itgm.codes.canonical import relabel
from itgm.mining.duplicates import CHECKS, AutoCheck, _counts, _same_pattern
from itgm.mining.extend import Extender, Parent
from itgm.mining.places import edge_generators
from tests.itgm.mining.helpers import (
	ANY,
	bipartite,
	cycle,
	mining_graphs,
	multi_label_graphs,
	star,
	undirected,
)


@st.composite
def shuffled(draw, g):
	return relabel(
		g,
		draw(st.permutations(range(g.num_vertices))),
		draw(st.permutations(range(g.num_edges()))),
	)


@pytest.mark.parametrize("name", ["canonical", "isomorphism"])
@given(st.data())
def test_only_the_first_of_isomorphic_graphs_is_new(name, data):
	graphs = data.draw(
		st.lists(mining_graphs(max_vertices=4, max_edges=3, labelings=ANY), max_size=6)
	)
	# The patterns of one search share the data's alphabets.
	graphs = [
		Graph(g.num_vertices, g.edges, g.vertex_labels, Alphabets(2, 2, 2))
		for g in graphs
	]
	graphs += [data.draw(shuffled(g)) for g in graphs]
	check, forms = CHECKS[name](), {}
	for g in data.draw(st.permutations(graphs)):
		form = canonical_graph(g)
		assert check.find_graph(g) == forms.get(form)
		if form not in forms:
			forms[form] = check.count
			check.count += 1
		assert check.find_graph(g) == forms[form]


def test_same_pattern_needs_a_search_when_the_counts_agree(backend, monkeypatch):
	monkeypatch.setattr(_backend, "_active", backend)
	two_triangles = undirected(6, [(0, 1), (1, 2), (0, 2), (3, 4), (4, 5), (3, 5)])
	assert _counts(two_triangles) == _counts(cycle(6))
	assert not _same_pattern(two_triangles, cycle(6))
	moved = relabel(cycle(6), (3, 1, 5, 0, 2, 4), range(6))
	assert _same_pattern(moved, cycle(6))


def test_same_pattern_with_parallel_edges(backend, monkeypatch):
	monkeypatch.setattr(_backend, "_active", backend)
	double = undirected(4, [(0, 1), (0, 1), (2, 3), (2, 3)])
	square = cycle(4)
	assert _counts(double) == _counts(square)
	assert not _same_pattern(double, square)
	assert not _same_pattern(square, double)
	assert _same_pattern(double, undirected(4, [(0, 2), (1, 3), (2, 0), (1, 3)]))


def test_very_symmetric_patterns(backend, monkeypatch):
	monkeypatch.setattr(_backend, "_active", backend)
	for g in (star(12), bipartite(5, 5)):
		n = g.num_vertices
		moved = relabel(g, [*range(1, n), 0], range(g.num_edges()))
		for check in (CHECKS["isomorphism"](), CHECKS["canonical"]()):
			assert check.find_graph(g) is None
			check.count += 1
			assert check.find_graph(moved) == 0


def auto(many):
	check = AutoCheck()
	check.many = many
	return check


@settings(max_examples=100)
@given(st.one_of(mining_graphs(max_edges=6), multi_label_graphs()), st.data())
def test_every_check_answers_like_canonical_forms(data, draw):
	"""Also when only some of the patterns are extended."""
	x = Extender(data)
	level = [Parent(x, g, found, edge_generators(g)) for g, found in x.single_edges()]
	for _ in range(3):
		checks = {name: make() for name, make in CHECKS.items()}
		# These graphs are small, so also switch between checks at smaller numbers.
		checks |= {f"auto, {many}": auto(many) for many in (1, 2, 3)}
		forms, new = {}, []
		for parent in level:
			for check in checks.values():
				check.start(parent)
			for extension in x.extensions(parent):
				found = extension.collect()
				form = canonical_graph(extension.graph)
				for name, check in checks.items():
					number = check.find(extension)
					if number is None:
						number = check.add(extension, found)
					assert number == forms.get(form, len(forms)), name
				if form not in forms:
					forms[form] = len(forms)
					new.append(
						Parent(
							x,
							extension.graph,
							found,
							extension.lookup_generators(found),
						)
					)
		level = [parent for parent in new if draw.draw(st.booleans())]


def test_which_checks_need_the_instances_of_a_duplicate():
	"""Only the smallest-instance check always has to collect them."""
	x = Extender(cycle(5))
	((edge, instances),) = x.single_edges()
	parent = Parent(x, edge, instances, edge_generators(edge))
	(path,) = x.extensions(parent)
	early = {}
	for name, make in CHECKS.items():
		check = make()
		check.start(parent)
		assert check.find(path) is None
		assert check.add(path, path.collect()) == 0
		check.start(parent)
		early[name] = check.find(path) == 0
		if name == "smallest":
			assert check.add(path, path.collect()) == 0
	assert early == {name: name != "smallest" for name in CHECKS}


def test_auto_picks_a_check_by_the_number_of_steps():
	x = Extender(cycle(5))
	((edge, instances),) = x.single_edges()
	parent = Parent(x, edge, instances, edge_generators(edge))
	(path,) = x.extensions(parent)
	assert path.num_found == 10  # each of the 5 paths is found from both of its edges
	found = path.collect()
	for many, early in ((10, True), (11, False)):
		check = auto(many)
		check.start(parent)
		assert check.find(path) is None
		assert check.add(path, found) == 0
		check.start(parent)
		assert check.find(path) == (0 if early else None)
		assert check.add(path, found) == 0
		assert check.count == 1


def test_auto_recognizes_a_pattern_first_found_with_few_steps():
	"""The backward check does not know it the first time, and does from then on."""
	x = Extender(cycle(5))
	((edge, instances),) = x.single_edges()
	parent = Parent(x, edge, instances, edge_generators(edge))
	(path,) = x.extensions(parent)
	check, found = auto(11), path.collect()
	check.start(parent)
	assert check.find(path) is None
	assert check.add(path, found) == 0
	check.many = 10
	assert check.find(path) is None
	assert check.add(path, found) == 0
	assert check.find(path) == 0
