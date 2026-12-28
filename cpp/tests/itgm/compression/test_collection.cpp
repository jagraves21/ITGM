// Tests for cpp/src/itgm/compression/collection.cpp
#include <doctest/doctest.h>

#include <cmath>

#include "itgm/compression/collection.hpp"

#include "compression_support.hpp"

using namespace itgm;
using namespace itgm::compression;
using itgm_test::compression_error;
using itgm_test::undirected;

namespace {

const Graph triangle = undirected(3, {{0, 1}, {1, 2}, {0, 2}});
const Graph path = undirected(4, {{0, 1}, {1, 2}, {2, 3}});

Dataset collection_from(const std::string& text) {
	std::istringstream in(text);
	return Dataset(io::read_dataset(in).graphs());
}

InstanceLists lists_from(const itgm_test::json& lists) {
	InstanceLists out;
	for (const auto& x : lists) {
		out.push_back(itgm_test::instances_from(x));
	}
	return out;
}

} // namespace

TEST_CASE("collections match the shared vectors") {
	const auto file = itgm_test::load_vectors("compression/collections.json");
	REQUIRE_FALSE(file.at("cases").empty());
	for (const auto& c : file.at("cases")) {
		const Dataset data = collection_from(c.at("data"));
		const Graph pattern = itgm_test::graph_from(c.at("pattern"));
		CAPTURE(c.at("data").get<std::string>());
		CAPTURE(c.at("pattern").get<std::string>());
		const InstanceLists found = find_in_collection(data, pattern);
		CHECK(found == lists_from(c.at("found")));
		SelectOptions options;
		options.graph_type = itgm_test::type_of(c.at("graph_type"));
		options.config = itgm_test::config_of(c.at("config"));
		for (const auto& run : c.at("runs")) {
			options.mode = mode_from_name(run.at("mode"));
			options.objective = objective_from_name(run.at("objective"));
			options.theoretical = run.at("theoretical");
			CAPTURE(run.dump());
			const CollectionSelection s =
			    select_in_collection(data, pattern, found, options);
			CHECK(s.instances == lists_from(run.at("instances")));
			CHECK(s.compressed == run.at("compressed").get<std::vector<int>>());
			CHECK(itgm_test::close(s.length, run.at("length")));
			CHECK(s.optimal == run.at("optimal").get<bool>());
			const auto measure =
			    options.theoretical ? theoretical_collection_score : collection_score;
			const Score score =
			    measure(data, pattern, s.instances, s.compressed, options);
			CHECK(itgm_test::close(score.pattern, run.at("score").at(0)));
			CHECK(itgm_test::close(score.data, run.at("score").at(1)));
			CHECK(itgm_test::close(score.uncompressed, run.at("score").at(2)));
			if (options.theoretical) {
				CHECK(theoretical_collection_length(data, pattern, s.instances,
				                                    s.compressed, options) ==
				      doctest::Approx(s.length));
				continue;
			}
			CHECK(collection_length(data, pattern, s.instances, s.compressed,
			                        options) == static_cast<std::uint64_t>(s.length));
			const codes::Bits bits =
			    encode_collection(data, pattern, s.instances, s.compressed, options);
			CHECK(bits.str() == run.at("bits").get<std::string>());
			if (!is_lossless(options.mode)) {
				continue;
			}
			const auto back =
			    decode_collection(bits, data.size(), pattern, *options.graph_type,
				                  data.alphabets(), options.config, options.mode);
			REQUIRE(back.size() == data.size());
			for (std::size_t i = 0; i < back.size(); ++i) {
				CHECK(codes::is_isomorphic(back[i], data[i]));
			}
		}
	}
}

TEST_CASE("one graph is compressed as if it were alone") {
	std::mt19937 rng(3);
	for (int k = 0; k < 50; ++k) {
		const auto [d, h, chosen] = itgm_test::random_compression_case(rng, 8, 8);
		const Dataset data(std::vector<Graph>{d});
		LengthOptions options;
		for (Mode mode : modes) {
			options.mode = mode;
			CHECK(collection_length(data, h, {chosen}, std::nullopt, options) ==
			      compressed_length(d, h, chosen, options));
			CHECK(collection_score(data, h, {chosen}, std::nullopt, options).total() ==
			      mdl_score(d, h, chosen, options).total());
		}
	}
	CHECK(list_length(1, 0) == 0);
	CHECK(theoretical_list_length(1, 1) == 0);
}

TEST_CASE("the list of compressed graphs") {
	CHECK(list_length(4, 0) == 3);
	CHECK(list_length(4, 2) == 6);
	CHECK(list_length(4, 4) == 3);
	CHECK(theoretical_list_length(3, 1) == doctest::Approx(2 + std::log2(3)));
	CHECK(compression_error([] { list_length(2, 3); }) ==
	      "cannot compress 3 of 2 graphs");
}

TEST_CASE("the used type of a collection") {
	const Dataset data(std::vector<Graph>{triangle, path});
	CHECK(used_type(data, GraphType::simple()) == GraphType::simple());
	GraphType expected;
	expected.vertex_labeling = Labeling::single;
	expected.undirected_labeling = Labeling::single;
	CHECK(used_type(data, GraphType::general()) == expected);
}

TEST_CASE("bad collections are refused") {
	const Dataset data(std::vector<Graph>{triangle, path});
	const Instance whole({0, 1, 2}, {0, 1, 2});
	const auto error = [&](const InstanceLists& instances,
	                       const std::optional<std::vector<int>>& compressed) {
		return compression_error(
		    [&] { collection_length(data, triangle, instances, compressed); });
	};
	CHECK(error({{whole}}, std::nullopt) == "1 lists of instances for 2 graphs");
	CHECK(error({{whole}, {}}, std::vector<int>{0, 2}) ==
	      "there is no graph 2; the collection has 2");
	CHECK(error({{whole}, {}}, std::vector<int>{-1, 0}) ==
	      "there is no graph -1; the collection has 2");
	CHECK(error({{whole}, {}}, std::vector<int>{1}) ==
	      "graph 0 has instances, but is not to be compressed");
	CHECK(
	    itgm_test::contains_text(error({{whole}, {whole}}, std::nullopt), "graph 1: "));
	CHECK(compression_error([&] {
		      find_in_collection(Dataset(std::vector<Graph>{triangle, triangle}),
			                     undirected(2, {{0, 1}}), 5);
	      }) == "the pattern has more than 5 instances");
	CHECK(compression_error([&] {
		      decode_collection(codes::Bits("0"), 0, triangle, {}, Alphabets());
	      }) == "count must be an int >= 1, got 0");
	CHECK(compression_error([&] {
		      decode_collection(codes::Bits("0"), 2, triangle, {}, Alphabets(), {},
			                    Mode::collapsing);
	      }) == "collapsing compression is lossy");

	const Alphabets one{0, 1, 0};
	const Dataset mixed(
	    std::vector<Graph>{Graph(2, {Edge::undirected({0, 1}, {0})}, {}, one),
		                   Graph(2, {Edge::undirected({0, 1})}, {}, one)});
	CHECK_THROWS_WITH_AS(
	    check_labels(mixed),
	    "the undirected edges of graph 0 are labeled, but those of graph "
	    "1 are not, so no graph type fits both",
	    GraphError);
}
