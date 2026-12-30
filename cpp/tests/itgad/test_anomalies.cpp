// Tests for cpp/src/itgad/anomalies.cpp
#include <doctest/doctest.h>

#include <sstream>
#include <string>
#include <vector>

#include "compression_support.hpp"
#include "itgad/anomalies.hpp"
#include "itgad/change_code.hpp"
#include "itgad/errors.hpp"
#include "itgad/extra.hpp"
#include "itgad/extra_code.hpp"

using namespace itgad;
using itgm::Graph;
using itgm_test::json;

namespace {

std::string place(const Anomaly& a) {
	std::ostringstream out;
	const auto numbers = [&](const std::vector<int>& values) {
		for (std::size_t i = 0; i < values.size(); ++i) {
			out << (i ? " " : "") << (values[i] < 0 ? "-" : std::to_string(values[i]));
		}
	};
	numbers(a.vertices);
	out << " : ";
	numbers(a.edges);
	if (a.extra_edge) {
		out << " + " << *a.extra_edge;
	}
	return out.str();
}

std::string line(const Change& c) {
	std::string out =
	    std::string(change_kind_name(c.kind)) + " " + std::to_string(c.where);
	for (const auto& label : {c.label, c.found}) {
		out += label ? " " + std::to_string(*label) : "";
	}
	return out;
}

std::vector<Anomaly> all_of(const Findings& found) {
	std::vector<Anomaly> out = found.anomalies;
	out.insert(out.end(), found.extras.begin(), found.extras.end());
	return out;
}

void check_scores(const std::vector<Anomaly>& found, const json& expected) {
	REQUIRE(found.size() == expected.size());
	for (std::size_t i = 0; i < expected.size(); ++i) {
		CHECK(place(found[i]) == expected[i].at(0).get<std::string>());
		CHECK(found[i].score == doctest::Approx(expected[i].at(1).get<double>()));
	}
}

} // namespace

TEST_CASE("anomalies match the shared vectors") {
	const json file = itgm_test::load_vectors("itgad/anomalies.json");
	REQUIRE_FALSE(file.at("cases").empty());
	for (const json& c : file.at("cases")) {
		CAPTURE(c.at("data").get<std::string>());
		CAPTURE(c.at("norm").get<std::string>());
		const itgm::Dataset data = itgm_test::dataset_from(c.at("data"));
		const Graph norm = itgm_test::graph_from(c.at("norm"));
		Options options;
		options.max_changes = c.at("max_changes");
		options.overlap = c.at("overlap");
		const Findings found = find_anomalies(data, norm, options);
		CHECK(found.num_instances == c.at("num_instances").get<std::size_t>());
		CHECK(found.num_covered == c.at("num_covered").get<std::size_t>());
		CHECK(found.num_graphs == c.at("num_graphs").get<std::size_t>());
		const json& rows = c.at("anomalies");
		const std::vector<Anomaly> all = all_of(found);
		REQUIRE(all.size() == rows.size());
		REQUIRE(found.extras.size() == c.at("num_extras").get<std::size_t>());
		const ChangeCode code(norm, data.minimal_type(), data.alphabets());
		const ExtraCode extra_code(norm, data.minimal_type(), data.alphabets());
		for (std::size_t i = 0; i < rows.size(); ++i) {
			const Anomaly& a = all[i];
			CHECK(place(a) == rows[i].at("place").get<std::string>());
			CHECK(a.graph == rows[i].at("graph").get<std::size_t>());
			CHECK(a.kind() == rows[i].at("kind").get<std::string>());
			CHECK(a.frequency == rows[i].at("frequency").get<std::size_t>());
			CHECK(a.cost == static_cast<double>(a.changes.size()));
			std::vector<std::string> lines;
			for (const Change& change : a.changes) {
				lines.push_back(line(change));
			}
			CHECK(lines == rows[i].at("changes").get<std::vector<std::string>>());
			const auto frequency = static_cast<double>(a.frequency);
			itgm::codes::Bits word;
			if (a.extra_edge) {
				CHECK(a.share == frequency / static_cast<double>(found.extras.size()));
				CHECK(a.score == a.share);
				const Attachment how =
				    attachment_of(data[a.graph], a.vertices, *a.extra_edge);
				word = extra_code.encode(how);
				CHECK(extra_code.decode(word) == how);
			} else {
				CHECK(a.score == a.cost * frequency);
				word = code.encode(a.changes);
				CHECK(code.decode(word) == a.changes);
			}
			CHECK(word.str() == rows[i].at("code").get<std::string>());
			CHECK(a.bits == static_cast<double>(word.size()));
		}
		if (!c.at("limit_error").is_null()) {
			options.limit = 0;
			CHECK_THROWS_WITH_AS(find_anomalies(data, norm, options),
			                     c.at("limit_error").get<std::string>().c_str(),
			                     AnomalyError);
			options.limit = std::nullopt;
		}
		options.costs = {0.5, 2, 3, 1.25, 0.75, 4};
		check_scores(all_of(find_anomalies(data, norm, options)), c.at("weighed"));
		options.costs = {};
		options.score = Score::bits;
		options.theoretical = true;
		check_scores(find_anomalies(data, norm, options).by_bits(), c.at("by_bits"));
	}
}

TEST_CASE("a bad cost is an error") {
	const Graph g = itgm_test::undirected(2, {{0, 1}});
	Options options;
	options.costs.edge_label = 0;
	CHECK_THROWS_AS(find_anomalies(g, g, options), AnomalyError);
}

TEST_CASE("only the kinds asked for") {
	// A triangle, one with an open side, and an extra edge at the first.
	const Graph norm = itgm_test::undirected(3, {{0, 1}, {0, 2}, {1, 2}});
	const Graph data =
	    itgm_test::undirected(7, {{0, 1}, {0, 2}, {1, 2}, {3, 4}, {4, 5}, {2, 6}});
	Options options;
	Findings found = find_anomalies(data, norm, options);
	CHECK(found.anomalies.size() == 1);
	CHECK(found.extras.size() == 1);
	options.missing = false;
	found = find_anomalies(data, norm, options);
	CHECK(found.anomalies.empty());
	CHECK(found.extras.size() == 1);
	options.missing = true;
	options.extra = false;
	found = find_anomalies(data, norm, options);
	CHECK(found.anomalies.size() == 1);
	CHECK(found.extras.empty());
}
