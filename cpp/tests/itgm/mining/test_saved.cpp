// Tests for cpp/src/itgm/mining/saved.cpp
#include "itgm/io/instances.hpp"
#include "itgm/io/native.hpp"
#include "itgm/mining/saved.hpp"

#include "folder_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm_test::check_same;
using itgm_test::contents;
using itgm_test::error_of;
using itgm_test::folder_collection;
using itgm_test::folder_data;
using itgm_test::has;
using itgm_test::swap_text;
using itgm_test::TempFolder;

namespace fs = std::filesystem;

namespace {

Dataset named_data() {
	LabelMaps maps;
	maps.set(Part::vertex, LabelMap({"red", "blue"}));
	return Dataset(folder_data(), maps);
}

Settings everything() {
	Settings s;
	s.max_size = 3;
	s.min_instances = 1;
	s.save_instances = SaveInstances::all;
	s.extension_graph = true;
	return s;
}

std::vector<std::string> names(const fs::path& folder) {
	std::vector<std::string> out;
	for (const auto& item : contents(folder)) {
		out.push_back(item.first);
	}
	return out;
}

} // namespace

TEST_CASE("the files of a run") {
	const TempFolder folder("files_of_a_run");
	Settings s;
	s.max_size = 3;
	s.save_instances = SaveInstances::none;
	mine(folder_data(), s, {}, folder / "none");
	CHECK(names(folder / "none") ==
	      std::vector<std::string>{"data.itgm", "patterns.bin", "patterns.itgm",
	                               "run.txt"});
	mine(named_data(), everything(), {}, folder / "all");
	CHECK(names(folder / "all") ==
	      std::vector<std::string>{
	          "children.bin", "chosen.instances.bin", "data.itgm", "data.labels",
	          "parents.bin", "patterns.bin", "patterns.itgm", "run.txt",
	          "size-0000.instances.bin", "size-0001.instances.bin",
	          "size-0002.instances.bin", "size-0003.instances.bin"});
}

TEST_CASE("reading a run") {
	const TempFolder folder("reading");
	const auto result = mine(named_data(), everything());
	const ExtensionGraph& graph = *result.extension_graph;
	mine(named_data(), everything(), {}, folder / "run");
	Run run(folder / "run");
	CHECK(*run.dataset() == named_data());
	CHECK(run.data() == folder_data());
	CHECK(run.complete());
	CHECK_FALSE(run.checkpoint());
	CHECK(run.stopped() == "it reached max_size 3");
	CHECK(run.uncompressed() == result.uncompressed);
	CHECK(run.sizes() == result.sizes);
	CHECK(run.size() == graph.patterns.size());
	check_same(run.result(), result);
	for (const MinedPattern& p : run.patterns()) {
		CHECK(p.instances.empty());
		check_same(run.with_instances(p), graph.patterns[std::size_t(p.id)]);
		CHECK(run.instances(p.id).size() == p.num_instances);
		CHECK(run.parents(p.id) == graph.parents(p.id));
		CHECK(run.children(p.id) == graph.children(p.id));
	}
	CHECK(run.patterns(2, 3)[1].id == 3);
	CHECK(has(error_of([&] { run.pattern(9999); }), "has no pattern 9999"));
	CHECK(has(error_of([&] { run.pattern(-1); }), "has no pattern -1"));
	CHECK(io::read_dataset((folder / "run/patterns.itgm").string()).size() ==
	      run.size());
}

TEST_CASE("what was not saved") {
	const TempFolder folder("not_saved");
	Settings s;
	s.max_size = 2;
	s.save_instances = SaveInstances::none;
	const auto result = mine(folder_data(), s, {}, folder / "a");
	const int best = result.patterns.at(0).id;
	Run a(folder / "a");
	CHECK(has(error_of([&] { a.chosen(best); }), "were not saved"));
	CHECK(has(error_of([&] { a.instances(best); }), "did not save the instances"));
	CHECK(has(error_of([&] { a.parents(best); }), "did not save the extension graph"));
	s.save_instances = SaveInstances::chosen;
	mine(folder_data(), s, {}, folder / "b");
	CHECK(has(error_of([&] { Run(folder / "b").instances(best); }),
	          "only the chosen ones"));
	CHECK(
	    has(error_of([&] { save_result(result, folder / "c"); }), "already saved in"));
	CHECK(has(error_of([&] { save_result(MiningResult(), folder / "c"); }),
	          "does not come from a search"));
	CHECK_FALSE(fs::exists(folder / "c"));
}

TEST_CASE("combining") {
	const TempFolder folder("combining");
	mine(named_data(), everything(), {}, folder / "run");
	const auto result = Run(folder / "run").result();
	const auto lists = [&] {
		std::vector<std::vector<int>> out;
		Run run(folder / "run");
		for (const MinedPattern& p : run.patterns()) {
			out.push_back(run.instances(p.id).numbers());
		}
		return out;
	};
	const auto before = lists();
	{
		const itgm_test::HookGuard guard;
		itgm::detail::file_hooks().free_space = [] { return std::uint64_t{10}; };
		const auto files = contents(folder / "run");
		CHECK(has(error_of([&] { combine_run(folder / "run"); }), "only 10 are free"));
		CHECK(contents(folder / "run") == files);
	}
	CHECK(combine_run(folder / "run"));
	CHECK(lists() == before);
	CHECK(contents(folder / "run").count("size-0001.instances.bin") == 0);
	CHECK(check_run(folder / "run").empty());
	CHECK_FALSE(combine_run(folder / "run"));
	Settings s = everything();
	s.combine = true;
	mine(named_data(), s, {}, folder / "b");
	CHECK(contents(folder / "b").at("all.instances.bin") ==
	      contents(folder / "run").at("all.instances.bin"));
	Miner(folder_data(), {}, {}, folder / "c").step();
	CHECK(has(error_of([&] { combine_run(folder / "c"); }), "has not finished"));
}

TEST_CASE("exporting") {
	const TempFolder folder("exporting");
	mine(named_data(), everything(), {}, folder / "run");
	Run run(folder / "run");
	const MinedPattern p = run.top().at(0);
	const auto files = run.export_pattern(p.id, folder / "best.one");
	REQUIRE(files.size() == 3);
	CHECK(files[0] == folder / "best.one.itgm");
	CHECK(files[1] == folder / "best.one.instances");
	CHECK(files[2] == folder / "best.one.labels");
	const Dataset exported = io::read_dataset(files[0].string(), files[2].string());
	CHECK(exported[0] == *p.graph);
	CHECK(exported.label_maps() == named_data().label_maps());
	const auto found = [&] {
		return io::read_instances(files[1].string(), run.data(), *p.graph);
	};
	CHECK(found() == run.instances(p.id).instances());
	run.export_pattern(p.id, folder / "best.one", false);
	CHECK(found() == run.chosen(p.id).instances());
}

TEST_CASE("checking finds damage") {
	const TempFolder folder("checking");
	mine(folder_data(), everything(), {}, folder / "run");
	CHECK(check_run(folder / "run").empty());
	const auto copy = [&](const std::string& name) {
		fs::copy(folder / "run", folder / name);
		return folder / name;
	};
	const auto other = copy("other");
	swap_text(other / "data.itgm", "u 6 7", "u 5 7");
	CHECK(has(check_run(other).at(0), "changed after the run"));

	const auto flipped = copy("flipped");
	const std::string bytes = contents(flipped).at("size-0002.instances.bin");
	swap_text(flipped / "size-0002.instances.bin", bytes.substr(0, 42),
	          bytes.substr(0, 41) + static_cast<char>(~bytes[41]));
	REQUIRE(check_run(flipped).size() == 1);
	CHECK(has(check_run(flipped)[0], "do not match their checksum"));

	const auto missing = copy("missing");
	fs::remove(missing / "size-0001.instances.bin");
	fs::remove(missing / "parents.bin");
	const auto problems = check_run(missing);
	REQUIRE(problems.size() == 2);
	CHECK(problems[0] ==
	      (missing / "parents.bin").string() + ": No such file or directory");

	const auto mixed = copy("mixed");
	Settings s = everything();
	s.top_k = 3;
	mine(folder_data(), s, {}, folder / "b");
	fs::copy_file(folder / "b" / "chosen.instances.bin", mixed / "chosen.instances.bin",
	              fs::copy_options::overwrite_existing);
	REQUIRE(check_run(mixed).size() == 1);
	CHECK(has(check_run(mixed)[0], "belongs to another run"));

	const auto broken = copy("broken");
	swap_text(broken / "patterns.itgm", "u 0 1", "u 0 9");
	CHECK(has(check_run(broken).at(0), "is damaged at pattern"));
}

TEST_CASE("damaged text files") {
	const TempFolder folder("text_files");
	mine(folder_data(), everything(), {}, folder / "run");
	const auto path = folder / "run" / "run.txt";
	const std::string text = contents(folder / "run").at("run.txt");
	const auto damaged = [&](const std::string& old, const std::string& now) {
		swap_text(path, old, now);
		const std::string error = error_of([&] { Run run(folder / "run"); });
		itgm_test::write_file(path, text);
		return error;
	};
	CHECK(has(damaged("itgm run 1", "itgm run 2"), "has format version 2"));
	CHECK(has(damaged("itgm run 1", "hello"), "is not an ITGM run file"));
	CHECK(has(damaged("number ", "numero "), "is damaged: it has no number"));
	CHECK(has(damaged("number ", "number x"), "is damaged"));
	CHECK(has(damaged("state finished", ""), "is damaged: it has no state"));
	CHECK(has(damaged("uncompressed ", "uncompressed x"), "is damaged"));
	CHECK(has(damaged("size 1 ", "size "), "is damaged: a size has no counts"));
	CHECK(has(damaged("top-k 10", "top-k ten"), "a setting is wrong"));
	CHECK(damaged("itgm run 1\n", "itgm run 1\r\n") == "no error");
	CHECK(has(error_of([&] { Run run(folder / "nothing"); }), "holds no saved run"));
}

TEST_CASE("a run without patterns") {
	const TempFolder folder("no_patterns");
	const auto result = mine(Graph(3), {}, {}, folder / "run");
	CHECK(result.patterns.empty());
	CHECK(check_run(folder / "run").empty());
	Run run(folder / "run");
	CHECK(run.size() == 0);
	CHECK(run.top().empty());
	check_same(run.result(), result);
}

TEST_CASE("a collection of graphs") {
	const TempFolder folder("collection");
	Settings s;
	s.min_instances = 1;
	s.max_size = 3;
	s.extension_graph = true;
	s.save_instances = SaveInstances::all;
	const auto result = mine(folder_collection(), s, {}, folder / "run");
	CHECK(check_run(folder / "run").empty());
	Run run(folder / "run");
	CHECK(run.collection());
	CHECK(run.dataset()->size() == 3);
	CHECK(run.data().num_vertices() == 10);
	check_same(run.result(), result);

	const auto& patterns = result.extension_graph->patterns;
	const auto found =
	    std::find_if(patterns.begin(), patterns.end(),
		             [](const MinedPattern& p) { return p.num_graphs == 2; });
	REQUIRE(found != patterns.end());
	const auto by_graph = run.joined()->split(run.instances(found->id).instances());
	CHECK_FALSE(by_graph[0].empty());
	CHECK_FALSE(by_graph[1].empty());
	CHECK(by_graph[2].empty());
	const auto files = run.export_pattern(found->id, folder / "pattern", true);
	CHECK(io::read_collection_instances(files[1].string(), *run.dataset(),
	                                    *found->graph) == by_graph);

	// Four of three graphs cannot have a pattern.
	const auto path = folder / "run" / "graphs.bin";
	const std::string bytes = contents(folder / "run").at("graphs.bin");
	const std::string last = bytes.substr(bytes.size() - 16);
	swap_text(path, last, last.substr(0, 8) + '\4' + last.substr(9));
	const auto problems = check_run(folder / "run");
	REQUIRE(problems.size() == 1);
	CHECK(has(problems[0], "says that 4 graphs have pattern"));
}

TEST_CASE("a dataset with one graph is that graph") {
	check_same(mine(Dataset(std::vector<Graph>{folder_data()})), mine(folder_data()));
	const TempFolder folder("one_graph");
	mine(folder_data(), {}, {}, folder / "run");
	CHECK_FALSE(fs::exists(folder / "run" / "graphs.bin"));
	CHECK_FALSE(Run(folder / "run").collection());
}
