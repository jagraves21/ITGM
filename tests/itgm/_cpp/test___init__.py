"""Tests for src/itgm/_cpp/__init__.py: the C++ backend against the pure one.

Every function of the backend API must give the same results, and raise the same
errors with the same messages, in both backends. The tests are skipped when the
C++ extension was not built, unless ITGM_REQUIRE_CPP=1.
"""

import os
import random

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm import GraphType, _backend, _pure
from itgm.codes.bits import BitReader
from itgm.codes.canonical import CANONICAL_FORMS, relabel
from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode
from itgm.codes.integers import INTEGER_CODES
from itgm.codes.matrix import COUNT_CODES
from itgm.errors import DecodeError
from tests.strategies import graphs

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
	from itgm import Graph, UndirectedEdge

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
	from itgm import Graph, UndirectedEdge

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
	from itgm import Graph, UndirectedEdge

	g = Graph(3, [UndirectedEdge({0, 1})])
	code = GraphCode(g.minimal_type(), g.alphabets)
	first = cpp.code_length(code, g, False)
	assert "_core_graph" not in g.__dict__
	assert cpp.code_length(code, g, False) == first
	assert "_core_graph" in g.__dict__
