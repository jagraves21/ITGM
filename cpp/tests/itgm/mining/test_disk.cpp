// Tests for cpp/src/itgm/mining/disk.cpp
#include "itgm/mining/disk.hpp"

#include "folder_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm::detail::file_hooks;
using itgm_test::check_same;
using itgm_test::complete;
using itgm_test::Contents;
using itgm_test::contents;
using itgm_test::error_of;
using itgm_test::folder_collection;
using itgm_test::folder_data;
using itgm_test::has;
using itgm_test::HookGuard;
using itgm_test::TempFolder;

namespace fs = std::filesystem;

namespace {

constexpr std::uint64_t gb = 1'000'000'000;

// What to save, in every combination that uses other files.
std::vector<Settings> ways_to_save() {
	std::vector<Settings> out(5);
	out[0].save_instances = SaveInstances::none;
	out[1].extension_graph = true;
	for (std::size_t i : {2U, 3U, 4U}) {
		out[i].save_instances = SaveInstances::all;
	}
	out[3].combine = out[3].extension_graph = out[4].extension_graph = true;
	return out;
}

// The computer loses power.
struct Crash {};

// Counts the changes to the disk, and fails at change number last and every later one.
struct Power {
	int count = 0;

	explicit Power(int last = -1) {
		file_hooks().before_change = [this, last](const fs::path&) {
			if (last >= 0 && count >= last) {
				throw Crash{};
			}
			++count;
		};
	}
	~Power() {
		file_hooks() = {};
	}
};

template <typename Call>
bool crashes(Call call) {
	try {
		call();
	} catch (const Crash&) {
		return true;
	}
	return false;
}

bool any_name(const Contents& files, const std::string& part) {
	for (const auto& item : files) {
		if (has(item.first, part)) {
			return true;
		}
	}
	return false;
}

} // namespace

TEST_CASE("a search on the disk gives the same result as one in memory") {
	const TempFolder folder("agree");
	const auto file = itgm_test::load_vectors("mining/searches.json");
	int i = 0;
	for (const auto& c : file.at("cases")) {
		const Graph data = itgm_test::graph_from(c.at("data"));
		for (Settings s : ways_to_save()) {
			++i;
			CAPTURE(i);
			s.max_size = 3;
			s.automorphisms =
			    i % 2 == 0 ? Automorphisms::canonical : Automorphisms::lookup;
			s.duplicates = duplicate_checks[i % 6];
			const auto name = std::to_string(i);
			const auto memory = mine(data, s);
			const auto disk = mine(data, s, {}, folder / ("disk" + name));
			check_same(memory, disk);
			save_result(memory, folder / ("memory" + name));
			CHECK(contents(folder / ("memory" + name)) ==
			      contents(folder / ("disk" + name)));
			CHECK(check_run(folder / ("disk" + name)).empty());
			Run run(folder / ("disk" + name));
			if (s.save_instances != SaveInstances::none) {
				check_same(run.result(), memory);
			}
			for (const auto& [id, list] : memory.instances) {
				CHECK(run.instances(id).numbers() == list->numbers());
			}
		}
	}
}

TEST_CASE("theoretical lengths are saved to the last digit") {
	const TempFolder folder("theoretical");
	Settings s;
	s.theoretical = s.extension_graph = true;
	s.max_size = 3;
	const auto result = mine(folder_data(), s, {}, folder / "whole");
	check_same(Run(folder / "whole").result(), result);
	Miner miner(folder_data(), s, {}, folder / "part");
	miner.step();
	miner.step();
	miner.finish(false, "enough");
	check_same(resume(folder / "part"), result);
	CHECK(contents(folder / "part") == contents(folder / "whole"));
}

TEST_CASE("a run stopped at any moment can be resumed") {
	const TempFolder folder("crash");
	int way = 0;
	auto ways = ways_to_save();
	ways.push_back(ways[4]);
	for (const char* rest : {"graph 3\nv 0 0\nv 1 1\nv 2 0\nu 0 1\nu 1 2\n",
	                         "alphabets 2 0 0\ngraph 1\nv 0 1\n"}) {
		ways.back().initial_patterns.push_back(
		    itgm_test::graph_from(std::string("itgm graph 1\n") + rest));
	}
	ways.push_back(ways[1]); // the last searches a collection
	for (std::size_t w = 0; w < ways.size(); ++w) {
		Settings s = ways[w];
		const Dataset data =
		    w + 1 < ways.size() ? Dataset(folder_data()) : folder_collection();
		CAPTURE(way);
		s.max_size = 3;
		s.min_instances = 1;
		s.automorphisms =
		    way++ % 2 == 0 ? Automorphisms::canonical : Automorphisms::lookup;
		const auto at = folder / std::to_string(way);
		fs::create_directories(at);
		int changes = 0;
		std::optional<MiningResult> result;
		{
			const Power power;
			result = mine(data, s, {}, at / "whole");
			changes = power.count;
		}
		const Contents expected = contents(at / "whole");
		int resumed = 0;
		for (int last = 0; last < changes; ++last) {
			CAPTURE(last);
			const fs::path path = at / std::to_string(last);
			{
				const Power power(last);
				REQUIRE(crashes([&] { mine(data, s, {}, path); }));
			}
			if (!fs::exists(path / "checkpoint.txt")) {
				// It had only just started, or removed the checkpoint as its last act.
				if (last > changes / 2) {
					CHECK(contents(path) == expected);
				}
				continue;
			}
			const std::string problem = error_of([&] {
				Run run(path);
				CHECK_FALSE(run.complete());
				run.patterns();
				CHECK(check_run(path).empty());
			});
			CHECK((problem == "no error" || has(problem, "resume it to finish")));
			const MiningResult again = resume(path);
			if (s.save_instances != SaveInstances::none) {
				check_same(again, *result);
			}
			CHECK(contents(path) == expected);
			++resumed;
		}
		CHECK(resumed > changes * 0.8);
	}
}

TEST_CASE("resuming can itself be stopped") {
	const TempFolder folder("crash_again");
	Settings s;
	s.max_size = 3;
	s.min_instances = 1;
	s.save_instances = SaveInstances::all;
	const auto result = mine(folder_data(), s, {}, folder / "whole");
	{
		const Power power(45);
		REQUIRE(crashes([&] { mine(folder_data(), s, {}, folder / "run"); }));
	}
	int tries = 0;
	std::optional<MiningResult> again;
	while (!again) {
		const Power power(10 * ++tries);
		crashes([&] { again = resume(folder / "run"); });
	}
	CHECK(tries > 1);
	check_same(*again, result);
	CHECK(contents(folder / "run") == contents(folder / "whole"));
}

TEST_CASE("stepping by hand") {
	const TempFolder folder("steps");
	Settings s;
	s.min_instances = 1;
	s.extension_graph = true;
	Miner miner(folder_data(), s, {}, folder / "run");
	for (int size = 0; size < 3; ++size) {
		CHECK(miner.next_fits());
		miner.step();
		Run run(folder / "run");
		CHECK(run.state() == "running");
		CHECK(run.checkpoint()->size() == size);
		CHECK(run.size() == miner.checkpoint().patterns.size());
		check_same(run.result().patterns, miner.result().patterns);
		for (const MinedPattern& p : run.patterns()) {
			if (p.size == size) {
				CHECK(run.instances(p.id).size() == p.num_instances);
			}
		}
	}
	CHECK_FALSE(miner.finish().complete);
	CHECK(resume(folder / "run", 3).largest_size == 3);
}

TEST_CASE("larger limits continue a run") {
	const TempFolder folder("limits");
	Settings s;
	s.selection = SelectBy::greedy;
	s.save_instances = SaveInstances::all;
	s.max_disk = 6000;
	const auto part = mine(complete(7), s, {}, folder / "run");
	CHECK_FALSE(part.complete);
	CHECK(has(part.stopped, "max_disk"));
	std::size_t bytes = 0;
	for (const auto& item : contents(folder / "run")) {
		bytes += item.second.size();
	}
	CHECK(bytes <= 6000);
	CHECK(Run(folder / "run").state() == "stopped");
	CHECK(Run(folder / "run").stopped() == part.stopped);
	const auto whole = resume(folder / "run", 4, 1'000'000);
	CHECK(whole.complete);
	s.max_disk.reset();
	s.max_size = 4;
	check_same(whole, mine(complete(7), s));
	CHECK(has(error_of([&] { resume(folder / "run"); }), "is finished"));
}

TEST_CASE("a given size that does not fit is an error") {
	const TempFolder folder("too_large");
	Settings s;
	s.max_size = 4;
	s.min_instances = 1;
	s.max_disk = 3000;
	CHECK_THROWS_AS(mine(complete(7), s, {}, folder / "run"), DiskError);
	CHECK_FALSE(any_name(contents(folder / "run"), ".part"));
	CHECK(check_run(folder / "run").empty());
	const Run run(folder / "run");
	CHECK(has(run.stopped(), "reached its disk limit of 3,000 bytes while searching"));
	const int done = run.checkpoint()->size();
	CHECK(done > 0);
	CHECK(has(error_of([&] { resume(folder / "run", done - 1); }),
	          "already searched size " + std::to_string(done)));
	CHECK(resume(folder / "run", std::nullopt, 1'000'000).complete);
}

TEST_CASE("no room for the results") {
	const TempFolder folder("no_room");
	Settings s;
	s.max_size = 2;
	s.max_disk = 2600;
	CHECK(has(error_of([&] { mine(folder_data(), s, {}, folder / "run"); }),
	          "while writing the results; the run can be resumed"));
	CHECK_FALSE(any_name(contents(folder / "run"), ".final"));
	CHECK(check_run(folder / "run").empty());
	s.max_disk.reset();
	check_same(resume(folder / "run", std::nullopt, 1'000'000), mine(folder_data(), s));
}

TEST_CASE("a failed write is like a full disk") {
	const TempFolder folder("failed_write");
	{
		const HookGuard guard;
		file_hooks().before_change = [](const fs::path& path) {
			if (has(path.filename().string(), "size-0002")) {
				throw FileError(path.string(), "No space left on device");
			}
		};
		const auto result = mine(folder_data(), {}, {}, folder / "run");
		CHECK_FALSE(result.complete);
		CHECK(result.stopped == "writing the results failed: No space left on device "
		                        "while searching size 2");
		CHECK(result.largest_size == 1);
	}
	check_same(resume(folder / "run"), mine(folder_data()));
}

TEST_CASE("combining that does not fit keeps the files") {
	const TempFolder folder("not_combined");
	Settings s;
	s.max_size = 3;
	s.save_instances = SaveInstances::all;
	s.combine = true;
	for (bool graph : {false, true}) {
		s.extension_graph = graph;
		const auto path = folder / (graph ? "graph" : "best");
		MiningResult result;
		{
			const HookGuard guard;
			// The file is created, and then a write to it fails.
			int seen = 0;
			file_hooks().before_change = [&seen](const fs::path& at) {
				if (has(at.filename().string(), "all.instances") && ++seen == 2) {
					throw DiskError("the disk is full");
				}
			};
			result = mine(folder_data(), s, {}, path);
		}
		CHECK(result.warnings ==
		      std::vector<std::string>{
		          "the instance files were not combined: the disk is full"});
		CHECK(any_name(contents(path), "size-0002.instances.bin"));
		CHECK_FALSE(any_name(contents(path), "all.instances"));
		CHECK(check_run(path).empty());
	}
}

TEST_CASE("a smaller file that does not fit is not left behind") {
	const TempFolder folder("not_smaller");
	Settings s;
	s.min_instances = 1;
	s.save_instances = SaveInstances::all;
	int writes = 0;
	// The first write that fails is in opening the file, the last one in closing it.
	for (bool failed = true; failed; ++writes) {
		CAPTURE(writes);
		const auto path = folder / std::to_string(writes);
		const HookGuard guard;
		int seen = 0;
		failed = false;
		file_hooks().before_change = [&](const fs::path& at) {
			const bool copy = has(at.filename().string(), ".instances.bin.part") &&
			                  fs::exists(fs::path(at).replace_extension());
			if (copy && ++seen == writes + 1) {
				failed = true;
				throw DiskError("the disk is full");
			}
		};
		Miner miner(folder_data(), s, {}, path);
		for (int i = 0; i < 3; ++i) {
			miner.step();
		}
		miner.finish();
		CHECK_FALSE(any_name(contents(path), ".part"));
	}
	CHECK(writes > 3);
}

TEST_CASE("the limit") {
	const TempFolder folder("limit");
	const HookGuard guard;
	std::uint64_t free = 0;
	file_hooks().free_space = [&] { return free; };
	const auto limit = [&](std::uint64_t space, std::uint64_t used) {
		free = space;
		return disk_limit(folder / "not/there", std::nullopt, used);
	};
	CHECK(limit(100 * gb, 0) == 10 * gb);
	CHECK(limit(16 * gb, 0) == 8 * gb);
	CHECK(limit(8 * gb, 0) == 3 * gb);
	CHECK(limit(7 * gb, gb) == 3 * gb);
	free = 5 * gb;
	CHECK(disk_limit(folder / "", 5 * gb) == 5 * gb);
	CHECK(error_of([&] { mine(folder_data(), {}, {}, folder / "run"); }) ==
	      "only 5,000,000,000 bytes are free on the disk; set max_disk to say how many "
	      "the search may use");
	Settings s;
	s.max_disk = 5 * gb + 1;
	CHECK(error_of([&] { mine(folder_data(), s, {}, folder / "run"); }) ==
	      "max_disk is 5,000,000,001 bytes, but only 5,000,000,000 are free");
	CHECK_FALSE(fs::exists(folder / "run"));
}

TEST_CASE("other programs can fill the disk") {
	const TempFolder folder("full_disk");
	const HookGuard guard;
	std::uint64_t free = 100 * gb;
	file_hooks().free_space = [&] { return free; };
	Disk disk(folder / "");
	disk.limit = 100 * gb;
	itgm::detail::File f(folder / "x", itgm::detail::File::Open::create);
	disk.write(f, "abc");
	free = 1;
	disk.write(f, "abc"); // it does not look at the free space each time
	CHECK(disk.used == 6);
	const std::string much(64'000'000, 'x');
	CHECK(error_of([&] { disk.write(f, much); }) == "the disk is full");
	disk.limit = 8;
	CHECK(error_of([&] { disk.write(f, "abc"); }) ==
	      "the run reached its disk limit of 8 bytes");
	f.close();
	disk.measure();
	CHECK(disk.used == 6);
}

TEST_CASE("a step that failed can be tried again") {
	const TempFolder folder("again");
	Miner miner(folder_data(), {}, {}, folder / "run");
	miner.step();
	{
		const HookGuard guard;
		file_hooks().before_change = [](const fs::path& path) {
			if (path.filename() == "patterns.bin") {
				throw FileError(path.string(), "No space left on device");
			}
		};
		CHECK_THROWS_AS(miner.step(), DiskError);
	}
	CHECK(miner.size() == 0);
	miner.step();
	CHECK(miner.size() == 1);
}

TEST_CASE("a folder must be new") {
	const TempFolder folder("new");
	itgm_test::write_file(folder / "data.itgm", "mine");
	const auto error = [&](const std::string& name) {
		return error_of([&] { mine(folder_data(), {}, {}, folder / name); });
	};
	CHECK(has(error(""), "is not empty; choose a new folder"));
	CHECK(has(error("data.itgm"), "is not empty; choose a new folder"));
	CHECK(has(error_of([&] { save_result(mine(folder_data()), folder / ""); }),
	          "is not empty"));
	CHECK(contents(folder / "") == Contents{{"data.itgm", "mine"}});
	Miner(folder_data(), {}, {}, folder / "run").step();
	CHECK(has(error("run"), "already holds a run that can be resumed"));
	fs::create_directories(folder / "empty");
	CHECK(error("empty") == "no error");
}

TEST_CASE("bad settings and names leave no folder") {
	const TempFolder folder("bad");
	Settings s;
	s.top_k = 0;
	CHECK(has(error_of([&] { mine(folder_data(), s, {}, folder / "run"); }), "top_k"));
	LabelMaps maps;
	maps.set(Part::vertex, LabelMap({" bad ", "good"}));
	CHECK(has(
	    error_of([&] { mine(Dataset(folder_data(), maps), {}, {}, folder / "run"); }),
	    "cannot be written"));
	CHECK_FALSE(fs::exists(folder / "run"));
}

TEST_CASE("what cannot be resumed") {
	const TempFolder folder("not_resumed");
	CHECK(has(error_of([&] { resume(folder / ""); }), "holds no saved run"));
	Miner miner(itgm_test::cycle(4));
	miner.step();
	save_result(miner.finish(), folder / "memory");
	CHECK(has(error_of([&] { resume(folder / "memory"); }), "ran in memory"));

	{
		Miner part(folder_data(), {}, {}, folder / "run");
		part.step();
		part.step();
	}
	const Contents before = contents(folder / "run");
	const auto damaged = [&](const std::string& file, const std::string& data) {
		itgm_test::write_file(folder / "run" / file, data);
		const std::string error = error_of([&] { resume(folder / "run"); });
		for (const auto& [name, text] : before) {
			itgm_test::write_file(folder / "run" / name, text);
		}
		return error;
	};
	const std::string graphs = before.at("patterns.itgm");
	CHECK(
	    has(damaged("patterns.itgm", graphs.substr(0, graphs.size() - 1)), "damaged"));
	const std::string checkpoint = before.at("checkpoint.txt");
	const auto changed = [&](const std::string& old, const std::string& text) {
		std::string data = checkpoint;
		const auto at = data.find(old);
		REQUIRE(at != std::string::npos);
		return damaged("checkpoint.txt", data.replace(at, old.size(), text));
	};
	CHECK(has(changed("next ", "later "), "is damaged: it has no next"));
	CHECK(has(changed("smallest ", "largest "), "no smallest instance"));
	CHECK(has(changed("length patterns.bin", "length x"), "no length of patterns.bin"));
	CHECK(has(changed("size 1 ", "size 1 9"), "damaged"));
	CHECK(has(changed("automorphisms ", "automorphisms 3 / 5 5 5\nx "),
	          "do not fit their pattern"));
	CHECK(resume(folder / "run").complete);
}

TEST_CASE("a run goes on in the byte order that it started in") {
	// The numbers in the folder are swapped by hand, as another machine would have
	// written them.
	const TempFolder folder("order");
	Settings s;
	s.max_size = 1;
	s.extension_graph = true;
	mine(folder_data(), s, {}, folder / "whole");
	const ByteOrder other =
	    machine_order() == ByteOrder::little ? ByteOrder::big : ByteOrder::little;
	const auto run = Run(folder / "whole").number();
	{
		Miner miner(folder_data(), s, {}, folder / "run");
	}
	for (const auto& [name, kind] : {std::pair("patterns.bin", FileKind::patterns),
	                                 std::pair("children.bin", FileKind::children),
	                                 std::pair("parents.bin", FileKind::parents)}) {
		itgm_test::write_file(folder / "run" / name, file_header(kind, run, other));
	}
	check_same(resume(folder / "run"), Run(folder / "whole").result());
	CHECK(check_run(folder / "run").empty());
	CHECK(InstanceFile(folder / "run" / "chosen.instances.bin").order() == other);
	check_same(Run(folder / "run").result(), Run(folder / "whole").result());
}

TEST_CASE("functions have to be given again") {
	const TempFolder folder("functions");
	Hooks hooks;
	hooks.importance = [](const Candidate& c) { return c.size() + 0.1; };
	hooks.filter = [](const Candidate& c) {
		return c.size() == 0 ? Verdict::hide : Verdict::keep;
	};
	Settings s;
	s.extension_graph = true;
	s.max_size = 3;
	const auto whole = mine(folder_data(), s, hooks, folder / "whole");
	check_same(whole, mine(folder_data(), s, hooks));
	check_same(Run(folder / "whole").result(), whole);
	{
		Miner miner(folder_data(), s, hooks, folder / "run");
		miner.step();
		miner.step();
	}
	CHECK(
	    error_of([&] { resume(folder / "run"); }) ==
	    "the search has a function for importance, which the folder cannot hold; give "
	    "it again, as resume(folder, importance=...)");
	check_same(resume(folder / "run", std::nullopt, std::nullopt, hooks), whole);
	CHECK(contents(folder / "run") == contents(folder / "whole"));
	Miner(folder_data(), s, {}, folder / "plain").step();
	CHECK(error_of([&] {
		      resume(folder / "plain", std::nullopt, std::nullopt, hooks);
	      }) == "the search was started without importance, so it cannot be resumed "
	            "with it");
}

TEST_CASE("a watch function can stop a run, which can then go on") {
	const TempFolder folder("watch");
	Hooks hooks;
	hooks.watch = [](const Status& status) {
		if (status.size == 2) {
			status.stop("seen\nenough");
		}
	};
	const auto part = mine(folder_data(), {}, hooks, folder / "run");
	CHECK(part.stopped == "seen enough");
	CHECK(part.largest_size == 1);
	CHECK(Run(folder / "run").stopped() == "seen enough");
	check_same(resume(folder / "run"), mine(folder_data()));
}
