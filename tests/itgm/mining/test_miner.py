"""Tests for src/itgm/mining/miner.py and result.py."""

import random
from itertools import combinations
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Alphabets, Directedness, Graph, Labeling, Part, UndirectedEdge
from itgm.codes import canonical_graph, canonical_order, length
from itgm.compression import (
	Instance,
	Method,
	Mode,
	check_instances,
	compressed_length,
	mdl_score,
	select_instances,
)
from itgm.errors import GraphTypeError, MiningError
from itgm.graphs.graph_type import GraphType
from itgm.io import read_graph
from itgm.mining import Miner, MiningResult, mine, miner
from itgm.mining.duplicates import CHECKS
from itgm.mining.extend import Extender
from itgm.mining.places import AUTOMORPHISMS
from itgm.mining.saved import check_run, open_run
from itgm.mining.scoring import SELECTIONS
from itgm.mining.settings import ONE_AT_A_TIME
from tests.itgm.compression.helpers import hypergraph_example, thesis_data
from tests.itgm.mining.helpers import (
	brute_force,
	complete,
	cycle,
	identities,
	mining_graphs,
	most_disjoint,
	multi_label_graphs,
	star,
	undirected,
)

pytestmark = pytest.mark.usefixtures("each_backend")

EXAMPLES = Path(__file__).parents[3] / "docs" / "examples"
TOY, SINGLE_LABEL_TOY = "toy-multi-labeled-graph-pattern", "toy-labeled-graph"


def expected_scores(data, max_size, minimum, mode=Mode.LOSSLESS):
	"""The score and size of every pattern that saves bits, best first, by brute force
	and exact selection."""
	out = []
	uncompressed = length(data)
	for found in brute_force(data, max_size, vertices=True).values():
		if most_disjoint([frozenset(used) for _, used, _ in found.values()]) < minimum:
			continue
		graph = next(iter(found.values()))[0]
		instances = [lay(graph, *x) for x in found.values()]
		chosen = select_instances(data, graph, instances, mode, method="exact")
		total = mdl_score(data, graph, chosen.instances, mode).total
		if total < uncompressed:
			out.append((total, size_of(graph)))
	return sorted(out)


def size_of(graph):
	sets = [*graph.vertex_labels, *(e.labels for e in graph.edges)]
	return graph.num_edges() + sum(max(len(x) - 1, 0) for x in sets)


def lay(graph, sub, used, edges):
	"""``graph`` laid over an isomorphic subgraph of the data."""
	(a, ea), (b, eb) = canonical_order(graph), canonical_order(sub)
	vertices, chosen = [0] * len(a), [0] * len(ea)
	for x, y in zip(a, b, strict=True):
		vertices[x] = used[y]
	for j, k in zip(ea, eb, strict=True):
		chosen[j] = edges[k]
	return Instance(vertices, chosen)


def scores(result):
	return [
		(
			p.mdl,
			p.size,
			p.graph.num_vertices,
			canonical_graph(p.graph),
			p.num_instances,
			identities(p.graph, p.instances),
		)
		for p in result.patterns
	]


@settings(max_examples=100)
@given(
	st.one_of(mining_graphs(max_vertices=8, max_edges=8), multi_label_graphs(5, 4)),
	st.integers(1, 3),
)
def test_the_top_k_is_right_with_exact_selection(data, minimum):
	expected = expected_scores(data, 3, minimum)
	for k in (1, 3, 1000):
		result = mine(
			data, top_k=k, max_size=3, min_instances=minimum, selection="exact"
		)
		assert result.complete
		assert result.uncompressed == length(data)
		assert [(p.mdl, p.size) for p in result.patterns] == expected[:k]


@settings(max_examples=60)
@given(
	st.one_of(mining_graphs(max_vertices=8, max_edges=10), multi_label_graphs(5, 5)),
	st.sampled_from(Mode),
)
def test_every_setting_gives_the_same_patterns(data, mode):
	results = [
		mine(data, max_size=4, mode=mode, duplicates=d, automorphisms=a)
		for d in CHECKS
		for a in AUTOMORPHISMS
	]
	for result in results[1:]:
		assert [p.graph.edges for p in result.patterns] == [
			p.graph.edges for p in results[0].patterns
		]
		assert scores(result) == scores(results[0])


@settings(max_examples=60)
@given(
	st.one_of(mining_graphs(max_vertices=8, max_edges=10), multi_label_graphs(5, 5)),
	st.sampled_from(SELECTIONS),
)
def test_reported_patterns_are_what_they_say(data, selection):
	result = mine(data, selection=selection, max_size=4)
	t = data.minimal_type()
	assert isinstance(result, MiningResult)
	for p in result.patterns:
		assert p.size == size_of(p.graph)
		check_instances(data, p.graph, p.instances, t)
		assert p.mdl == mdl_score(data, p.graph, p.instances).total
		assert p.bits_saved == result.uncompressed - p.mdl > 0
		assert len(p.instances) <= p.num_instances
	keys = [(p.mdl, p.size) for p in result.patterns]
	assert keys == sorted(keys)


@settings(max_examples=60)
@given(
	st.one_of(mining_graphs(max_vertices=7, max_edges=8), multi_label_graphs(5, 4)),
	st.sampled_from([Mode.NON_COLLAPSING, Mode.LOSSLESS, Mode.LOSSLESS_PORTS]),
	st.data(),
)
def test_the_declared_type_does_not_change_the_ranking(data, mode, draw):
	least = data.minimal_type()
	more = st.booleans()
	t = GraphType(
		least.directedness | draw.draw(st.sampled_from(Directedness)),
		*(getattr(least, x) or draw.draw(more) for x in ("hyper", "multi", "loops")),
		*(max(least.labeling(p), draw.draw(st.sampled_from(Labeling))) for p in Part),
	)
	how = {"top_k": 1000, "max_size": 3, "mode": mode, "selection": "exact"}
	ours, theirs = mine(data, **how), mine(data, graph_type=t, **how)
	# The more general code makes L(H) and L(D) longer by the same constant, and
	# L(D | H) by one that no pattern changes, so every pattern saves the same
	# number of bits less.
	vertex = Graph(1, (), data.vertex_labels[:1], data.alphabets)
	less = compressed_length(
		data.as_type(t), vertex.as_type(t), (), mode, t
	) - compressed_length(data, vertex, (), mode)
	assert [(p.size, p.num_instances, p.bits_saved) for p in theirs.patterns] == [
		(p.size, p.num_instances, p.bits_saved - less)
		for p in ours.patterns
		if p.bits_saved > less
	]


def test_the_thesis_example():
	result = mine(thesis_data(), max_size=5)
	assert result.complete
	assert result.largest_size <= 5
	mixed = mine(hypergraph_example()[0], min_instances=1, max_size=3)
	assert mixed.complete


@pytest.mark.parametrize(
	"name, gender_only, largest",
	[
		(SINGLE_LABEL_TOY, False, 3),
		(TOY, True, 3),
		(TOY, False, 2),
		pytest.param(TOY, False, 3, marks=pytest.mark.slow),
	],
)
def test_the_toy_graph(name, gender_only, largest):
	"""Both versions of the thesis's toy graph, and the multi-labeled one with only
	each person's gender."""
	toy = read_graph(EXAMPLES / name / f"{name}.itgm")
	if gender_only:
		gender = frozenset({8, 9})
		toy = Graph(
			toy.num_vertices,
			toy.edges,
			[x & gender for x in toy.vertex_labels],
			toy.alphabets,
		)
	found = brute_force(toy, largest, vertices=True)
	results = []
	for duplicates in CHECKS:
		m = Miner(
			toy,
			min_instances=1,
			duplicates=duplicates,
			automorphisms="lookup",
			selection="greedy",
		)
		numbers = []
		for size in range(largest + 1):
			m.step()
			numbers.append(m.result().sizes[-1].patterns)
			assert numbers[-1] == sum(size_of(g) == size for g in found)
		results.append(scores(m.result()))
	assert all(result == results[0] for result in results)


def test_the_toy_graph_gives_the_patterns_of_the_thesis():
	"""The three patterns that the thesis reports for SUBDUE are the best three with up
	to 3 edges. The one with a friendship, last for SUBDUE, comes first."""
	toy = read_graph(EXAMPLES / SINGLE_LABEL_TOY / f"{SINGLE_LABEL_TOY}.itgm")
	person, twenties, male, medium = 0, 1, 3, 6
	friend, age, gender, income = range(4)

	def around_a_person(*others):
		edges = [UndirectedEdge({0, i}, {e}) for i, (e, _) in enumerate(others, 1)]
		labels = [person, *(v for _, v in others)]
		return Graph(len(labels), edges, labels, toy.alphabets)

	attributes = (age, twenties), (gender, male)
	expected = [
		around_a_person((friend, person), *attributes),
		around_a_person(*attributes, (income, medium)),
		around_a_person(*attributes),
	]
	found = mine(toy, top_k=3, max_size=3).patterns
	assert [canonical_graph(p.graph) for p in found] == [
		canonical_graph(g) for g in expected
	]


@pytest.mark.slow
@pytest.mark.parametrize(
	"name, size, saved", [(SINGLE_LABEL_TOY, 12, 183), (TOY, 4, 7)]
)
def test_a_whole_search_of_the_toy_graph(name, size, saved):
	"""What the guide says about searching without a largest size."""
	result = mine(read_graph(EXAMPLES / name / f"{name}.itgm"), top_k=1)
	best = result.patterns[0]
	assert result.complete
	assert (best.size, best.bits_saved) == (size, saved)
	assert len(best.instances) == 2


def test_repeated_triangles():
	"""Six triangles in a ring: the triangle is the best pattern."""
	edges = []
	for i in range(0, 18, 3):
		edges += [(i, i + 1), (i + 1, i + 2), (i, i + 2), (i + 2, (i + 3) % 18)]
	result = mine(undirected(18, edges), max_size=5)
	best = result.patterns[0]
	assert canonical_graph(best.graph) == canonical_graph(cycle(3))
	assert (best.size, best.num_instances, len(best.instances)) == (3, 6, 6)
	assert best.optimal


def test_steps():
	m = Miner(cycle(6), min_instances=1)
	assert m.size == -1
	for size, bound in ((0, 6), (1, 6), (2, 12), (3, 12), (4, 12), (5, 12), (6, 6)):
		assert not m.finished
		assert m.count_next() == bound
		m.step()
		assert m.size == size
		assert not m.result().complete
	m.step()
	assert m.finished
	assert m.result().complete
	assert m.count_next() == 0
	with pytest.raises(MiningError, match="finished"):
		m.step()


def test_the_store_is_emptied():
	m = Miner(star(6), min_instances=1)
	while not m.finished:
		m.step()
		assert len(m._store) == m.result().sizes[-1].patterns
	assert len(m._store) == 0


# -- beam search ------------------------------------------------------------------


def search_beam(data, everything, width):
	"""What a beam search finds, worked out from an extension graph with every pattern:
	the canonical form, score and number of instances of each pattern."""
	key = Extender(data).key
	graph, sizes = everything.extension_graph, {}

	def rank(p):
		return p.mdl, key(p.graph, *everything.instances(p.id).row(0))

	for p in graph.patterns:
		sizes.setdefault(p.size, []).append(p)
	beam, found = set(), []
	for size in range(everything.largest_size + 1):
		new = [
			p
			for p in sizes.get(size, [])
			if size == 0
			or (size == 1 and p.graph.edges)
			or beam & set(graph.parents(p.id))
		]
		found += new
		beam = {p.id for p in sorted(new, key=rank)[:width]}
	return {(canonical_graph(p.graph), p.mdl, p.num_instances) for p in found}


@settings(max_examples=60)
@given(
	st.one_of(mining_graphs(max_vertices=8, max_edges=10), multi_label_graphs(5, 5)),
	st.integers(1, 4),
	st.sampled_from(list(CHECKS)),
)
def test_a_beam_search_extends_the_best(data, width, duplicates):
	how = {
		"max_size": 4,
		"min_instances": 1,
		"selection": "greedy",
		"save_instances": "all",
		"extension_graph": True,
	}
	full = mine(data, **how)
	beam = mine(data, search="beam", beam_width=width, duplicates=duplicates, **how)
	expected = search_beam(data, full, width)
	patterns = beam.extension_graph.patterns
	assert len(patterns) == len(expected)
	assert {
		(canonical_graph(p.graph), p.mdl, p.num_instances) for p in patterns
	} == expected
	for p in patterns:
		assert len(beam.instances(p.id)) == p.num_instances
	best = sorted((p.mdl, p.size) for p in patterns if p.bits_saved > 0)
	assert [(p.mdl, p.size) for p in beam.patterns] == best[:10]
	assert beam.complete
	if beam.exhaustive:
		assert beam.extension_graph == full.extension_graph


@settings(max_examples=30)
@given(mining_graphs(max_vertices=8, max_edges=10), st.sampled_from(SELECTIONS))
def test_a_wide_beam_misses_nothing(data, selection):
	full = mine(data, max_size=4, selection=selection)
	beam = mine(data, max_size=4, selection=selection, search="beam", beam_width=999)
	assert beam == full
	assert beam.exhaustive and full.exhaustive


def test_what_a_beam_leaves_out():
	data = read_graph(EXAMPLES / SINGLE_LABEL_TOY / f"{SINGLE_LABEL_TOY}.itgm")
	how = {"search": "beam", "beam_width": 2}
	assert mine(data, max_size=0, **how).exhaustive  # the last size is not extended
	result = mine(data, max_size=3, **how)
	assert result.complete and not result.exhaustive
	m = Miner(data, **how)
	while not m.finished:
		m.step()
		assert len(m._store) <= 2  # the lists of the others are let go of
	assert "grown from the beam" in mine(data, **how).stopped
	assert not mine(data, max_size=1, watch=lambda s: s.stop(), **how).exhaustive


def test_importance_and_filter_steer_a_beam():
	data = read_graph(EXAMPLES / SINGLE_LABEL_TOY / f"{SINGLE_LABEL_TOY}.itgm")
	how = {"search": "beam", "beam_width": 1, "max_size": 3, "extension_graph": True}

	def grown(**functions):
		graph = mine(data, **how, **functions).extension_graph
		return {parent for parent, _ in graph.links}, graph.patterns

	extended, patterns = grown(importance=lambda c: -c.num_instances)
	for size in (1, 2):
		least = min(p.num_instances for p in patterns if p.size == size)
		(parent,) = (i for i in extended if patterns[i].size == size)
		assert patterns[parent].num_instances == least
	# A hidden pattern can be extended, and hiding all of them changes no step.
	assert grown(filter=lambda c: "hide")[0] == grown()[0]


# -- extending one pattern at a time ----------------------------------------------

ordered = st.sampled_from(ONE_AT_A_TIME)


@settings(max_examples=80)
@given(
	st.one_of(mining_graphs(max_vertices=8, max_edges=10), multi_label_graphs(5, 5)),
	ordered,
	st.sampled_from(list(CHECKS)),
	st.sampled_from(AUTOMORPHISMS),
	st.sampled_from(SELECTIONS),
	st.sampled_from([None, 3, 4]),
	st.sampled_from([1, 3, 12]),
	st.booleans(),
)
def test_any_order_finds_the_same(
	data, search, duplicates, automorphisms, selection, max_size, top_k, functions
):
	how = {"selection": selection, "max_size": max_size, "top_k": top_k}
	how |= {"extension_graph": True, "save_instances": "all"}
	if functions:
		# The importance changes with the second stage, and can get better or worse.
		how["importance"] = lambda c: c.data_length % 7 - len(c.instances)
		how["filter"] = lambda c: ("keep", "hide", "keep", "prune")[
			(len(c.all_instances) + c.graph.num_vertices) % 4
		]
	full = mine(data, **how)
	other = mine(
		data, search=search, duplicates=duplicates, automorphisms=automorphisms, **how
	)
	assert other.complete and other.exhaustive
	assert (other.sizes, other.stopped) == (full.sizes, full.stopped)
	assert (other.uncompressed, other.largest_size) == (
		full.uncompressed,
		full.largest_size,
	)
	assert [(p.mdl, p.size, p.importance) for p in other.patterns] == [
		(p.mdl, p.size, p.importance) for p in full.patterns
	]

	def named(result):
		graph = result.extension_graph
		names = [
			(canonical_graph(p.graph), p.mdl, p.num_instances, p.hidden)
			for p in graph.patterns
		]
		assert [p.id for p in graph.patterns] == list(range(len(names)))
		for p in graph.patterns:
			assert len(result.instances(p.id)) == p.num_instances
		return set(names), {(names[a], names[b]) for a, b in graph.links}

	assert named(other) == named(full)


@pytest.mark.parametrize("search", ["depth-first", "best-first"])
def test_the_order_of_a_search(search):
	data = read_graph(EXAMPLES / SINGLE_LABEL_TOY / f"{SINGLE_LABEL_TOY}.itgm")
	key = Extender(data).key
	smallest, new, waiting, extended = [], [], [], []

	def rank(p):
		return p.mdl, p.size, key(p.graph, *smallest[p.id])

	def keep(candidate):
		smallest.append(candidate.all_instances.row(0))
		return True

	def watch(status):
		if status.pattern is not None:
			new.append(status.pattern)
			return
		lists = [x for x in waiting if x]
		if search == "best-first":
			lists.sort(key=lambda x: min(map(rank, x)), reverse=True)
		parent = min(lists[-1], key=rank)
		lists[-1].remove(parent)
		extended.append(parent)
		assert status.size == parent.size + 1
		assert {p.size for p in new} <= {status.size}
		waiting.append(new.copy())
		new.clear()
		assert status.extended == len(extended)
		assert status.to_extend == len(extended) + sum(map(len, waiting))

	m = Miner(data, search=search, selection="greedy", filter=keep, watch=watch)
	m.step()
	waiting.append(new.copy())
	new.clear()
	for _ in range(60):
		m.step()
	assert len({p.size for p in extended}) > 3


@pytest.mark.parametrize("search", ONE_AT_A_TIME)
def test_limits_of_an_ordered_search(search):
	data = read_graph(EXAMPLES / SINGLE_LABEL_TOY / f"{SINGLE_LABEL_TOY}.itgm")
	result = mine(data, search=search, max_patterns=100)
	assert result.stopped == "it reached max_patterns 100"
	assert not result.complete and not result.exhaustive
	assert 100 <= sum(x.patterns for x in result.sizes) < 200
	assert result.largest_size > 3  # it reaches large patterns early
	assert result.patterns
	assert mine(data, search=search, max_size=0).sizes == mine(data, max_size=0).sizes
	assert mine(Graph(3), search=search) == mine(Graph(3))


@pytest.mark.parametrize("search", ONE_AT_A_TIME)
def test_an_ordered_search_keeps_the_memory_small(search, monkeypatch):
	data = complete(6)
	how = {"search": search, "min_instances": 1, "selection": "greedy"}
	monkeypatch.setattr(miner, "MAX_INSTANCES", 100)
	# The 6 vertices and 15 edges fit, but not the 120 ways to extend an edge.
	result = mine(data, **how)
	assert not result.complete
	assert "not extended, to keep at most 100 inst" in result.stopped
	assert result.largest_size == 1
	monkeypatch.setattr(miner, "MAX_INSTANCES", 20)
	result = mine(data, **how)
	assert result.stopped == "the data has more than 20 vertices and edges"
	assert not result.patterns and not result.complete


@pytest.mark.parametrize("search", ONE_AT_A_TIME)
def test_stepping_through_an_ordered_search(search):
	data = read_graph(EXAMPLES / SINGLE_LABEL_TOY / f"{SINGLE_LABEL_TOY}.itgm")
	m = Miner(data, search=search, max_size=3)
	with pytest.raises(MiningError, match="no pattern to skip"):
		m.skip()
	most = m.count_next()
	m.step()
	assert sum(x.instances for x in m.result().sizes) <= most
	assert m.size == 1
	while not m.finished:
		held, most = len(m._store), m.count_next()
		before = m.result().sizes
		m.step()
		assert len(m._store) >= held - 1
		new = sum(x.instances for x in m.result().sizes)
		assert new - sum(x.instances for x in before) <= most
	assert len(m._store) == 0
	assert m.finish(True, "it reached max_size 3") == mine(
		data, search=search, max_size=3
	)
	with pytest.raises(MiningError, match="finished"):
		m.step()
	with pytest.raises(MiningError, match="cannot skip"):
		Miner(data).skip()
	m = Miner(data, search=search, max_size=3)
	m.step()
	while not m.finished:
		m.skip()
	assert not m.result().complete
	assert len(m._store) == 0


@pytest.mark.parametrize("search", ONE_AT_A_TIME)
@pytest.mark.parametrize("count", [1, 5, 40, 90])
def test_stopping_an_ordered_search(search, count):
	data = read_graph(EXAMPLES / SINGLE_LABEL_TOY / f"{SINGLE_LABEL_TOY}.itgm")

	def watch(status):
		if status.pattern is not None and status.pattern.id == count - 1:
			status.stop("enough")

	result = mine(data, search=search, watch=watch, extension_graph=True)
	assert result.stopped == "enough" and not result.complete
	# Everything found before is there.
	assert [p.id for p in result.extension_graph.patterns] == list(range(count))
	assert sum(x.patterns for x in result.sizes) == count


@pytest.mark.parametrize("search", ONE_AT_A_TIME)
def test_an_ordered_search_that_fails(search):
	data = read_graph(EXAMPLES / SINGLE_LABEL_TOY / f"{SINGLE_LABEL_TOY}.itgm")

	def fail(candidate):
		if candidate.size == 3:
			raise ZeroDivisionError("mine")
		return True

	m = Miner(data, search=search, filter=fail)
	with pytest.raises(ZeroDivisionError, match="mine"):
		while True:
			m.step()
	assert m.result().patterns
	with pytest.raises(MiningError, match="cannot go on"):
		m.step()


@pytest.mark.parametrize("search", ONE_AT_A_TIME)
def test_saving_an_ordered_search(tmp_path, search):
	data = read_graph(EXAMPLES / SINGLE_LABEL_TOY / f"{SINGLE_LABEL_TOY}.itgm")
	for i, how in enumerate(({"max_size": 3}, {"max_patterns": 60})):
		result = mine(
			data, search=search, extension_graph=True, save_instances="all", **how
		)
		result.save(tmp_path / str(i))
		with open_run(tmp_path / str(i)) as run:
			assert run.settings == result._origin.settings
			again = run.result()
			assert again.complete == result.complete
			assert [run.with_instances(p) for p in run.patterns()] == list(
				result.extension_graph.patterns
			)
			for p in result.patterns:
				assert list(run.instances(p.id)) == list(result.instances(p.id))
		assert check_run(tmp_path / str(i)) == []
	kept = mine(data, search=search, save_instances="all", max_size=3)
	for p in kept.patterns:
		assert len(kept.instances(p.id)) == p.num_instances


def test_choosing_the_largest_size(monkeypatch):
	data = complete(6)
	full = mine(data, min_instances=1, max_size=4, selection="greedy")
	assert full.complete
	assert full.largest_size == 4
	monkeypatch.setattr(miner, "MAX_INSTANCES", 100)
	part = mine(data, min_instances=1, selection="greedy")
	assert not part.complete
	assert part.largest_size == 1  # 15 edges, each next to 8 others: 120 ways


def test_max_size_zero_and_data_without_edges():
	assert mine(cycle(5), max_size=0).largest_size == 0
	result = mine(Graph(3))
	assert result.complete
	assert result.largest_size == 1


def test_running_out_of_memory(monkeypatch):
	def fail(self):
		raise MemoryError

	monkeypatch.setattr(Miner, "step", fail)
	with pytest.raises(MiningError, match="out of memory"):
		mine(cycle(5), max_size=3)


def test_two_stage_scores_the_best_again():
	data = complete(7)
	two, greedy, auto = (
		mine(data, max_size=3, selection=s) for s in ("two-stage", "greedy", "auto")
	)
	assert scores(two) == scores(auto)
	assert all(not p.optimal for p in greedy.patterns)


@pytest.mark.parametrize("search", ["breadth-first", "best-first"])
def test_how_many_are_scored_again(search):
	"""Those that are have the better score, and the others the first one."""
	data = random_labeled(3)
	how = {"max_size": 3, "extension_graph": True, "search": search}
	greedy = mine(data, selection="greedy", **how).extension_graph.patterns
	auto = mine(data, selection="auto", **how).extension_graph.patterns
	better = []
	for number in (1, 4, 1000):
		result = mine(data, top_k=1, rescore=number, **how)
		found = result.extension_graph.patterns
		mdl = [
			{canonical_graph(p.graph): p.mdl for p in x} for x in (found, greedy, auto)
		]
		for size in range(4):
			first = sorted((p.mdl, p.id) for p in greedy if p.size == size)
			again = {number for _, number in first[:number]}
			for p in greedy:
				if p.size == size:
					g = canonical_graph(p.graph)
					assert mdl[0][g] == mdl[2 if p.id in again else 1][g]
		better.append(result.patterns[0].mdl)
	assert better == sorted(better, reverse=True)
	# As many as the search returns are always scored again.
	top = mine(data, top_k=7, rescore=1, **how)
	assert top == mine(data, top_k=7, rescore=7, **how)


def random_labeled(seed):
	rng = random.Random(seed)
	pairs = rng.sample(list(combinations(range(24), 2)), 44)
	labels = [[rng.randrange(2)] for _ in range(24)]
	edges = [UndirectedEdge(p) for p in pairs]
	return Graph(24, edges, labels, Alphabets(2, 0, 0))


def test_bad_arguments():
	data = cycle(4)
	for how, message in (
		({"top_k": 0}, "top_k must be an int >= 1"),
		({"min_instances": True}, "min_instances must be"),
		({"max_size": -1}, "max_size must be an int >= 0"),
		({"duplicates": "x"}, "unknown duplicates 'x'.*'auto', .*'backward'"),
		({"automorphisms": "x"}, "unknown automorphisms 'x'"),
		({"selection": Method.AUTO}, "unknown selection"),
	):
		with pytest.raises(MiningError, match=message):
			mine(data, **how)
	with pytest.raises(MiningError, match="data must be a Graph"):
		mine("x")
	with pytest.raises(GraphTypeError):
		mine(data, graph_type=GraphType(directedness=Directedness.DIRECTED))
