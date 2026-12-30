// Finds the best pattern of a graph, then the places that almost follow it.
#include "itgad/anomalies.hpp"

#include <iostream>

#include "itgm/io/native.hpp"
#include "itgm/mining/miner.hpp"

namespace {

void print(const itgad::Anomaly& a) {
	std::cout << a.kind() << ", score " << a.score << ":";
	for (const itgad::Change& c : a.changes) {
		std::cout << " " << itgad::change_kind_name(c.kind) << " " << c.where;
	}
	std::cout << "\n";
}

} // namespace

int main() {
	const itgm::Graph data = itgm::io::read_graph("docs/examples/orders/orders.itgm");
	const itgm::mining::MinedPattern best = itgm::mining::mine(data).patterns.at(0);

	itgad::Options options;
	options.costs.missing_vertex = 0.25;
	options.costs.missing_edge = 0.25;
	const itgad::Findings found = itgad::find_anomalies(data, *best.graph, options);
	std::cout << found.num_instances << " places have the norm\n";
	for (const itgad::Anomaly& a : found.anomalies) {
		print(a);
	}
	for (const itgad::Anomaly& a : found.extras) {
		print(a);
	}
}
