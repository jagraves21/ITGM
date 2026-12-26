// Tests for cpp/src/itgm/mining/extend.cpp
#include <map>
#include <unordered_map>

#include "itgm/codes/canonical.hpp"
#include "itgm/compression/find.hpp"
#include "itgm/mining/extend.hpp"

#include "mining_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::shared;
using itgm_test::undirected;

namespace {

struct Grown {
	std::shared_ptr<const Graph> graph;
	InstanceListPtr instances;
	std::vector<Permutation> generators;
};

// Every pattern of size 0 to max_size, and its instance list.
std::vector<std::vector<Grown>> grow(const Extender& x, int max_size, bool lookup) {
	std::vector<std::vector<Grown>> levels(1);
	for (const Found& f : x.single_vertices()) {
		levels[0].push_back({f.graph, f.instances, edge_generators(*f.graph)});
	}
	for (int size = 1; size <= max_size; ++size) {
		std::vector<Grown> level;
		std::unordered_map<Graph, bool> known;
		std::uint64_t most = size == 1 ? x.count_edges() : 0;
		for (const Grown& p : levels.back()) {
			most += x.count(*p.graph, *p.instances);
			const Parent parent(x, p.graph, p.instances, p.generators);
			x.extensions(parent, [&](const Extension& e) {
				if (!known.emplace(codes::canonical_graph(*e.graph()), true).second) {
					return;
				}
				const auto found = e.collect();
				CHECK(e.num_found() >= 1);
				level.push_back({e.graph(), found,
				                 lookup ? e.lookup_generators(*found)
				                        : canonical_generators(*e.graph())});
			});
		}
		if (size == 1) {
			for (const Found& f : x.single_edges()) {
				level.push_back({f.graph, f.instances, edge_generators(*f.graph)});
			}
		}
		std::uint64_t total = 0;
		for (const Grown& p : level) {
			total += p.instances->size();
		}
		CHECK(total <= most);
		CHECK(most <= total * static_cast<std::uint64_t>(size + 1));
		levels.push_back(std::move(level));
	}
	return levels;
}

std::set<std::vector<int>> edge_sets(const std::vector<compression::Instance>& list) {
	std::set<std::vector<int>> out;
	for (const auto& x : list) {
		auto edges = x.edges;
		std::sort(edges.begin(), edges.end());
		out.insert(std::move(edges));
	}
	return out;
}

bool single_labeled(const Graph& g) {
	const GraphType t = g.minimal_type();
	return t.vertex_labeling != Labeling::multi &&
	       t.undirected_labeling != Labeling::multi &&
	       t.directed_labeling != Labeling::multi;
}

} // namespace

TEST_CASE("growing a pattern and searching for it give the same instances") {
	std::mt19937 rng(7);
	int tried = 0;
	while (tried < 60) {
		const Graph data = itgm_test::random_graph(rng, 7, 7);
		if (!single_labeled(data)) {
			continue;
		}
		++tried;
		CAPTURE(data.repr());
		const Extender x(shared(data));
		// Every connected set of edges, of any size, is an instance of one pattern.
		std::set<std::vector<int>> all;
		for (const auto& level : grow(x, 4, tried % 2 == 0)) {
			for (const Grown& p : level) {
				if (p.graph->edges().empty()) {
					continue;
				}
				const auto found = edge_sets(p.instances->instances());
				CHECK(found == edge_sets(compression::find_instances(data, *p.graph)));
				CHECK(found.size() == p.instances->size());
				for (const auto& edges : found) {
					CHECK(all.insert(edges).second);
				}
			}
		}
		for (std::size_t e = 0; e < data.num_edges(); ++e) {
			CHECK(all.count({static_cast<int>(e)}) == 1);
		}
	}
}

TEST_CASE("instance lists are complete, valid and sorted in multi-labeled data") {
	std::mt19937 rng(8);
	for (int tried = 0; tried < 80; ++tried) {
		const Graph data = itgm_test::random_graph(rng, 4, 4);
		CAPTURE(data.repr());
		const Extender x(shared(data));
		const auto levels = grow(x, 3, tried % 2 == 0);
		std::map<Key, std::pair<const Grown*, std::size_t>> where;
		for (const auto& level : levels) {
			for (const Grown& p : level) {
				Key last;
				for (std::size_t i = 0; i < p.instances->size(); ++i) {
					compression::check_instances(data, *p.graph, {(*p.instances)[i]},
					                             data.minimal_type());
					const Key key = x.key(*p.graph, p.instances->vertices(i),
					                      p.instances->edges(i));
					CHECK(last < key);
					last = key;
					CHECK(where.emplace(key, std::pair(&p, i)).second);
				}
			}
		}
		// Each step back leads to an instance, at the place that leads here.
		for (std::size_t size = 1; size < levels.size(); ++size) {
			for (const Grown& p : levels[size]) {
				std::size_t back = 0;
				for (const auto& [rest, step] : x.undo(
				         *p.graph, p.instances->vertices(0), p.instances->edges(0))) {
					const auto it = where.find(rest);
					if (it == where.end()) {
						continue;
					}
					++back;
					const auto& [q, i] = it->second;
					const Parent parent(x, q->graph, q->instances, q->generators);
					CHECK(parent.lookup(rest) == i);
					const Place place = parent.place_of(step, i);
					int hits = 0;
					x.extensions(parent, [&](const Extension& e) {
						if (e.reached().contains(place)) {
							++hits;
							CHECK(codes::is_isomorphic(*e.graph(), *p.graph));
						}
					});
					CHECK(hits == 1);
				}
				CHECK((back > 0 || size == 1));
			}
		}
	}
}

TEST_CASE("symmetric data") {
	const auto counts = [](Graph data, int size) {
		std::vector<std::pair<int, std::size_t>> out;
		const Extender x(shared(std::move(data)));
		const auto levels = grow(x, size, size % 2 == 0);
		for (const Grown& p : levels.back()) {
			out.emplace_back(p.graph->num_vertices(), p.instances->size());
		}
		std::sort(out.begin(), out.end());
		return out;
	};
	using List = std::vector<std::pair<int, std::size_t>>;
	CHECK(counts(itgm_test::star(10), 5) == List{{6, 252}});
	CHECK(counts(itgm_test::star(12), 12) == List{{13, 1}});
	CHECK(counts(itgm_test::cycle(9), 6) == List{{7, 9}});
	CHECK(counts(itgm_test::cycle(6), 6) == List{{6, 1}});
	CHECK(counts(itgm_test::complete(6), 3) == List{{3, 20}, {4, 60}, {4, 180}});
}

TEST_CASE("labels are added one at a time") {
	const Graph data(2, {Edge::undirected({0, 1}, {0, 1})},
	                 std::vector<IntSet>{{0, 1}, {0}}, Alphabets(2, 2, 0));
	const Extender x(shared(data));
	const auto levels = grow(x, 3, true);
	REQUIRE(levels[3].size() == 1);
	CHECK(codes::is_isomorphic(*levels[3][0].graph, data));
}

TEST_CASE("an extension") {
	const itgm_test::SingleEdge edge(itgm_test::cycle(5));
	int extensions = 0;
	edge.x.extensions(edge.parent, [&](const Extension& path) {
		++extensions;
		CHECK(path.graph()->num_vertices() == 3);
		CHECK(path.num_found() == 10); // each path is found from both of its edges
		CHECK(path.reached().size() == 2);
		const auto found = path.collect();
		CHECK(found->size() == 5);
		std::set<Key> keys;
		for (std::size_t i = 0; i < found->size(); ++i) {
			keys.insert(edge.x.key(*path.graph(), found->vertices(i), found->edges(i)));
		}
		CHECK(keys.count(path.one_key()) == 1);
	});
	CHECK(extensions == 1);
	CHECK_FALSE(edge.parent.lookup({0, 1}));
}

TEST_CASE("single vertices") {
	const Extender x(
	    shared(Graph(4, {Edge::undirected({0, 1})},
		             std::vector<IntSet>{{1}, {0}, {1}, {1}}, Alphabets(2, 0, 0))));
	const auto found = x.single_vertices();
	REQUIRE(found.size() == 2);
	CHECK(found[0].instances->numbers() == std::vector<int>{1});
	CHECK(found[1].instances->numbers() == std::vector<int>{0, 2, 3});
	CHECK(x.count_vertices() == 4);
	CHECK(x.count_edges() == 1);
}
