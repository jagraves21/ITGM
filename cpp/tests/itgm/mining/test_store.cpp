// Tests for cpp/src/itgm/mining/store.cpp
#include "itgm/mining/store.hpp"

#include "mining_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::mining_error;

namespace {

InstanceListPtr one_vertex(int v) {
	return std::make_shared<const InstanceList>(1, 0, std::vector<int>{v});
}

} // namespace

TEST_CASE("an instance list") {
	const InstanceList x(3, 2, {4, 5, 6, 9, 1, 7, 5, 6, 3, 2});
	CHECK(x.size() == 2);
	CHECK(x.num_vertices() == 3);
	CHECK(x.num_edges() == 2);
	CHECK(x[0] == compression::Instance({4, 5, 6}, {9, 1}));
	CHECK(x.instances() == std::vector{x[0], x[1]});
	CHECK(x.edges(1)[1] == 2);
	CHECK(InstanceList(2, 1).size() == 0);
	CHECK(mining_error([] { InstanceList(2, 1, {1, 2}); }) != "no error");
}

TEST_CASE("the memory store keeps what it is asked to") {
	const auto graph = itgm_test::shared(Graph(1));
	MinedPattern second;
	second.id = 2;
	const std::vector<MinedPattern> patterns{second};
	const std::vector<Link> links;
	const std::vector<SizeCount> sizes;
	const std::vector<int> smallest{0};
	const Level level{0, patterns, links, {}, 3, 0, sizes, {{0, &smallest}}};
	using Keep = MemoryStore::Keep;
	for (Keep keep : {Keep::none, Keep::best, Keep::all}) {
		MemoryStore store(keep);
		const auto first = one_vertex(5);
		store.save(0, graph, first);
		store.save(1, graph, one_vertex(6));
		store.save(2, graph, one_vertex(7));
		CHECK(store.load(0, graph) == first);
		store.drop(1);
		CHECK(store.size() == (keep == Keep::none ? 2 : 3));
		store.commit(level);
		CHECK(store.size() == (keep == Keep::all ? 3 : 2));
		CHECK(store.get(2)->numbers() == std::vector<int>{7});
	}
	CHECK(mining_error([] { MemoryStore().get(3); }) ==
	      "the instances of pattern 3 are not in memory");
}
