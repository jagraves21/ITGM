"""Tests for src/itgm/compression/select.py, candidates.py and exact.py."""

import random
from itertools import islice, permutations, product

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import Alphabets, Graph, Labeling, UndirectedEdge, _backend
from itgm.codes import CodeConfig
from itgm.codes.integers import EliasGamma
from itgm.codes.matrix import COUNT_CODES
from itgm.compression import (
	Instance,
	Method,
	Mode,
	Objective,
	compressed_length,
	find_instances,
	select,
	select_instances,
)
from itgm.compression.candidates import Candidates, add
from itgm.compression.compress import _prepare
from itgm.compression.exact import LimitReached, enumerate_sets, sweep
from itgm.compression.select import STEPS_PER_SET, _distinct
from itgm.errors import CompressionError
from tests.strategies import compression_cases

ADDITIVE = (Mode.LOSSLESS, Mode.NON_COLLAPSING)
SIZE = Objective.SIZE


def all_instances(data, pattern):
	"""Every instance of a small pattern, one mapping at a time."""
	whole = data.minimal_type().vertex_labeling is not Labeling.MULTI

	def fits(want, have):
		return want == have if whole else want <= have

	for f in permutations(range(data.num_vertices), pattern.num_vertices):
		if not all(
			fits(pattern.vertex_labels[x], data.vertex_labels[v])
			for x, v in enumerate(f)
		):
			continue
		options = []
		for h in pattern.edges:
			if isinstance(h, UndirectedEdge):
				image = UndirectedEdge({f[x] for x in h.vertices})
			else:
				image = type(h)({f[x] for x in h.tail}, {f[x] for x in h.head})
			options.append(
				[
					j
					for j, e in enumerate(data.edges)
					if type(e) is type(h)
					and e.endpoint_key() == image.endpoint_key()
					and h.labels <= e.labels
				]
			)
		for edges in product(*options):
			if len(set(edges)) == len(edges):
				yield Instance(f, edges)


@st.composite
def selection_cases(draw, max_candidates=9, **sizes):
	"""``(D, H, candidates)`` with candidates that may overlap or repeat."""
	d, h, planted = draw(compression_cases(**sizes))
	found = list(islice(all_instances(d, h), 400))
	draw(st.randoms(use_true_random=False)).shuffle(found)
	return d, h, [*planted, *found[: max_candidates - len(planted)]]


def brute_force(d, h, candidates, objective, **how):
	"""The best score, by measuring every disjoint set."""
	best = None
	for chosen in enumerate_sets(candidates, 10**6):
		length = compressed_length(d, h, [candidates[i] for i in chosen], **how)
		score = objective.score(len(chosen), length)
		best = score if best is None else min(best, score)
	return best


def score(selection, objective):
	return objective.score(len(selection.instances), selection.length)


def hub_graph(n=60, seed=1):
	"""A graph with a few high-degree vertices and many triangles."""
	rng = random.Random(seed)
	pairs, ends = set(), [0, 1]
	for v in range(2, n):
		for u in {rng.choice(ends) for _ in range(4)}:
			pairs.add((u, v))
			ends += [u, v]
	return Graph(n, [UndirectedEdge(p) for p in sorted(pairs)])


def triangles(g):
	where = {tuple(sorted(e.vertices)): j for j, e in enumerate(g.edges)}
	return [
		Instance([a, b, c], [where[a, b], where[b, c], where[a, c]])
		for a, b in where
		for c in range(b + 1, g.num_vertices)
		if (b, c) in where and (a, c) in where
	]


TRIANGLE = Graph(3, [UndirectedEdge(p) for p in ((0, 1), (1, 2), (0, 2))])


@settings(max_examples=60, deadline=None)
@given(selection_cases(), st.booleans(), st.sampled_from(COUNT_CODES))
def test_parts_add_up_to_the_length(case, theoretical, count_code):
	d, h, candidates = case
	config = CodeConfig(count_code=count_code)
	for mode in ADDITIVE:
		scheme, _ = _prepare(d, h, (), mode, None, True)
		c = Candidates(d, candidates, scheme, config, theoretical)
		for chosen in enumerate_sets(candidates, 10**6):
			assert c.length(chosen) == pytest.approx(
				compressed_length(
					d,
					h,
					[candidates[i] for i in chosen],
					mode,
					config=config,
					theoretical=theoretical,
				)
			)


@settings(max_examples=60, deadline=None)
@given(selection_cases(), st.booleans(), st.sampled_from(COUNT_CODES))
def test_bound_is_a_lower_bound(case, theoretical, count_code):
	d, h, candidates = case
	config = CodeConfig(count_code=count_code)
	for mode in ADDITIVE:
		scheme, _ = _prepare(d, h, (), mode, None, True)
		c = Candidates(d, candidates, scheme, config, theoretical)
		for chosen in enumerate_sets(candidates, 10**6):
			for cut in range(len(chosen) + 1):
				k, change, _ = c.total(chosen[:cut])
				k2, change2, _ = c.total(chosen)
				least = c.least_graph_length(k, change, k2 - k)
				assert least <= c.graph_length(k2, change2) + 1e-6
				assert add(change, c.total(chosen[cut:])[1]) == change2


@settings(max_examples=100, deadline=None)
@given(
	selection_cases(),
	st.sampled_from(Mode),
	st.sampled_from(Objective),
	st.booleans(),
)
def test_every_method_against_brute_force(case, mode, objective, theoretical):
	d, h, candidates = case
	how = {"mode": mode, "theoretical": theoretical}
	if mode is Mode.LOSSLESS_PORTS:  # another layout can also change other costs
		candidates = _distinct(
			candidates, lambda x: compressed_length(d, h, [x], **how)
		)
	best = brute_force(d, h, candidates, objective, **how)
	scores = {}
	for method in Method:
		s = select_instances(
			d, h, candidates, method=method, objective=objective, **how
		)
		assert s.length == pytest.approx(compressed_length(d, h, s.instances, **how))
		assert set(s.instances) <= set(candidates)
		assert s.method is not Method.AUTO
		scores[method] = score(s, objective)
		assert s.optimal == (s.method is Method.EXACT)
		if s.optimal:
			assert scores[method] == pytest.approx(best, abs=2e-6)
	assert scores[Method.EXACT] <= scores[Method.SWAPS] <= scores[Method.GREEDY]
	if objective is Objective.LENGTH:
		assert scores[Method.GREEDY][0] <= compressed_length(d, h, [], **how) + 1e-6


@settings(max_examples=100, deadline=None)
@given(
	selection_cases(),
	st.sampled_from(ADDITIVE),
	st.sampled_from(Objective),
	st.booleans(),
)
def test_sweep_finds_the_best_when_it_barely_wins(case, mode, objective, theoretical):
	"""With a score to beat this close, nearly every partial choice is dropped, so
	a bound that is slightly too high would lose the best set."""
	d, h, candidates = case
	how = {"mode": mode, "theoretical": theoretical}
	first, second = best = brute_force(d, h, candidates, objective, **how)
	scheme, _ = _prepare(d, h, (), mode, None, True)
	c = Candidates(d, candidates, scheme, CodeConfig(), theoretical)
	found = sweep(c, objective.score, (first, second + 0.001), 10**6)
	assert found is not None
	assert objective.score(len(found), c.length(found)) == pytest.approx(best, abs=2e-6)
	assert sweep(c, objective.score, (first, second - 0.001), 10**6) is None


@settings(max_examples=30, deadline=None)
@given(selection_cases(), st.randoms(use_true_random=False), st.sampled_from(Method))
def test_order_and_repeats_do_not_matter(case, rng, method):
	d, h, candidates = case
	s = select_instances(d, h, candidates, method=method)
	again = [*candidates, *candidates[:3]]
	rng.shuffle(again)
	assert select_instances(d, h, again, method=method) == s


def test_same_vertices_and_edges_count_once():
	d = Graph(3, [UndirectedEdge(p) for p in ((0, 1), (1, 2), (0, 2))])
	turned = [Instance([0, 1, 2], [0, 1, 2]), Instance([1, 2, 0], [1, 2, 0])]
	s = select_instances(d, TRIANGLE, turned, objective="size")
	assert s.instances == (turned[0],)


def test_cheapest_layout_is_kept():
	pattern = Graph(2, [], [{0}, {0, 1}], Alphabets(4, 1, 1))
	d = Graph(3, [], [{0, 1}, {0, 1, 2}, {3}], Alphabets(4, 1, 1))
	layouts = [Instance([0, 1]), Instance([1, 0])]
	lengths = [compressed_length(d, pattern, [x]) for x in layouts]
	assert lengths[0] != lengths[1]
	s = select_instances(d, pattern, layouts, objective="size")
	assert s.length == min(lengths)


def test_shortest_length_can_leave_instances_out():
	d = hub_graph(100, seed=0)
	found = triangles(d)
	shortest = select_instances(d, TRIANGLE, found, method="exact")
	largest = select_instances(d, TRIANGLE, found, method="exact", objective="size")
	assert len(shortest.instances) < len(largest.instances)
	assert shortest.length < largest.length


def test_larger_graph_methods_agree_with_their_order():
	d = hub_graph(100, seed=5)
	found = triangles(d)
	for mode in Mode:
		greedy = select_instances(d, TRIANGLE, found, mode, method="greedy")
		swaps = select_instances(d, TRIANGLE, found, mode, method="swaps")
		assert swaps.length <= greedy.length
		if mode in ADDITIVE:
			exact = select_instances(d, TRIANGLE, found, mode, method="exact")
			assert exact.length <= swaps.length


def test_exact_solves_separate_groups_quickly():
	groups = 60
	pairs = [
		(4 * g + a, 4 * g + b)
		for g in range(groups)
		for a in range(4)
		for b in range(a)
	]
	d = Graph(4 * groups, [UndirectedEdge(p) for p in sorted(map(sorted, pairs))])
	s = select_instances(d, TRIANGLE, triangles(d), method="exact")
	assert len(s.instances) == groups


def test_limit():
	d = hub_graph()
	found = triangles(d)
	for mode in Mode:
		with pytest.raises(CompressionError, match="more than 10 steps"):
			select_instances(d, TRIANGLE, found, mode, method="exact", limit=10)
		auto = select_instances(d, TRIANGLE, found, mode, limit=10)
		assert auto.method is Method.SWAPS
		assert not auto.optimal
		assert auto == select_instances(d, TRIANGLE, found, mode, method="swaps")


@pytest.mark.parametrize("mode", Mode)
def test_auto_stops_swaps_at_its_limit(mode, monkeypatch):
	"""However few steps it may take, the set is valid and no worse than greedy's."""
	monkeypatch.setattr(_backend, "_active", _backend.load("python"))
	d = hub_graph(60, seed=5)
	found = triangles(d)
	greedy = select_instances(d, TRIANGLE, found, mode, method="greedy")
	swaps = select_instances(d, TRIANGLE, found, mode, method="swaps")
	if mode is Mode.LOSSLESS:
		assert swaps.length < greedy.length
	lengths = []
	for limit in (0, 1, 10, 100, 1000, 10**6):
		monkeypatch.setattr(select, "AUTO_SWAPS_LIMIT", limit)
		auto = select_instances(d, TRIANGLE, found, mode, limit=0)
		assert auto.method is Method.SWAPS and not auto.optimal
		assert auto.length == compressed_length(d, TRIANGLE, auto.instances, mode)
		lengths.append(auto.length)
	assert lengths[0] == greedy.length
	assert max(lengths) == greedy.length
	assert lengths[-1] == swaps.length


@pytest.mark.slow
def test_both_backends_stop_swaps_at_the_same_step():
	"""Paths of 4 edges in a dense graph, which take more steps than the limit."""
	r = random.Random(1)
	pairs = sorted(r.sample([(a, b) for b in range(16) for a in range(b)], 48))
	d = Graph(16, [UndirectedEdge(p) for p in pairs])
	path = Graph(5, [UndirectedEdge((i, i + 1)) for i in range(4)])
	found = tuple(find_instances(d, path))
	args = (d, path, found, Mode.LOSSLESS, None, CodeConfig(), False, False)
	how = (Method.AUTO, Objective.LENGTH, 0)
	backends = [_backend.load(name) for name in _backend.available()]
	results = [b.select_instances(*args, *how) for b in backends]
	assert all(result == results[0] for result in results)


@pytest.mark.parametrize("mode", [Mode.COLLAPSING, Mode.LOSSLESS_PORTS])
def test_limit_with_more_disjoint_instances_than_pythons_recursion_limit(mode):
	k = 1100
	d = Graph(2 * k, [UndirectedEdge({2 * i, 2 * i + 1}) for i in range(k)])
	h = Graph(2, [UndirectedEdge({0, 1})])
	found = [Instance([2 * i, 2 * i + 1], [i]) for i in range(k)]
	limit = (k + 100) * STEPS_PER_SET
	with pytest.raises(CompressionError, match=f"more than {limit} steps"):
		select_instances(d, h, found, mode, method="exact", limit=limit)
	auto = select_instances(d, h, found, mode, limit=limit)
	assert auto.method is Method.SWAPS and len(auto.instances) == k


def test_sets_come_in_depth_first_order():
	instances = [Instance([0]), Instance([1]), Instance([0, 2]), Instance([3])]
	sets = [[], [0], [0, 1], [0, 1, 3], [0, 3], [1], [1, 2], [1, 2, 3], [1, 3]]
	sets += [[2], [2, 3], [3]]
	assert list(enumerate_sets(instances, len(sets))) == sets
	with pytest.raises(LimitReached):
		list(enumerate_sets(instances, len(sets) - 1))


def test_no_candidates():
	d = hub_graph()
	for mode, method, objective in product(Mode, Method, Objective):
		s = select_instances(d, TRIANGLE, [], mode, method=method, objective=objective)
		assert s.instances == ()
		assert s.length == compressed_length(d, TRIANGLE, [], mode)


def test_config_is_used():
	d = hub_graph()
	found = triangles(d)
	config = CodeConfig(integer_code=EliasGamma())
	s = select_instances(d, TRIANGLE, found, config=config)
	assert s.length == compressed_length(d, TRIANGLE, s.instances, config=config)


def test_errors():
	d = hub_graph()
	found = triangles(d)
	with pytest.raises(CompressionError, match="unknown method 'best'"):
		select_instances(d, TRIANGLE, found, method="best")
	with pytest.raises(CompressionError, match="unknown objective 'most'"):
		select_instances(d, TRIANGLE, found, objective="most")
	for limit in (-1, True, 2.5):
		with pytest.raises(CompressionError, match="limit must be"):
			select_instances(d, TRIANGLE, found, limit=limit)
	bad = Instance(found[0].vertices, found[1].edges)
	with pytest.raises(CompressionError, match="candidate 2: "):
		select_instances(d, TRIANGLE, [*found[:2], bad])


def test_candidates_need_an_additive_mode():
	scheme, _ = _prepare(TRIANGLE, TRIANGLE, (), Mode.COLLAPSING, None, True)
	with pytest.raises(ValueError, match="not additive"):
		Candidates(TRIANGLE, (), scheme, CodeConfig(), False)
