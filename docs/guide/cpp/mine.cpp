// Finds the patterns that compress a graph best, then those that a function likes best.
#include <iostream>

#include "itgm/io/native.hpp"
#include "itgm/mining/miner.hpp"

int main() {
	using namespace itgm;
	using namespace itgm::mining;
	const Graph data =
	    io::read_graph("docs/examples/toy-labeled-graph/toy-labeled-graph.itgm");

	Settings settings;
	settings.top_k = 3;
	settings.max_size = 3;
	const MiningResult result = mine(data, settings);
	for (const MinedPattern& p : result.patterns) {
		std::cout << "pattern " << p.id << ": " << p.graph->num_edges() << " edges, "
		          << p.num_instances << " instances, " << p.instances.size()
		          << " chosen, saves " << p.bits_saved() << " bits\n";
	}
	std::cout << result.stopped << "\n";

	Hooks hooks;
	hooks.importance = [](const Candidate& c) {
		return c.size() * static_cast<double>(c.instances().size());
	};
	hooks.filter = [](const Candidate& c) {
		return c.graph()->num_vertices() <= 3 ? Verdict::keep : Verdict::prune;
	};
	hooks.watch = [](const Status& s) {
		if (s.event == Event::size) {
			std::cout << "size " << s.size << ": " << s.found << " patterns\n";
		}
	};
	const MinedPattern best = mine(data, settings, hooks).patterns.at(0);
	std::cout << "pattern " << best.id << ": importance " << *best.importance << "\n";
}
