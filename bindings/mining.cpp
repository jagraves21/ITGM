// Python bindings for the search in cpp/include/itgm/mining, used by
// itgm/_cpp/mining.py.
//
// A search runs without the GIL, and takes it to call Python: the user's functions, and
// the store of a search with a results folder. It calls them on an object that step
// gets, and does not keep it, so that Python can free a search that a function refers
// to.
#include <algorithm>
#include <cstdint>
#include <map>
#include <memory>
#include <optional>
#include <string>
#include <tuple>
#include <utility>
#include <vector>

#include "itgm/errors.hpp"
#include "itgm/mining/duplicates.hpp"
#include "itgm/mining/hooks.hpp"
#include "itgm/mining/miner.hpp"
#include "itgm/mining/scoring.hpp"
#include "itgm/mining/settings.hpp"
#include "itgm/mining/state.hpp"
#include "itgm/mining/store.hpp"

#include "convert.hpp"

namespace itgm_bindings {

namespace {

using namespace itgm::mining;

// (top_k, min_instances, duplicates, automorphisms, selection, mode, graph type,
// config, theoretical, extension graph, importance, filter, search, beam width, largest
// size, most patterns, instances to save, draws, seed, min_graphs, rescore); importance
// and filter say whether there is such a function.
using SettingsData =
    std::tuple<int, int, std::string, std::string, std::string, std::string, TypeData,
	           ConfigData, bool, bool, bool, bool, std::string, std::optional<int>,
	           std::optional<int>, std::optional<int>, std::string, std::optional<int>,
	           std::optional<std::uint64_t>, int, std::optional<int>>;
// See pattern_data.
using PatternData = std::tuple<int, std::shared_ptr<Graph>, int, double, double, double,
                               std::size_t, bool, std::vector<InstanceData>,
                               std::optional<double>, bool, std::size_t>;
using RankedData = std::pair<PatternData, IntList>;
using KnownData =
    std::tuple<int, std::shared_ptr<Graph>, std::optional<std::vector<Permutation>>>;
// (uncompressed, sizes, next ID, best, last)
using CheckpointData =
    std::tuple<double, std::vector<std::pair<std::size_t, std::uint64_t>>, int,
	           std::vector<RankedData>, std::vector<KnownData>>;

// (size, number of instances, L(H) + L(D | H), importance, smallest instance, number of
// graphs)
using FoundData = std::tuple<int, std::size_t, double, std::optional<double>,
                             std::vector<int>, std::size_t>;
using ScoredData = std::pair<PatternData, std::optional<PatternData>>;
// (random, at, next, start, children)
using WalksData = std::tuple<std::uint64_t, std::optional<int>, std::optional<int>,
                             std::vector<int>, std::map<int, std::vector<int>>>;
// (uncompressed, sizes, found, waiting, best, extended, skipped, walks, patterns,
// links, starting)
using StateData = std::tuple<double, std::vector<std::pair<std::size_t, std::uint64_t>>,
                             std::vector<FoundData>, std::vector<KnownData>,
                             std::vector<std::vector<ScoredData>>, std::size_t,
                             std::size_t, std::optional<WalksData>,
                             std::vector<PatternData>, std::vector<Link>, bool>;

// Python has no const graphs; the bindings offer no way to change one.
std::shared_ptr<Graph> graph_object(const std::shared_ptr<const Graph>& g) {
	return std::const_pointer_cast<Graph>(g);
}

// An instance list as (vertices, edges, the numbers' bytes).
py::tuple list_data(const InstanceList& x) {
	const std::vector<int>& numbers = x.numbers();
	return py::make_tuple(x.num_vertices(), x.num_edges(),
	                      py::bytes(reinterpret_cast<const char*>(numbers.data()),
	                                numbers.size() * sizeof(int)));
}

// A pattern as (ID, graph, size, L(H), L(D | H), L(D), number of instances, optimal,
// chosen instances, importance, hidden, number of graphs).
py::tuple pattern_data(const MinedPattern& p, bool theoretical) {
	return py::make_tuple(p.id, graph_object(p.graph), p.size,
	                      length_object(p.pattern_length, theoretical),
	                      length_object(p.data_length, theoretical),
	                      length_object(p.uncompressed, theoretical), p.num_instances,
	                      p.optimal, instance_data(p.instances), p.importance, p.hidden,
	                      p.num_graphs);
}

MinedPattern make_pattern(PatternData& data) {
	auto& [id, graph, size, pattern_length, data_length, uncompressed, num_instances,
	       optimal, instances, importance, hidden, num_graphs] = data;
	return {id,
	        graph,
	        size,
	        pattern_length,
	        data_length,
	        uncompressed,
	        num_instances,
	        optimal,
	        make_instances(instances),
	        importance,
	        hidden,
	        num_graphs};
}

std::vector<SizeCount>
make_sizes(const std::vector<std::pair<std::size_t, std::uint64_t>>& data) {
	std::vector<SizeCount> out;
	for (const auto& [patterns, instances] : data) {
		out.push_back({patterns, instances});
	}
	return out;
}

SearchState make_state(StateData& data) {
	auto& [uncompressed, sizes, found, waiting, best, extended, skipped, walks,
	       patterns, links, starting] = data;
	SearchState out;
	out.uncompressed = uncompressed;
	out.sizes = make_sizes(sizes);
	for (auto& [size, num_instances, mdl, importance, smallest, num_graphs] : found) {
		out.found.push_back(
		    {size, num_instances, mdl, importance, std::move(smallest), num_graphs});
	}
	for (auto& [id, graph, generators] : waiting) {
		out.waiting.push_back({id, graph, std::move(generators)});
	}
	for (auto& shortlist : best) {
		auto& scored = out.best.emplace_back();
		for (auto& [first, second] : shortlist) {
			scored.push_back({make_pattern(first), std::nullopt});
			if (second) {
				scored.back().second = make_pattern(*second);
			}
		}
	}
	out.extended = extended;
	out.skipped = skipped;
	out.starting = starting;
	if (walks) {
		auto& [random, at, next, start, children] = *walks;
		out.walks = Walks{random, at, next, std::move(start), std::move(children)};
	}
	for (PatternData& p : patterns) {
		out.patterns.push_back(make_pattern(p));
	}
	out.links = std::move(links);
	return out;
}

// The same without what the other functions of a search give.
py::tuple state_data(const SearchState& state, bool theoretical) {
	py::list found;
	for (const FoundPattern& x : state.found) {
		found.append(py::make_tuple(x.size, x.num_instances,
		                            length_object(x.mdl, theoretical), x.importance,
		                            int_tuple(x.smallest), x.num_graphs));
	}
	py::list waiting;
	for (const Known& x : state.waiting) {
		py::object generators = py::none();
		if (x.generators) {
			py::list tuples;
			for (const Permutation& a : *x.generators) {
				tuples.append(int_tuple(a));
			}
			generators = std::move(tuples);
		}
		waiting.append(py::make_tuple(x.id, graph_object(x.graph), generators));
	}
	py::list best;
	for (const auto& shortlist : state.best) {
		py::list scored;
		for (const auto& [first, second] : shortlist) {
			scored.append(py::make_tuple(
			    pattern_data(first, theoretical),
			    second ? py::object(pattern_data(*second, theoretical)) : py::none()));
		}
		best.append(scored);
	}
	py::object walks = py::none();
	if (state.walks) {
		const Walks& w = *state.walks;
		walks = py::make_tuple(w.random, w.at, w.next, w.start, w.children);
	}
	return py::make_tuple(found, waiting, best, state.extended, walks, state.starting);
}

py::list size_data(const std::vector<SizeCount>& sizes) {
	py::list out;
	for (const SizeCount& x : sizes) {
		out.append(py::make_tuple(x.patterns, x.instances));
	}
	return out;
}

// A candidate, and whether lengths are theoretical.
struct PyCandidate {
	Candidate candidate;
	bool theoretical;
};

// A search, and the Python object that it calls while a step runs.
class PyMiner {
public:
	PyMiner(const std::vector<std::shared_ptr<Graph>>& data, const SettingsData& how,
	        std::shared_ptr<MemoryStore> memory,
	        std::optional<CheckpointData> checkpoint, std::optional<StateData> state,
	        bool saves_state, const std::vector<std::shared_ptr<Graph>>& initial)
	    : theoretical_(std::get<8>(how)), saves_state_(saves_state) {
		const auto& [top_k, min_instances, duplicates, automorphisms, selection, mode,
		             type, config, theoretical, extension_graph, importance, filter,
		             search, beam_width, max_size, max_patterns, save_instances, draws,
		             seed, min_graphs, rescore] = how;
		Settings s;
		s.top_k = top_k;
		s.min_instances = min_instances;
		s.min_graphs = min_graphs;
		s.duplicates = duplicates_from_name(duplicates);
		s.automorphisms = automorphisms_from_name(automorphisms);
		s.selection = selection_from_name(selection);
		s.mode = itgm::compression::mode_from_name(mode);
		s.graph_type = make_type(type);
		s.config = make_config(config);
		s.theoretical = theoretical;
		s.extension_graph = extension_graph;
		s.search = search_from_name(search);
		s.beam_width = beam_width;
		s.rescore = rescore;
		s.max_size = max_size;
		s.max_patterns = max_patterns;
		s.draws = draws;
		s.seed = seed;
		s.save_instances = save_instances_from_name(save_instances);
		for (const auto& pattern : initial) {
			s.initial_patterns.push_back(*pattern);
		}
		std::shared_ptr<Store> store = std::move(memory);
		if (!store) {
			store = std::make_shared<PyStore>(*this);
		}
		Checkpoint at;
		if (checkpoint) {
			auto& [uncompressed, sizes, next_id, best, last] = *checkpoint;
			at.uncompressed = uncompressed;
			at.sizes = make_sizes(sizes);
			at.next_id = next_id;
			for (auto& [pattern, smallest] : best) {
				at.best.push_back({make_pattern(pattern), std::move(smallest)});
			}
			for (auto& [id, graph, generators] : last) {
				at.last.push_back({id, graph, std::move(generators)});
			}
		}
		std::optional<SearchState> from;
		if (state) {
			from = make_state(*state);
		}
		std::vector<Graph> graphs;
		for (const auto& g : data) {
			graphs.push_back(*g);
		}
		itgm::Dataset dataset(std::move(graphs));
		py::gil_scoped_release release;
		if (from) {
			miner_ = std::make_unique<Miner>(std::move(dataset), s,
			                                 hooks(importance, filter),
			                                 std::move(store), std::move(*from));
		} else {
			miner_ = std::make_unique<Miner>(std::move(dataset), s,
			                                 hooks(importance, filter),
			                                 std::move(store), std::move(at));
		}
	}

	void step(const py::object& calls, bool watched) {
		const Calls during(*this, calls);
		watched_ = watched;
		py::gil_scoped_release release;
		miner_->step();
	}

	py::list next_counts(const py::object& calls) {
		const Calls during(*this, calls);
		std::vector<NextCount> counts;
		{
			py::gil_scoped_release release;
			counts = miner_->next_counts();
		}
		py::list out;
		for (const NextCount& x : counts) {
			out.append(py::make_tuple(x.num_vertices, x.num_edges, x.instances));
		}
		return out;
	}

	bool exhausted() const {
		return miner_->exhausted();
	}
	// These are for a search that extends one pattern at a time.
	void skip(const py::object& calls) {
		const Calls during(*this, calls);
		py::gil_scoped_release release;
		miner_->skip();
	}
	py::tuple state() const {
		return state_data(miner_->state(), theoretical_);
	}
	// The best patterns, best first.
	py::list ordered_best() const {
		py::list out;
		for (const MinedPattern& p : miner_->best()) {
			out.append(pattern_data(p));
		}
		return out;
	}
	// Every pattern, and the links between them.
	py::tuple extension_graph() const {
		const ExtensionGraph graph = miner_->extension_graph();
		py::list patterns;
		for (const MinedPattern& p : graph.patterns) {
			patterns.append(pattern_data(p));
		}
		return py::make_tuple(patterns, graph.links);
	}

	py::object uncompressed() const {
		return length_object(miner_->checkpoint().uncompressed, theoretical_);
	}
	py::list sizes() const {
		return size_data(miner_->sizes());
	}
	// (ID, pattern) for the best patterns, with None for those that are known.
	py::list best(const std::vector<int>& known) const {
		py::list out;
		for (const Ranked& x : miner_->checkpoint().best) {
			const int id = x.pattern.id;
			const bool skip = std::find(known.begin(), known.end(), id) != known.end();
			out.append(py::make_tuple(id, skip ? py::object(py::none())
			                                   : pattern_data(x.pattern)));
		}
		return out;
	}
	// The patterns from the one with this ID, and the links to them.
	py::list patterns(int first) const {
		py::list out;
		for (const MinedPattern& p : miner_->checkpoint().patterns) {
			if (p.id >= first) {
				out.append(pattern_data(p));
			}
		}
		return out;
	}
	py::list links(int first) const {
		py::list out;
		for (const Link& x : miner_->checkpoint().links) {
			if (x.second >= first) {
				out.append(py::make_tuple(x.first, x.second));
			}
		}
		return out;
	}

private:
	// Sets what the search calls, while it lives.
	class Calls {
	public:
		Calls(PyMiner& miner, const py::object& calls) : miner_(miner) {
			if (miner_.calls_) {
				throw itgm::MiningError(
				    "the search is busy: a step has not returned yet");
			}
			miner_.calls_ = calls;
		}
		~Calls() {
			miner_.calls_ = py::object();
		}
		Calls(const Calls&) = delete;
		Calls& operator=(const Calls&) = delete;

	private:
		PyMiner& miner_;
	};

	// Keeps the instance lists with a store in Python.
	class PyStore : public Store {
	public:
		explicit PyStore(const PyMiner& miner) : miner_(miner) {}

		void start(int size) override {
			py::gil_scoped_acquire gil;
			miner_.calls_.attr("start")(size);
		}
		void save(int id, const std::shared_ptr<const Graph>& pattern,
		          const InstanceListPtr& instances) override {
			py::gil_scoped_acquire gil;
			miner_.calls_.attr("save")(id, graph_object(pattern),
			                           list_data(*instances));
		}
		InstanceListPtr load(int id,
		                     const std::shared_ptr<const Graph>& pattern) override {
			py::gil_scoped_acquire gil;
			const py::buffer numbers =
			    miner_.calls_.attr("load")(id, graph_object(pattern));
			const py::buffer_info info = numbers.request();
			if (info.itemsize != sizeof(int) || info.ndim != 1) {
				throw itgm::MiningError("the store gave no instance list");
			}
			const int* first = static_cast<const int*>(info.ptr);
			return std::make_shared<InstanceList>(
			    pattern->num_vertices(), static_cast<int>(pattern->edges().size()),
			    std::vector<int>(first, first + info.size));
		}
		void drop(int id) override {
			py::gil_scoped_acquire gil;
			miner_.calls_.attr("drop")(id);
		}
		void discard(int id) override {
			py::gil_scoped_acquire gil;
			miner_.calls_.attr("discard")(id);
		}
		bool saves_state() const override {
			return miner_.saves_state_;
		}
		void commit(const Level& level) override {
			py::gil_scoped_acquire gil;
			py::list patterns;
			for (const MinedPattern& p : level.patterns) {
				patterns.append(miner_.pattern_data(p));
			}
			py::list generators;
			for (const auto& [id, found] : level.generators) {
				py::list tuples;
				for (const Permutation& a : *found) {
					tuples.append(int_tuple(a));
				}
				generators.append(py::make_tuple(id, tuples));
			}
			py::list top;
			for (const auto& [id, smallest] : level.top) {
				top.append(py::make_tuple(id, int_tuple(*smallest)));
			}
			miner_.calls_.attr("commit")(level.size, patterns, level.links, generators,
			                             level.next_id, size_data(level.sizes), top,
			                             level.beam);
		}
		void abandon() override {
			py::gil_scoped_acquire gil;
			miner_.calls_.attr("abandon")();
		}

	private:
		const PyMiner& miner_;
	};

	Hooks hooks(bool importance, bool filter) {
		Hooks out;
		if (importance) {
			out.importance = [this](const Candidate& c) {
				py::gil_scoped_acquire gil;
				return calls_.attr("importance")(PyCandidate{c, theoretical_})
				    .cast<double>();
			};
		}
		if (filter) {
			out.filter = [this](const Candidate& c) {
				py::gil_scoped_acquire gil;
				const auto verdict = calls_.attr("filter")(PyCandidate{c, theoretical_})
				                         .cast<std::string>();
				return verdict == "keep"   ? Verdict::keep
				       : verdict == "hide" ? Verdict::hide
				                           : Verdict::prune;
			};
		}
		out.watch = [this](const Status& s) {
			if (!watched_) {
				return;
			}
			py::gil_scoped_acquire gil;
			const py::object pattern =
			    s.pattern ? py::object(pattern_data(*s.pattern)) : py::none();
			if (calls_
			        .attr("watch")(event_name(s.event), s.size, s.found, s.extended,
			                       s.to_extend, pattern)
			        .cast<bool>()) {
				s.stop();
			}
		};
		return out;
	}

	py::tuple pattern_data(const MinedPattern& p) const {
		return itgm_bindings::pattern_data(p, theoretical_);
	}

	bool theoretical_;
	bool saves_state_; // whether the store in Python does
	bool watched_ = false;
	py::object calls_;
	std::unique_ptr<Miner> miner_;
};

MemoryStore::Keep keep_from_name(const std::string& name) {
	return name == "all"    ? MemoryStore::Keep::all
	       : name == "best" ? MemoryStore::Keep::best
	                        : MemoryStore::Keep::none;
}

} // namespace

void bind_mining(py::module_& m) {
	py::class_<MemoryStore, std::shared_ptr<MemoryStore>>(
	    m, "MemoryStore", "Keeps the instance lists of a search in memory.")
	    .def(py::init([](const std::string& keep) {
		         return std::make_shared<MemoryStore>(keep_from_name(keep));
	         }),
		     py::arg("keep"))
	    .def("__len__", &MemoryStore::size)
	    .def(
	        "get",
	        [](const MemoryStore& store, int id) { return list_data(*store.get(id)); },
	        py::arg("id"),
	        "A pattern's instances, as (vertices, edges, the numbers' bytes).");

	py::class_<PyCandidate>(m, "Candidate",
	                        "A new pattern, whose score is found when "
	                        "it is first asked for.")
	    .def("same_as",
		     [](const PyCandidate& a, const PyCandidate& b) {
		         return a.candidate.same_as(b.candidate);
	         })
	    .def("graph",
		     [](const PyCandidate& c) { return graph_object(c.candidate.graph()); })
	    .def("size", [](const PyCandidate& c) { return c.candidate.size(); })
	    .def("all_instances",
		     [](const PyCandidate& c) {
		         return list_data(*c.candidate.all_instances());
	         })
	    .def("selection",
		     [](const PyCandidate& c) {
		         const itgm::compression::Selection* s = nullptr;
		         {
			         py::gil_scoped_release release;
			         s = &c.candidate.selection();
		         }
		         return py::make_tuple(instance_data(s->instances),
				                       length_object(s->length, c.theoretical),
				                       itgm::compression::method_name(s->method),
				                       s->optimal);
	         })
	    .def("pattern_length", [](const PyCandidate& c) {
		    double length = 0;
		    {
			    py::gil_scoped_release release;
			    length = c.candidate.pattern_length();
		    }
		    return length_object(length, c.theoretical);
	    });

	py::class_<PyMiner>(m, "Miner", "A search, one step at a time.")
	    .def(py::init<const std::vector<std::shared_ptr<Graph>>&, const SettingsData&,
		              std::shared_ptr<MemoryStore>, std::optional<CheckpointData>,
		              std::optional<StateData>, bool,
		              const std::vector<std::shared_ptr<Graph>>&>(),
		     py::arg("data"), py::arg("settings"), py::arg("memory"),
		     py::arg("checkpoint"), py::arg("state"), py::arg("saves_state"),
		     py::arg("initial"),
		     "Without a store in memory, step and next_counts call that of calls.")
	    .def("step", &PyMiner::step, py::arg("calls"), py::arg("watched"))
	    .def("next_counts", &PyMiner::next_counts, py::arg("calls"))
	    .def("uncompressed", &PyMiner::uncompressed)
	    .def("sizes", &PyMiner::sizes)
	    .def("best", &PyMiner::best, py::arg("known"))
	    .def("patterns", &PyMiner::patterns, py::arg("first"))
	    .def("links", &PyMiner::links, py::arg("first"))
	    .def("exhausted", &PyMiner::exhausted)
	    .def("skip", &PyMiner::skip, py::arg("calls"))
	    .def("state", &PyMiner::state)
	    .def("ordered_best", &PyMiner::ordered_best)
	    .def("extension_graph", &PyMiner::extension_graph);
}

} // namespace itgm_bindings
