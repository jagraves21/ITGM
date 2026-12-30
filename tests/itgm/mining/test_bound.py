"""Tests for src/itgm/mining/bound.py, and for branch and bound searches."""

import math
from itertools import combinations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm import Alphabets, Dataset, DirectedEdge, Graph, UndirectedEdge
from itgm.cli.mine import main
from itgm.codes import CodeConfig
from itgm.errors import MiningError
from itgm.graphs import Directedness, Labeling
from itgm.graphs.graph_type import GraphType
from itgm.mining import Miner, bound, mine, open_run
from itgm.mining.bound import Bound, hubs, inner_edges
from itgm.mining.duplicates import CHECKS
from tests.itgm.mining.helpers import complete, cycle, star, undirected

pytestmark = pytest.mark.usefixtures("each_backend")

BOUNDED = {"search": "branch-and-bound"}
GENERAL = GraphType(Directedness.MIXED, True, True, True, *[Labeling.MULTI] * 3)
SMALL = {"top_k": 1, "max_size": 3}


@st.composite
def simple_graphs(draw, max_vertices=12, max_edges=14):
	"""A graph that a branch and bound search can handle, often with patterns that
	compress it."""
	n = draw(st.integers(2, max_vertices))
	sizes = [draw(st.integers(0, 2)) for _ in range(2)]
	pair = st.lists(st.integers(0, n - 1), min_size=2, max_size=2, unique=True)
	pairs = draw(st.lists(pair.map(frozenset), max_size=max_edges, unique=True))
	copies = draw(st.integers(1, 3))

	def labels(size, count):
		one = st.integers(0, size - 1).map(lambda x: [x]) if size else st.just([])
		return draw(st.lists(one, min_size=count, max_size=count))

	of_edges = labels(sizes[1], len(pairs))
	edges = [
		UndirectedEdge([v + n * i for v in p], x)
		for i in range(copies)
		for p, x in zip(pairs, of_edges, strict=True)
	]
	if copies > 1:
		edges.append(UndirectedEdge([0, n], [0] if sizes[1] else []))
	vertices = labels(sizes[0], n) * copies
	return Graph(n * copies, edges, vertices, Alphabets(*sizes, 0))


def how(draw):
	return {
		"top_k": draw(st.sampled_from([1, 3, 20])),
		"max_size": draw(st.integers(0, 4)),
		"min_instances": draw(st.integers(1, 3)),
		"selection": draw(st.sampled_from(["auto", "greedy", "swaps", "exact"])),
		"duplicates": draw(st.sampled_from(["auto", *CHECKS])),
		"graph_type": draw(st.sampled_from([None, GENERAL])),
		"theoretical": draw(st.booleans()),
	}


def scores(result):
	return [
		(pytest.approx(p.mdl), p.size, {x.edges for x in p.instances})
		for p in result.patterns
	]


@given(st.data())
def test_it_finds_what_the_full_search_finds(data):
	graph = data.draw(simple_graphs())
	settings = how(data.draw)
	full = mine(graph, **settings)
	bounded = mine(graph, **BOUNDED, **settings)
	assert scores(bounded) == scores(full)
	assert bounded.complete and bounded.exhaustive
	for a, b in zip(bounded.sizes, full.sizes, strict=False):
		assert a.patterns <= b.patterns


@given(st.data())
def test_from_initial_patterns(data):
	graph = data.draw(simple_graphs())
	settings = how(data.draw)
	settings["max_size"] = 4
	small = mine(graph, max_size=2, extension_graph=True).extension_graph.patterns
	if small:
		some = st.sampled_from([p.graph for p in small])
		initial = data.draw(st.lists(some, min_size=1, max_size=2))
		full = mine(graph, initial_patterns=initial, **settings)
		bounded = mine(graph, initial_patterns=initial, **BOUNDED, **settings)
		assert scores(bounded) == scores(full)


@given(simple_graphs(9, 10), st.sampled_from([None, GENERAL]), st.booleans())
def test_the_bound_is_never_above_a_score(graph, graph_type, theoretical):
	"""Neither for a pattern nor for any that it grows into."""
	found = mine(
		graph,
		max_size=4,
		selection="exact",
		graph_type=graph_type,
		theoretical=theoretical,
		extension_graph=True,
		save_instances="all",
	)
	if graph_type is not None:
		graph = graph.as_type(graph_type)
	limits = Bound(graph, 4, graph_type, CodeConfig(), theoretical)
	every = found.extension_graph
	best, best_larger = {}, {}
	for p in reversed(every.patterns):
		larger = [best[x] for x in every.children(p.id)]
		best_larger[p.id] = min(larger, default=math.inf)
		best[p.id] = min(p.mdl, best_larger[p.id])
	for p in every.patterns:
		if not p.size:
			continue
		rows = [x.vertices for x in found.instances(p.id)]
		for larger, least in (False, best[p.id]), (True, best_larger[p.id]):
			limits.threshold = least
			if least < math.inf:
				assert limits.allows(p.graph.num_vertices, p.size, rows, larger)


@pytest.mark.parametrize("steps", [bound.MOST_STEPS, 60, 0])
@given(graph=simple_graphs(8, 14))
def test_inner_edges(steps, graph):
	near = [set() for _ in range(graph.num_vertices)]
	for e in graph.edges:
		u, v = e.vertices
		near[u].add(v)
		near[v].add(u)
	with pytest.MonkeyPatch.context() as patch:
		patch.setattr(bound, "MOST_STEPS", steps)
		most = inner_edges(near, 4)
	for p in range(2, 5):
		exact = [0] * len(near)
		for chosen in combinations(range(min(len(near), 16)), p):
			if len(near) > 16 or not connected(near, chosen):
				continue
			inside = sum(v in near[u] for u, v in combinations(chosen, 2))
			for v in chosen:
				exact[v] = max(exact[v], inside)
		assert all(a >= b for a, b in zip(most[p], exact, strict=True))
		if steps == bound.MOST_STEPS and len(near) <= 16:
			assert list(most[p]) == exact


def connected(near, chosen):
	reached, left = {chosen[0]}, set(chosen[1:])
	while more := {v for v in left if near[v] & reached}:
		reached |= more
		left -= more
	return not left


@given(st.lists(st.permutations(range(6)).map(lambda x: tuple(x[:3])), max_size=60))
def test_hubs_are_vertices_of_the_instances(rows):
	assert all(v in row for v, row in zip(hubs(rows), rows, strict=True))


def test_it_leaves_out_patterns():
	copies = [
		UndirectedEdge([v + 6 * i, (v + 1) % 6 + 6 * i])
		for i in range(6)
		for v in range(6)
	]
	paths = [UndirectedEdge([36 + v, 37 + v]) for v in range(9)]
	ladder = [UndirectedEdge([6 * i, 6 * i + 6]) for i in range(6)]
	labels = [[v % 6 % 3] for v in range(36)] + [[v % 4] for v in range(10)]
	graph = Graph(46, [*copies, *paths, *ladder], labels, Alphabets(4, 0, 0))
	full, bounded = (
		mine(graph, top_k=1, max_size=6, selection="auto", **x) for x in ({}, BOUNDED)
	)
	assert scores(bounded) == scores(full)
	assert full.patterns
	count = [sum(x.patterns for x in r.sizes) for r in (bounded, full)]
	assert count[0] < count[1] / 2


def test_two_stage_selection_scores_everything_with_auto():
	graph = undirected(9, [(0, 1), (1, 2), (3, 4), (4, 5), (6, 7), (7, 8), (2, 3)])
	usual = mine(graph, max_size=3, **BOUNDED)
	auto = mine(graph, max_size=3, selection="auto", **BOUNDED)
	assert usual == auto


def test_one_step_at_a_time():
	miner = Miner(cycle(12), max_size=2, **BOUNDED)
	for _ in range(3):
		miner.step()
	result = mine(cycle(12), max_size=2, **BOUNDED)
	assert miner.result().patterns == result.patterns
	assert miner.result().sizes == result.sizes


def test_nothing_is_left():
	result = mine(star(3), max_size=9, **BOUNDED)
	assert result.complete
	assert "no larger pattern can be among the best" in result.stopped


def test_saving_a_result(tmp_path):
	result = mine(complete(6), max_size=2, **BOUNDED)
	result.save(tmp_path / "saved")
	assert open_run(tmp_path / "saved").settings.search == "branch-and-bound"


@pytest.mark.parametrize(
	"data, message",
	[
		(Dataset([cycle(3), cycle(4)]), "a collection of graphs"),
		(Graph(2, [DirectedEdge([0], [1])]), "directed edges"),
		(Graph(3, [UndirectedEdge([0, 1, 2])]), "hyperedges"),
		(Graph(2, [UndirectedEdge([0]), UndirectedEdge([0, 1])]), "loops"),
		(Graph(2, [UndirectedEdge([0, 1])] * 2), "parallel edges"),
		(
			Graph(2, [UndirectedEdge([0, 1])], [[0, 1], [0]], Alphabets(2, 0, 0)),
			"several labels on one vertex or edge",
		),
	],
)
def test_data_that_it_cannot_handle(data, message):
	with pytest.raises(MiningError, match=f"search cannot handle {message}$"):
		mine(data, **SMALL, **BOUNDED)


@pytest.mark.parametrize(
	"change, message",
	[
		({"max_size": None}, "search needs a max_size"),
		({"mode": "collapsing"}, "search needs the lossless mode"),
		({"extension_graph": True}, "search cannot have extension_graph"),
		({"importance": lambda c: 1}, "search cannot have importance"),
		({"filter": lambda c: True}, "search cannot have filter"),
		({"beam_width": 3}, "beam_width is only for"),
	],
)
def test_settings_that_it_cannot_have(change, message):
	with pytest.raises(MiningError, match=message):
		mine(cycle(5), **{**SMALL, **BOUNDED, **change})


def test_no_output(tmp_path):
	with pytest.raises(MiningError, match="search cannot have an output folder"):
		mine(cycle(5), output=tmp_path / "x", **SMALL, **BOUNDED)
	assert not (tmp_path / "x").exists()


def test_the_command_line_does_not_offer_it(capsys):
	with pytest.raises(SystemExit):
		main(["x.itgm", "--search", "branch-and-bound"])
	assert "invalid choice: 'branch-and-bound'" in capsys.readouterr().err
