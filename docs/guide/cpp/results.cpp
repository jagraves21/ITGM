// Saves a search in a results folder, goes on with it, and reads the folder.
#include <filesystem>
#include <iostream>

#include "itgm/io/native.hpp"
#include "itgm/mining/miner.hpp"
#include "itgm/mining/saved.hpp"

void print(const std::filesystem::path& folder) {
	itgm::mining::Run run(folder);
	std::cout << run.size() << " saved patterns\n";
	for (const itgm::mining::MinedPattern& p : run.top()) {
		std::cout << "pattern " << p.id << " saves " << p.bits_saved()
		          << " bits, extends " << run.parents(p.id).size()
		          << " patterns and has " << run.chosen(p.id).size()
		          << " chosen instances\n";
	}
}

int main() {
	using namespace itgm;
	using namespace itgm::mining;
	const Dataset data =
	    io::read_dataset("docs/examples/toy-labeled-graph/toy-labeled-graph.itgm",
		                 "docs/examples/toy-labeled-graph/toy-labeled-graph.labels");
	const auto folder = std::filesystem::temp_directory_path() / "itgm-example";
	std::filesystem::remove_all(folder);

	Settings settings;
	settings.top_k = 3;
	settings.extension_graph = true;
	{
		Miner miner(data, settings, {}, folder);
		miner.step(); // the single vertices
		miner.step(); // the single edges
	} // The program could end here.

	const MiningResult result = resume(folder, 3); // up to 3 edges
	std::cout << result.stopped << "\n";

	print(folder);
	std::filesystem::remove_all(folder);
}
