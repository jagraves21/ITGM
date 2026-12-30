// Tests for cpp/src/itgm/mining/spilling.cpp, state.cpp and values.cpp
#include <algorithm>
#include <new>

#include "itgm/mining/spilling.hpp"

#include "folder_support.hpp"

using namespace itgm;
using namespace itgm::mining;
using itgm::detail::file_hooks;
using itgm::mining::detail::spilling_limits;
using itgm_test::check_same;
using itgm_test::complete;
using itgm_test::Contents;
using itgm_test::contents;
using itgm_test::error_of;
using itgm_test::folder_collection;
using itgm_test::folder_data;
using itgm_test::has;
using itgm_test::HookGuard;
using itgm_test::swap_text;
using itgm_test::TempFolder;

namespace fs = std::filesystem;

namespace {

constexpr SearchBy ordered[] = {SearchBy::best_first, SearchBy::depth_first,
                                SearchBy::random};
constexpr int all_patterns = 1'000'000;

// Sets the limits, and puts the usual ones back at the end of the test.
struct Limits {
	explicit Limits(std::size_t memory, double interval = 300) {
		spilling_limits() = {};
		spilling_limits().memory = memory;
		spilling_limits().interval = interval;
		spilling_limits().share = interval == 0 ? 0 : 20;
	}
	~Limits() {
		spilling_limits() = {};
	}
};

Settings settings_for(SearchBy search, std::optional<int> max_size) {
	Settings s;
	s.search = search;
	s.min_instances = 1;
	s.max_size = max_size;
	return s;
}

// The settings with what to save, in every combination that uses other files.
std::vector<Settings> ways_to_save(const Settings& s) {
	std::vector<Settings> out(4, s);
	out[0].save_instances = SaveInstances::none;
	out[1].extension_graph = true;
	out[2].save_instances = out[3].save_instances = SaveInstances::all;
	out[2].combine = out[3].extension_graph = true;
	return out;
}

// The files other than run.txt, which has the limits.
Contents results(const fs::path& folder) {
	Contents out = contents(folder);
	out.erase("run.txt");
	return out;
}

std::vector<std::string> lists(const fs::path& folder) {
	std::vector<std::string> out;
	for (const auto& item : contents(folder)) {
		if (item.first.rfind("lists-", 0) == 0) {
			out.push_back(item.first);
		}
	}
	return out;
}

} // namespace

TEST_CASE("a search that is stopped and resumed gives the same files") {
	const Limits limits(60);
	const TempFolder folder("spilling_agree");
	int run = 0;
	for (const SearchBy search : ordered) {
		for (Settings s : ways_to_save(settings_for(search, 3))) {
			s.top_k = run % 3 == 0 ? 3 : 10;
			s.automorphisms =
			    run % 2 == 0 ? Automorphisms::canonical : Automorphisms::lookup;
			const std::string name = std::to_string(run++);
			const auto memory = mine(folder_data(), s);
			save_result(memory, folder / (name + "m"));
			check_same(mine(folder_data(), s, {}, folder / (name + "d")), memory);
			CHECK(contents(folder / (name + "m")) == contents(folder / (name + "d")));

			const fs::path in_parts = folder / (name + "p");
			s.max_patterns = 1;
			auto part = mine(folder_data(), s, {}, in_parts);
			for (const int most : {3, 8, 20}) {
				CHECK_FALSE(part.complete);
				CHECK(check_run(in_parts).empty());
				{
					Run saved(in_parts);
					CHECK(saved.unfinished());
					CHECK_FALSE(saved.checkpoint());
					check_same(saved.result(), part);
					if (s.save_instances == SaveInstances::all) {
						for (const MinedPattern& p : saved.patterns()) {
							CHECK(saved.instances(p.id).size() == p.num_instances);
						}
					}
				}
				part = resume(in_parts, {}, {}, {}, most);
			}
			check_same(resume(in_parts, {}, {}, {}, all_patterns), memory);
			CHECK(results(in_parts) == results(folder / (name + "d")));
			CHECK(check_run(in_parts).empty());
		}
	}
}

TEST_CASE("theoretical lengths and functions, stopped and resumed") {
	const Limits limits(60);
	const TempFolder folder("spilling_hooks");
	Hooks hooks;
	hooks.importance = [](const Candidate& c) { return c.bits_saved() / 7; };
	hooks.filter = [](const Candidate& c) {
		return c.size() == 2 ? Verdict::hide : Verdict::keep;
	};
	for (const SearchBy search : ordered) {
		Settings s = settings_for(search, 3);
		s.theoretical = s.extension_graph = true;
		const std::string name = std::to_string(static_cast<int>(search));
		const auto whole = mine(folder_data(), s, hooks, folder / (name + "w"));
		s.max_patterns = 12;
		const auto part = mine(folder_data(), s, hooks, folder / name);
		CHECK_FALSE(part.complete);
		check_same(Run(folder / name).result(), part);
		check_same(resume(folder / name, {}, {}, hooks, all_patterns), whole);
		CHECK(results(folder / name) == results(folder / (name + "w")));
	}
}

namespace {

// The computer loses power.
struct Crash {};

} // namespace

TEST_CASE("a search that extends one pattern can be resumed after any moment") {
	const Limits limits(60, 0); // save after each step
	const TempFolder folder("spilling_crash");
	const HookGuard guard;
	for (const SearchBy search : ordered) {
		Settings s = settings_for(search, 2);
		s.save_instances = SaveInstances::all;
		s.extension_graph = search == SearchBy::random;
		s.combine = search == SearchBy::best_first;
		const Dataset data = search == SearchBy::best_first ? folder_collection()
		                                                    : Dataset(folder_data());
		int count = 0;
		int last = all_patterns;
		file_hooks().before_change = [&](const fs::path&) {
			if (count++ >= last) {
				throw Crash{};
			}
		};
		const std::string name = std::to_string(static_cast<int>(search));
		const auto result = mine(data, s, {}, folder / (name + "whole"));
		const Contents expected = contents(folder / (name + "whole"));
		const int total = count;
		const int step = 1 + total / 150;
		int resumed = 0;
		for (int at = 0; at < total; at += step) {
			const fs::path path = folder / (name + "_" + std::to_string(at));
			count = 0;
			last = at;
			CHECK_THROWS_AS(mine(data, s, {}, path), Crash);
			last = all_patterns;
			const Contents there = fs::exists(path) ? contents(path) : Contents{};
			if (there.count("checkpoint.txt") == 0 && there.count("search.txt") == 0) {
				continue; // it had only just started, or was as good as finished
			}
			if (there.count("checkpoint.txt") == 0) {
				CHECK(check_run(path).empty());
			} else {
				CHECK(has(error_of([&] { Run run(path); }), "resume it to finish"));
			}
			check_same(resume(path), result);
			CHECK(contents(path) == expected);
			fs::remove_all(path);
			++resumed;
		}
		CHECK(resumed > 50);
	}
}

TEST_CASE("limits on the disk for a search that extends one pattern") {
	const Limits limits(500);
	const TempFolder folder("spilling_limits");
	for (const SearchBy search : ordered) {
		const std::string name = std::to_string(static_cast<int>(search));
		Settings s = settings_for(search, std::nullopt);
		s.selection = selection_from_name("greedy");
		Settings little = s;
		little.max_disk = 12'000;
		const auto part = mine(complete(7), little, {}, folder / name);
		CHECK(part.stopped ==
		      "the instances of the next patterns may not fit in max_disk");
		std::size_t used = 0;
		for (const auto& item : contents(folder / name)) {
			used += item.second.size();
		}
		CHECK(used <= 12'000);
		s.max_patterns = 12;
		check_same(resume(folder / name, {}, 10'000'000, {}, 12), mine(complete(7), s));

		little.max_size = s.max_size = 4;
		s.max_patterns.reset();
		const fs::path other = folder / (name + "s");
		const std::string error =
		    error_of([&] { mine(complete(7), little, {}, other); });
		CHECK(has(error, "disk limit of 12,000 bytes after finding "));
		CHECK(has(error, "from the last time that it was saved"));
		CHECK(check_run(other).empty());
		CHECK(Run(other).state() == "stopped");
		check_same(resume(other, {}, 10'000'000), mine(complete(7), s));
	}
	// Lists that are not needed any more make room for others.
	Settings s = settings_for(SearchBy::depth_first, 4);
	s.selection = selection_from_name("greedy");
	const auto whole = mine(complete(8), s);
	s.max_disk = 60'000;
	check_same(mine(complete(8), s, {}, folder / "tidy"), whole);
}

TEST_CASE("many files with lists are joined") {
	const Limits limits(60);
	spilling_limits().most_files = 2;
	const TempFolder folder("spilling_join");
	Settings s = settings_for(SearchBy::best_first, std::nullopt);
	s.save_instances = SaveInstances::all;
	s.extension_graph = true;
	s.max_patterns = 50;
	const auto whole = mine(folder_data(), s);
	s.max_patterns = 30;
	mine(folder_data(), s, {}, folder / "run");
	REQUIRE(lists(folder / "run").size() == 1);
	CHECK(lists(folder / "run")[0] > "lists-0004");
	check_same(resume(folder / "run", {}, {}, {}, 50), whole);
}

TEST_CASE("no room for the results of a search that extends one pattern") {
	const TempFolder folder("spilling_full");
	const HookGuard guard;
	const Settings s = settings_for(SearchBy::best_first, 3);
	bool started = false; // and has not failed yet
	Hooks hooks;
	hooks.watch = [&](const Status&) { started = true; };
	file_hooks().before_change = [&](const fs::path& path) {
		if (started && has(path.string(), "chosen")) {
			started = false;
			throw FileError(path.string(), "no space");
		}
	};
	const std::string error =
	    error_of([&] { mine(folder_data(), s, hooks, folder / "run"); });
	CHECK(has(error, "while writing the results; the run can be resumed"));
	file_hooks() = {};
	for (const auto& item : contents(folder / "run")) {
		CHECK_FALSE(has(item.first, ".final"));
	}
	CHECK(check_run(folder / "run").empty());
	check_same(resume(folder / "run"), mine(folder_data(), s));
}

TEST_CASE("the disk fails while new files replace the old") {
	const Limits limits(60, 0); // save after each step
	const TempFolder folder("spilling_replace");
	const HookGuard guard;
	Settings s = settings_for(SearchBy::random, 3);
	s.extension_graph = true;
	for (const int failures : {1, 2, 100}) {
		int calls = 0;
		file_hooks().before_change = [&](const fs::path& path) {
			if (path.filename() == "patterns.itgm" && ++calls > 5 &&
			    calls <= 5 + failures) {
				throw FileError(path.string(), "no luck");
			}
		};
		const fs::path path = folder / std::to_string(failures);
		const std::string error = error_of([&] { mine(folder_data(), s, {}, path); });
		CHECK(has(error, "no luck after finding"));
		CHECK((calls > 5 + failures) == (failures < 100)); // whether it saved again
		file_hooks() = {};
		check_same(resume(path), mine(folder_data(), s));
	}
}

TEST_CASE("steps, and a step that fails, with a results folder") {
	const Limits limits(60);
	const TempFolder folder("spilling_steps");
	const Settings s = settings_for(SearchBy::random, 3);
	Hooks hooks;
	bool fails = false;
	hooks.filter = [&](const Candidate& c) {
		return fails && c.size() == 3 ? throw std::bad_alloc() : Verdict::keep;
	};
	Miner disk(folder_data(), s, hooks, folder / "run");
	Miner memory(folder_data(), s, hooks);
	for (Miner* m : {&disk, &memory}) {
		for (int i = 0; i < 9; ++i) {
			if (i % 4 == 3) {
				m->skip();
			} else {
				m->step();
			}
		}
	}
	check_same(disk.result(), memory.result());
	CHECK(disk.count_next() == memory.count_next());
	CHECK(disk.next_fits());
	CHECK(disk.state().found.size() > 5);
	CHECK(has(error_of([&] { memory.state(); }), "does not keep what it needs"));
	const auto part = disk.finish();
	CHECK_FALSE(part.complete);
	check_same(Run(folder / "run").result(), part);

	fails = true;
	CHECK(has(error_of([&] { mine(folder_data(), s, hooks, folder / "other"); }),
	          "out of memory after finding "));
	CHECK(has(Run(folder / "other").stopped(), "out of memory"));
	fails = false;
	Settings filtered = s;
	check_same(resume(folder / "other", {}, {}, hooks).patterns,
	           mine(folder_data(), filtered, hooks).patterns);
}

TEST_CASE("a search goes on from its state in another store") {
	// Keeps every list, and says that the search can be resumed.
	struct Shared : MemoryStore {
		using MemoryStore::MemoryStore;
		bool saves_state() const override {
			return true;
		}
	};
	Settings s = settings_for(SearchBy::random, 3);
	s.save_instances = SaveInstances::all;
	s.extension_graph = true;
	const auto store = std::make_shared<Shared>(MemoryStore::Keep::all);
	Miner first(folder_data(), s, {}, store);
	for (int i = 0; i < 9; ++i) {
		first.step();
	}
	Miner second(folder_data(), s, {}, store, first.state());
	for (Miner* m : {&first, &second}) {
		while (!m->finished()) {
			m->step();
		}
	}
	check_same(first.result(), second.result());
	Settings wide;
	CHECK(error_of([&] { Miner(folder_data(), wide, {}, store, SearchState{}); }) ==
	      "a breadth-first search goes on from a checkpoint");
}

TEST_CASE("which searches cannot be resumed so, and damage") {
	const Limits limits(60);
	const TempFolder folder("spilling_damage");
	Settings s = settings_for(SearchBy::best_first, 3);
	s.max_patterns = 20;
	const fs::path run = folder / "run";
	mine(folder_data(), s, {}, run);
	CHECK(error_of([&] { resume(run, 4); }) ==
	      "a best-first search cannot be resumed with another max_size");
	CHECK(has(error_of([&] { mine(folder_data(), s, {}, run); }),
	          "already holds a run that can be resumed"));
	CHECK(has(error_of([&] { combine_run(run); }), "has not finished"));
	Settings wide;
	Miner(folder_data(), wide, {}, folder / "wide").step();
	CHECK(
	    has(error_of([&] { resume(folder / "wide", {}, {}, {}, 3); }), "max_patterns"));

	const Contents whole = contents(run);
	const auto damaged = [&](const auto& change) {
		for (const auto& [name, data] : whole) {
			itgm_test::write_file(run / name, data);
		}
		change();
		return error_of([&] { resume(run, {}, {}, {}, 30); });
	};
	const auto edit = [&](const std::string& name, const std::string& old,
	                      const std::string& text) {
		return damaged([&] { swap_text(run / name, old, text); });
	};
	CHECK(has(edit("search.txt", "extended ", "extended 1"), "checksum differs"));
	CHECK(has(edit("search.txt", "\nchecksum ", "\nsum "), "checksum differs"));
	CHECK(has(edit("search.itgm", "graph 2", "graph 3"), "checksum differs"));
	CHECK(has(edit("search.txt", "itgm", "it"), "is not an ITGM search file"));
	const std::string name = lists(run)[0];
	CHECK(has(damaged([&] { fs::remove(run / name); }),
	          "no file has the instances of pattern"));
	CHECK(damaged([&] { fs::remove(run / "search.itgm"); }) != "no error");
	CHECK(damaged([&] { itgm_test::write_file(run / name, ""); }) != "no error");
}
