// Tests for cpp/src/itgm/mining/joined.cpp
#include "itgm/compression/collection.hpp"
#include "itgm/mining/joined.hpp"

#include "mining_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::cycle;

namespace {

Joined joined(std::vector<Graph> graphs) {
	return Joined(std::make_shared<const Dataset>(std::move(graphs)));
}

} // namespace

TEST_CASE("one graph stays as it is") {
	const Joined one = joined({cycle(4)});
	CHECK(one.size() == 1);
	CHECK(*one.graph() == cycle(4));
	CHECK(one.graph().get() == &(*one.dataset())[0]);
	CHECK(one.num_graphs(InstanceList(1, 0, {2})) == 1);
	CHECK(one.num_graphs(InstanceList(1, 0, {})) == 0);
}

TEST_CASE("the graphs of a collection are side by side") {
	const Graph arc(2, {Edge::directed({1}, {0}, {0})});
	const Graph plain(3, {Edge::directed({0}, {2}, {0})});
	const Joined all = joined({arc, Graph(1, {}, {}, arc.alphabets()), plain});
	CHECK(all.size() == 3);
	CHECK(all.vertex_starts() == std::vector<int>{0, 2, 3, 6});
	CHECK(all.edge_starts() == std::vector<int>{0, 1, 1, 2});
	CHECK(*all.graph() ==
	      Graph(6, {Edge::directed({1}, {0}, {0}), Edge::directed({3}, {5}, {0})}));
}

TEST_CASE("instances by graph") {
	const std::vector<Graph> graphs = {cycle(3), Graph(1), cycle(4), cycle(3)};
	const Joined all = joined(graphs);
	const Dataset data(graphs);
	const auto found = compression::find_in_collection(data, cycle(3));
	std::vector<int> numbers;
	std::vector<compression::Instance> flat;
	for (std::size_t i = 0; i < found.size(); ++i) {
		for (const auto& x : found[i]) {
			flat.push_back(all.join(i, x));
			const auto& y = flat.back();
			numbers.insert(numbers.end(), y.vertices.begin(), y.vertices.end());
			numbers.insert(numbers.end(), y.edges.begin(), y.edges.end());
		}
	}
	REQUIRE(flat.size() == 2);
	CHECK(*std::min_element(flat[1].vertices.begin(), flat[1].vertices.end()) == 8);
	CHECK(all.split(flat) == found);
	const InstanceList list(3, 3, numbers);
	CHECK(all.num_graphs(list) == 2);
	const auto lists = all.lists(list);
	REQUIRE(lists.size() == 2);
	CHECK(lists[0].first == 0);
	CHECK(lists[1].first == 3);
	CHECK(lists[1].second == found[3]);
}
