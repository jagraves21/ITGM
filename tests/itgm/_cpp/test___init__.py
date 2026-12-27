"""Tests for src/itgm/_cpp/__init__.py: the C++ backend against the pure one.

Every function of the backend API must give the same results, and raise the same
errors with the same messages, in both backends. The tests are skipped when the
C++ extension was not built, unless ITGM_REQUIRE_CPP=1.
"""

import copy
import os
import pickle
import random
import signal
import threading
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm import (
	DirectedEdge,
	Graph,
	GraphType,
	Labeling,
	UndirectedEdge,
	_backend,
	_pure,
)
from itgm.codes.bits import BitReader
from itgm.codes.canonical import CANONICAL_FORMS, relabel
from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode
from itgm.codes.integers import INTEGER_CODES
from itgm.codes.matrix import COUNT_CODES
from itgm.compression import Instance, Method, Mode, Objective
from itgm.compression.find import count_distinct
from itgm.errors import CompressionError, DecodeError
from tests.strategies import compression_cases, graphs

try:
	cpp = _backend.load("cpp")
except ImportError:
	if os.environ.get("ITGM_REQUIRE_CPP", "") not in {"", "0"}:
		raise
	pytest.skip("the C++ extension is not built", allow_module_level=True)

CONFIGS = [
	CodeConfig(count_code=count, integer_code=integer)
	for count in COUNT_CODES
	for integer in INTEGER_CODES
]


def shuffled(g, seed):
	rng = random.Random(seed)
	vs = list(range(g.num_vertices))
	es = list(range(len(g.edges)))
	rng.shuffle(vs)
	rng.shuffle(es)
	return relabel(g, vs, es)


def same_outcome(f, *args):
	"""Call f on both backends; both return the same value or raise the same."""
	outcomes = []
	for backend in (_pure, cpp):
		try:
			outcomes.append(("ok", getattr(backend, f)(*args)))
		except Exception as exc:  # noqa: BLE001 - compared below
			outcomes.append((type(exc), str(exc)))
	assert outcomes[0] == outcomes[1]
	return outcomes[0]


def test_the_backends_have_the_same_functions():
	def api(module):
		return {
			name
			for name, value in vars(module).items()
			if callable(value)
			and getattr(value, "__module__", None) == module.__name__
			and not name.startswith("_")
		}

	assert api(cpp) == api(_pure)


@pytest.mark.parametrize("form", CANONICAL_FORMS)
@given(graphs(max_vertices=7, max_edges=9))
def test_canonical_order(form, g):
	same_outcome("canonical_order", g, form)


@given(graphs(max_vertices=6, max_edges=8), st.integers(0, 2**32))
def test_is_isomorphic(g, seed):
	h = shuffled(g, seed)
	assert same_outcome("is_isomorphic", g, h) == ("ok", True)


@given(graphs(max_vertices=4, max_edges=4), graphs(max_vertices=4, max_edges=4))
def test_is_isomorphic_on_pairs(g, h):
	same_outcome("is_isomorphic", g, h)


def test_canonical_order_of_large_sparse_graphs():
	# Many small, alike components and long paths: the cases the component
	# search and splitter refinement are for.
	rng = random.Random(5)
	n = 300
	edges = [UndirectedEdge({v, v + 1}) for v in range(0, 120, 2)]
	edges += [UndirectedEdge({v, v + 1}) for v in range(120, 250)]
	edges += [UndirectedEdge(rng.sample(range(250, 300), 2)) for _ in range(30)]
	g = Graph(n, edges)
	same_outcome("canonical_order", g, "refined")
	assert cpp.is_isomorphic(g, shuffled(g, 1))


@pytest.mark.parametrize("config", CONFIGS, ids=str)
@given(graphs(max_vertices=6, max_edges=8))
def test_code_parts_and_lengths(config, g):
	for t in (g.minimal_type(), GraphType.general()):
		code = GraphCode(t, g.alphabets, config)
		g2 = g.as_type(t)
		same_outcome("code_parts", code, g2)
		same_outcome("code_length", code, g2, False)
		exact = _pure.code_length(code, g2, True)
		assert cpp.code_length(code, g2, True) == pytest.approx(exact, rel=1e-12)


@given(graphs(max_vertices=6, max_edges=8), st.sampled_from(["", "0", "1", "0110"]))
def test_code_decode_from(g, extra):
	code = GraphCode(g.minimal_type(), g.alphabets)
	bits = str(code.encode(g)) + extra
	readers = [BitReader(bits), BitReader(bits)]
	pure = _pure.code_decode_from(code, readers[0])
	fast = cpp.code_decode_from(code, readers[1])
	assert pure == fast
	assert readers[0].position == readers[1].position == len(bits) - len(extra)


@pytest.mark.parametrize(
	"bits",
	["", "0", "1", "00000", "0110", "011000110001100011011001", "0110001100"],
)
def test_decode_errors_match(bits):
	code = GraphCode(GraphType(), g_alphabets())
	outcomes = []
	for backend in (_pure, cpp):
		with pytest.raises(DecodeError) as info:
			backend.code_decode_from(code, BitReader(bits))
		outcomes.append(str(info.value))
	assert outcomes[0] == outcomes[1]


def test_huge_decoded_counts_raise_in_both():
	# The C++ code stops at counts above 64 bits; Python runs out of bits later.
	code = GraphCode(GraphType(), g_alphabets())
	for backend in (_pure, cpp):
		with pytest.raises(DecodeError):
			backend.code_decode_from(code, BitReader("0" * 70 + "1"))


def g_alphabets():
	from itgm import Alphabets

	return Alphabets()


@given(st.integers(0, 300).flatmap(lambda n: st.tuples(st.just(n), st.integers(0, n))))
def test_subset_ranks(nk):
	n, k = nk
	rng = random.Random(n * 1000 + k)
	items = sorted(rng.sample(range(n), k))
	rank = same_outcome("rank_subset", items, n)[1]
	assert same_outcome("unrank_subset", rank, n, k) == ("ok", tuple(items))


@pytest.mark.parametrize(("n", "k"), [(200000, 400), (100000, 1000), (40000, 2500)])
def test_large_subset_ranks(n, k):
	rng = random.Random(n + k)
	items = sorted(rng.sample(range(n), k))
	rank = same_outcome("rank_subset", items, n)[1]
	assert cpp.unrank_subset(rank, n, k) == tuple(items)


def test_the_cpp_copy_of_a_graph_is_kept():
	g = Graph(3, [UndirectedEdge({0, 1})])
	first = cpp._graph(g)
	assert cpp._graph(g) is first


@given(graphs(max_vertices=5, max_edges=6))
def test_length_checks_match(g):
	# Every graph against the simplest code: both backends accept it or raise the
	# same error. The C++ copy is made first, so the C++ check runs.
	from itgm import Alphabets

	cpp._graph(g)
	for t in (GraphType(), g.minimal_type()):
		for alphabets in (Alphabets(), Alphabets(1, 1, 1)):
			code = GraphCode(t, alphabets)
			same_outcome("code_length", code, g, False)


def test_lengths_move_to_cpp_on_the_second_call():
	g = Graph(3, [UndirectedEdge({0, 1})])
	code = GraphCode(g.minimal_type(), g.alphabets)
	first = cpp.code_length(code, g, False)
	assert "_core_graph" not in g.__dict__
	assert cpp.code_length(code, g, False) == first
	assert "_core_graph" in g.__dict__


# -- compression ------------------------------------------------------------------

COMPRESSION_CONFIGS = [CodeConfig(), *CONFIGS[:4]]


def data_types(d):
	"""``None`` (the minimal type) and a type with every flag the data allows."""
	general = GraphType.general()
	yield None
	yield replace(
		general,
		**{
			name: Labeling.NONE
			for name in ("vertex_labeling", "undirected_labeling", "directed_labeling")
			if getattr(d.minimal_type(), name) is Labeling.NONE
		},
	)


@given(compression_cases())
def test_find_instances(case):
	d, h, _ = case
	found = same_outcome("find_instances", d, h, None)[1]
	assert all(type(x.vertices) is tuple and type(x.edges) is tuple for x in found)
	for limit in (0, len(found) - 1, len(found), 2**70):
		same_outcome("find_instances", d, h, max(0, limit))


@pytest.mark.parametrize("family", ["simple", "directed", "mixed", "hyper"])
def test_find_larger_patterns(family):
	"""Patterns cut out of larger graphs, with few labels, so many are symmetric."""
	rng = random.Random(family)
	for _ in range(25):
		n = 14
		edges = []
		for _ in range(18):
			ends = rng.sample(range(n), 3)
			if family == "hyper":
				edges.append(UndirectedEdge(ends[: rng.randint(1, 3)]))
			elif family == "directed" or (family == "mixed" and rng.random() < 0.5):
				edges.append(DirectedEdge(ends[0], ends[1]))
			else:
				edges.append(UndirectedEdge(ends[:2]))
		d = Graph(n, edges)
		chosen = [rng.randrange(18)]
		for _ in range(rng.randint(1, 5)):
			on = {v for e in chosen for v in edges[e].all_vertices()}
			around = {e for v in on for e in d.incident_edges(v)} - {*chosen}
			chosen += rng.sample(sorted(around), min(1, len(around)))
		on = sorted({v for e in chosen for v in edges[e].all_vertices()})
		new = [*on, *(v for v in range(n) if v not in on)]
		moved = relabel(d, new, chosen)
		h = Graph(len(on), moved.edges)
		outcome, found = same_outcome("find_instances", d, h, 20_000)
		assert outcome == "ok"
		assert found


def same_length(*args):
	d, h, instances, mode, t, config, check = args
	cpp._graph(d)  # so that the C++ code finds the length
	exact = same_outcome("compressed_length", *args[:6], False, check)
	if exact[0] == "ok":
		assert type(exact[1]) is int
		lengths = [
			b.compressed_length(d, h, instances, mode, t, config, True, check)
			for b in (_pure, cpp)
		]
		assert lengths[1] == pytest.approx(lengths[0], rel=1e-12)
	return exact


@pytest.mark.parametrize("mode", Mode)
@given(compression_cases(), st.sampled_from(COMPRESSION_CONFIGS))
def test_compressed_length(mode, case, config):
	d, h, instances = case
	for t in data_types(d):
		for check in (True, False):
			for some in ((), tuple(instances[:1]), tuple(instances)):
				args = (d, h, some, mode, t, config, check)
				assert same_length(*args)[0] == "ok"


@given(compression_cases(), st.data())
def test_compressed_length_of_bad_instances(case, data):
	# Any numbers in range or a little out of it, in instances that may overlap.
	d, h, _ = case
	vertices = st.integers(0, d.num_vertices)
	edges = st.integers(0, d.num_edges())
	sizes = st.sampled_from([0, 0, 0, 0, 1])
	bad = st.builds(
		Instance,
		sizes.flatmap(
			lambda more: st.lists(
				vertices,
				min_size=h.num_vertices + more,
				max_size=h.num_vertices + more,
			)
		),
		st.lists(edges, min_size=h.num_edges(), max_size=h.num_edges()),
	)
	instances = tuple(data.draw(st.lists(bad, min_size=1, max_size=4)))
	same_length(d, h, instances, Mode.LOSSLESS, None, CodeConfig(), True)


def test_bad_compression_arguments():
	d = Graph(4, [UndirectedEdge({0, 1}), UndirectedEdge({2, 3})])
	h = Graph(2, [UndirectedEdge({0, 1})])
	good = Instance([0, 1], [0])
	labeled = Graph(2, [UndirectedEdge({0, 1})], [0, 0])
	rest = (CodeConfig(), False)
	cpp._graph(d)
	for args in [
		("d", h, (good,), "lossless", None),
		(d, "h", (good,), "lossless", None),
		(d, h, ("x",), "lossless", None),
		(d, h, (good,), "best", None),
		(d, h, (good,), "lossless", "simple"),
		(labeled, h, (good,), "lossless", GraphType()),
		(d, labeled, (good,), "lossless", None),
		(d, h, (good, good), "lossless", None),
		(d, h, (Instance([0, 2], [0]),), "lossless", None),
		(d, h, (Instance([2**31, 0], [0]),), "lossless", None),
		(d, h, (Instance([0, 1], [2**64]),), "lossless", None),
	]:
		for check in (True, False):
			outcome = same_outcome("compressed_length", *args, *rest, check)
			if check:
				assert outcome[0] is CompressionError
			same_outcome(
				"select_instances",
				*(*args, *rest, check, Method.AUTO, Objective.LENGTH, 1000),
			)


@pytest.mark.parametrize("mode", Mode)
@given(
	compression_cases(max_extra_edges=5),
	st.sampled_from(Method),
	st.sampled_from(Objective),
	st.sampled_from([0, 5, 3000, 2**70]),
	st.booleans(),
)
def test_select_instances(mode, case, method, objective, limit, check):
	d, h, instances = case
	candidates = (*instances, *_pure.find_instances(d, h, None)[:8])
	if count_distinct(candidates) > 8:
		limit = min(limit, 3000)
	for t in data_types(d):
		args = (d, h, candidates, mode, t, CodeConfig(), False, check)
		outcome = same_outcome("select_instances", *args, method, objective, limit)
		if outcome[0] == "ok":
			assert type(outcome[1].length) is int


@given(compression_cases())
def test_select_instances_by_theoretical_length(case):
	# Sets whose lengths tie can come out differently, so only lengths are compared.
	d, h, instances = case
	lengths = [
		backend.select_instances(
			*(d, h, tuple(instances), Mode.LOSSLESS, None, CodeConfig(), True, True),
			*(Method.EXACT, Objective.LENGTH, 10**6),
		).length
		for backend in (_pure, cpp)
	]
	assert type(lengths[1]) is float
	assert lengths[1] == pytest.approx(lengths[0], abs=1e-5)


def test_the_first_compressed_length_is_found_in_python():
	d = Graph(4, [UndirectedEdge({0, 1}), UndirectedEdge({2, 3})])
	h = Graph(2, [UndirectedEdge({0, 1})])
	args = (d, h, (Instance([0, 1], [0]),), "lossless", None, CodeConfig(), False, True)
	first = cpp.compressed_length(*args)
	assert "_core_graph" not in d.__dict__
	assert cpp.compressed_length(*args) == first
	assert "_core_graph" in d.__dict__


def test_graphs_with_a_cpp_copy_can_be_pickled_and_copied():
	g = Graph(3, [UndirectedEdge({0, 1})])
	cpp._graph(g)
	for other in (pickle.loads(pickle.dumps(g)), copy.copy(g), copy.deepcopy(g)):
		assert other == g
		assert "_core_graph" not in other.__dict__
		assert cpp.is_isomorphic(g, other)


@pytest.mark.skipif(os.name == "nt", reason="os.kill ends the process on Windows")
def test_ctrl_c_stops_the_finder():
	n = 60  # millions of paths: far more than a second of work
	d = Graph(n, [UndirectedEdge({u, v}) for u in range(n) for v in range(u)])
	h = Graph(6, [UndirectedEdge({x, x + 1}) for x in range(5)])
	cpp._graph(d)
	timer = threading.Timer(0.2, os.kill, (os.getpid(), signal.SIGINT))
	timer.start()
	with pytest.raises(KeyboardInterrupt):
		cpp.find_instances(d, h, 10**7)  # the limit is for when this test fails
	timer.join()
