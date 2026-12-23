// Tests for cpp/src/itgm/compression/scheme.cpp
#include <doctest/doctest.h>

#include "itgm/compression/scheme.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;

TEST_CASE("mode names") {
	for (Mode mode : modes) {
		CHECK(mode_from_name(mode_name(mode)) == mode);
	}
	CHECK(mode_from_name("lossless-ports") == Mode::lossless_ports);
	CHECK(is_lossless(Mode::lossless_ports));
	CHECK_FALSE(is_lossless(Mode::collapsing));
	CHECK(itgm_test::contains_text(
	    itgm_test::compression_error([] { mode_from_name("strong"); }),
	    "unknown compression mode 'strong'"));
}

TEST_CASE("the thesis's scheme") {
	const auto [d, h, instances] = itgm_test::thesis_case();
	for (Mode mode : {Mode::collapsing, Mode::non_collapsing, Mode::lossless}) {
		const Scheme s(h, d.minimal_type(), d.alphabets(), mode);
		CHECK(s.lam == 3);
		CHECK(s.compressed_alphabets == Alphabets(4, 1, 3));
		CHECK(s.compressed_type.directedness == Directedness::mixed);
		CHECK(s.compressed_type.multi == (mode != Mode::collapsing));
		CHECK(s.compressed_type.loops == (mode != Mode::collapsing));
	}
}

TEST_CASE("unlabeled vertices are viewed with label 0") {
	const Scheme s(Graph(2), GraphType(), Alphabets());
	CHECK(s.lam == 1);
	CHECK(s.compressed_alphabets == Alphabets(2, 0, 0));
	CHECK(s.view_vertex_labels({}) == IntSet{0});
	CHECK(s.unview_vertex_labels({0}).empty());
}
