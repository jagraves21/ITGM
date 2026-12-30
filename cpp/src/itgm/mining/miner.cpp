#include "itgm/mining/miner.hpp"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <new>
#include <numeric>
#include <tuple>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/interrupt.hpp"
#include "itgm/mining/detail/search.hpp"
#include "itgm/mining/disk.hpp"
#include "itgm/mining/spilling.hpp"

namespace itgm::mining {

namespace {

// The number that print writes with snprintf. Lengths and importances are rounded so
// that theoretical lengths, and what is worked out from them, can tie. Writing the
// number rounds it exactly as Python does.
template <typename Print>
double rounded(Print print) {
	const int length = print(nullptr, std::size_t{0});
	std::string text(static_cast<std::size_t>(length) + 1, '\0');
	print(text.data(), text.size());
	return std::strtod(text.c_str(), nullptr);
}

double rounded_length(double value) {
	return rounded([&](char* out, std::size_t size) {
		return std::snprintf(out, size, "%.6f", value);
	});
}

double rounded_importance(double value) {
	return rounded([&](char* out, std::size_t size) {
		return std::snprintf(out, size, "%.9g", value);
	});
}

} // namespace

namespace detail {

Rank::Rank(std::optional<double> importance, double mdl_, int size_,
           std::vector<int> smallest_)
    : unimportance(importance ? -rounded_importance(*importance) : 0.0),
      mdl(rounded_length(mdl_)), size(size_), smallest(std::move(smallest_)) {}

bool operator<(const Rank& a, const Rank& b) {
	return std::tie(a.unimportance, a.mdl, a.size, a.smallest) <
	       std::tie(b.unimportance, b.mdl, b.size, b.smallest);
}

} // namespace detail

namespace {

// The numbers of the items for which wanted is true, best first.
template <typename Wanted>
std::vector<std::size_t> ranking(const std::vector<Ranked>& items, Wanted&& wanted) {
	std::vector<std::pair<detail::Rank, std::size_t>> order;
	for (std::size_t i = 0; i < items.size(); ++i) {
		if (wanted(items[i].pattern)) {
			order.emplace_back(detail::Rank(items[i]), i);
		}
	}
	std::stable_sort(order.begin(), order.end(),
	                 [](const auto& a, const auto& b) { return a.first < b.first; });
	std::vector<std::size_t> out;
	for (const auto& item : order) {
		out.push_back(item.second);
	}
	return out;
}

} // namespace

std::vector<Ranked> detail::best_of(const std::vector<Ranked>& items, std::size_t k) {
	std::vector<Ranked> best;
	for (std::size_t i : ranking(items, [](const MinedPattern&) { return true; })) {
		if (best.size() == k) {
			break;
		}
		best.push_back(items[i]);
	}
	return best;
}

void detail::sort_by_id(std::vector<MinedPattern>& patterns) {
	std::sort(patterns.begin(), patterns.end(),
	          [](const MinedPattern& a, const MinedPattern& b) { return a.id < b.id; });
}

Miner::Prepared::Prepared(Dataset given, const Settings& wanted, const Hooks& hooks)
    : settings(wanted) {
	settings.check();
	const auto count = static_cast<int>(given.size());
	if (settings.min_graphs > count) {
		throw MiningError("min_graphs is " + std::to_string(settings.min_graphs) +
		                  ", but the data has " + std::to_string(count) +
		                  (count == 1 ? " graph" : " graphs"));
	}
	compression::check_labels(given);
	const GraphType t = settings.graph_type.value_or(given.minimal_type());
	std::vector<Graph> viewed;
	for (const Graph& g : given) {
		viewed.push_back(g.as_type(t));
	}
	data = std::make_shared<const Joined>(
	    std::make_shared<const Dataset>(std::move(given)));
	settings.initial_patterns =
	    fit_initial(settings.initial_patterns, *data->graph(), t, settings.max_size);
	if (settings.graph_type) {
		const LabelMaps maps = data->dataset()->label_maps();
		data = std::make_shared<const Joined>(std::make_shared<const Dataset>(
		    count == 1 ? Dataset(viewed[0], maps) : Dataset(std::move(viewed), maps)));
	}
	settings.graph_type = t;
	settings.importance = static_cast<bool>(hooks.importance);
	settings.filter = static_cast<bool>(hooks.filter);
	if (settings.search == SearchBy::branch_and_bound) {
		settings.check();
		check_bounded(*data->dataset());
	}
	if (settings.search == SearchBy::beam && !settings.beam_width) {
		settings.beam_width = default_beam_width;
	}
	if (settings.has_second_stage() && !settings.rescore) {
		settings.rescore = settings.usual_rescore();
	}
	if (one_at_a_time(settings.search) && !settings.max_size &&
	    !settings.max_patterns) {
		settings.max_patterns = default_max_patterns;
	}
	if (settings.search == SearchBy::random) {
		settings.draws = settings.draws.value_or(default_draws);
		settings.seed = settings.seed.value_or(0);
	}
}

Miner::Miner(Dataset data, const Settings& settings, Hooks hooks,
             std::shared_ptr<Store> store)
    : Miner(Prepared(std::move(data), settings, hooks), hooks, std::move(store)) {}

namespace {

// How a search scores its patterns. Branch and bound only scores patterns that may be
// among the best or lead to one that is, so it does not need two stages.
SelectBy selection_of(const Settings& settings) {
	return settings.search == SearchBy::branch_and_bound &&
	               settings.selection == SelectBy::two_stage
	           ? SelectBy::auto_
			   : settings.selection;
}

} // namespace

Miner::Miner(Prepared given, Hooks hooks, std::shared_ptr<Store> store)
    : joined_(std::move(given.data)), data_(joined_->graph()),
      settings_(std::move(given.settings)), hooks_(std::move(hooks)),
      extender_(data_, !settings_.initial_patterns.empty()),
      initial_(settings_.initial_patterns),
      scorer_(std::make_shared<Scorer>(joined_, settings_.mode, settings_.graph_type,
	                                   settings_.config, settings_.theoretical,
	                                   selection_of(settings_))),
      store_(std::move(store)) {
	at_.uncompressed = scorer_->uncompressed();
	if (!store_) {
		auto keep = MemoryStore::Keep::none;
		if (settings_.save_instances == SaveInstances::all) {
			keep = settings_.extension_graph ? MemoryStore::Keep::all
			                                 : MemoryStore::Keep::best;
		}
		store_ = std::make_shared<MemoryStore>(keep);
	}
	if (one_at_a_time(settings_.search)) {
		ordered_ = std::make_shared<Ordered>(settings_);
	}
}

Miner::Miner(Dataset data, const Settings& settings, Hooks hooks,
             std::shared_ptr<Store> store, Checkpoint checkpoint)
    : Miner(std::move(data), settings, std::move(hooks), std::move(store)) {
	if (checkpoint.sizes.empty()) {
		return;
	}
	if (ordered_) {
		throw MiningError("a " + std::string(search_name(settings.search)) +
		                  " search cannot start from a checkpoint");
	}
	auto scorer = std::make_shared<Scorer>(*scorer_);
	scorer->set_uncompressed(checkpoint.uncompressed);
	scorer_ = std::move(scorer);
	at_ = std::move(checkpoint);
}

Miner::Miner(Dataset data, const Settings& settings, Hooks hooks,
             std::shared_ptr<Store> store, SearchState state)
    : Miner(std::move(data), settings, std::move(hooks), std::move(store)) {
	if (!ordered_) {
		throw MiningError("a " + std::string(search_name(settings.search)) +
		                  " search goes on from a checkpoint");
	}
	if (!state.sizes.empty()) {
		go_on(std::move(state));
	}
}

// Settings that do not work are found before there is a folder.
Miner::Miner(Dataset data, const Settings& settings, Hooks hooks,
             const std::filesystem::path& folder)
    : Miner(std::move(data), settings, std::move(hooks)) {
	if (settings_.search == SearchBy::branch_and_bound) {
		throw MiningError("a branch-and-bound search cannot have an output folder");
	}
	if (ordered_) {
		spilling_ = SpillingStore::create(folder, joined_, settings_);
		store_ = spilling_;
	} else {
		disk_ = DiskStore::create(folder, joined_, settings_);
		store_ = disk_;
	}
}

namespace {

// The generators in a checkpoint, if they are permutations of n vertices.
std::vector<Permutation> checked(const std::vector<Permutation>& generators, int n) {
	for (Permutation a : generators) {
		std::sort(a.begin(), a.end());
		Permutation identity(static_cast<std::size_t>(n));
		std::iota(identity.begin(), identity.end(), 0);
		if (a != identity) {
			throw FormatError("the checkpoint is damaged: it has automorphisms that "
			                  "do not fit their pattern");
		}
	}
	return generators;
}

Checkpoint checkpoint_of(Run& run) {
	const SavedCheckpoint& saved = *run.checkpoint();
	Checkpoint at;
	at.uncompressed = run.uncompressed();
	at.sizes = run.sizes();
	at.next_id = saved.next_id;
	for (const MinedPattern& p : run.top()) {
		const auto smallest = saved.smallest.find(p.id);
		if (smallest == saved.smallest.end()) {
			throw FormatError("the checkpoint is damaged: it has no smallest instance "
			                  "of pattern " +
			                  std::to_string(p.id));
		}
		at.best.push_back({run.with_instances(p), smallest->second});
	}
	const std::size_t count = at.sizes.empty() ? 0 : at.sizes.back().patterns;
	if (count > run.size()) {
		throw FormatError("the checkpoint is damaged: it counts more patterns than "
		                  "there are");
	}
	for (const MinedPattern& p : run.patterns(run.size() - count, count)) {
		if (saved.beam && saved.beam->count(p.id) == 0) {
			continue;
		}
		Known known{p.id, p.graph, std::nullopt};
		const auto found = saved.generators.find(p.id);
		if (found != saved.generators.end()) {
			known.generators = checked(found->second, p.graph->num_vertices());
		}
		at.last.push_back(std::move(known));
	}
	if (run.settings().extension_graph) {
		for (MinedPattern& p : run.patterns()) {
			at.patterns.push_back(run.with_instances(std::move(p)));
		}
		at.links = run.links();
	}
	return at;
}

} // namespace

Miner::Miner(Run& run, const Settings& settings, Hooks hooks)
    : Miner(*run.dataset(), settings, std::move(hooks), nullptr,
	        one_at_a_time(settings.search) ? Checkpoint{} : checkpoint_of(run)) {
	if (ordered_) {
		auto [store, state] = SpillingStore::resume(run, settings_);
		spilling_ = store;
		store_ = std::move(store);
		if (!state.sizes.empty()) {
			go_on(std::move(state));
		}
	} else {
		disk_ = DiskStore::resume(run, settings_);
		store_ = disk_;
	}
}

void Miner::step() {
	if (finished()) {
		throw MiningError("the search is finished");
	}
	if (ordered_) {
		step_ordered();
		if (spilling_ && spilling_->due()) {
			save_state();
		}
		return;
	}
	const Busy busy(busy_);
	const std::size_t to_extend = at_.last.size();
	try {
		search_next();
	} catch (const detail::StoppedWithin&) {
		store_->abandon();
		return;
	} catch (...) {
		store_->abandon();
		throw;
	}
	report(Event::size, size(), at_.sizes.back().patterns, to_extend, to_extend);
}

void Miner::report(Event event, int size, std::size_t found, std::size_t extended,
                   std::size_t to_extend, const MinedPattern* pattern) {
	if (hooks_.watch) {
		const std::chrono::duration<double> time =
		    std::chrono::steady_clock::now() - started_;
		hooks_.watch(Status(event, size, pattern, found, extended, to_extend,
		                    time.count(), *this));
	}
}

// The same for a step that is not finished.
void Miner::report_within(const NewLevel& level, Event event, int size,
                          const MinedPattern* pattern) {
	std::size_t found = level.known.size();
	if (ordered_) {
		if (size <= this->size()) {
			found += at_.sizes[static_cast<std::size_t>(size)].patterns;
		}
		const std::size_t extended = ordered_->extended;
		report(event, size, found, extended, extended + ordered_->waiting->size(),
		       pattern);
	} else {
		report(event, size, found, level.extended, at_.last.size(), pattern);
	}
	if (!stopped_.empty()) {
		throw detail::StoppedWithin();
	}
}

void Miner::stop(const std::string& reason) {
	// The reason is one line of a results folder's run.txt.
	stopped_ = itgm::detail::join(itgm::detail::split_ws(reason), " ");
	if (stopped_.empty()) {
		stopped_ = "it was stopped";
	}
}

void Miner::search_next() {
	if (settings_.search == SearchBy::branch_and_bound && !bound_) {
		begin_bound();
	}
	const int size = this->size() + 1;
	NewLevel level;
	Built built{make_check(settings_.duplicates), {}, {}};
	store_->start(size);
	add_initial(level, size, built);
	if (size == 0 && initial_.empty()) {
		for (const Found& x : extender_.single_vertices()) {
			add(level, size, x.graph, x.instances, edge_generators(*x.graph));
		}
	}
	extend(level, size, built);
	if (size == 1 && initial_.empty()) {
		for (const Found& x : extender_.single_edges()) {
			add(level, size, x.graph, x.instances, edge_generators(*x.graph));
		}
	}
	std::vector<Ranked> best = rank(level);
	const std::vector<bool> extended = to_extend(level);
	std::vector<Known> last;
	std::vector<int> left; // the others
	for (std::size_t i = 0; i < level.known.size(); ++i) {
		if (extended[i]) {
			last.push_back(std::move(level.known[i]));
		} else {
			left.push_back(level.known[i].id);
		}
	}

	// Everything that can fail comes before the first change of the search's state.
	std::vector<MinedPattern> patterns;
	SizeCount count;
	patterns.reserve(level.ranked.size());
	for (Ranked& x : level.ranked) {
		++count.patterns;
		count.instances += x.pattern.num_instances;
		patterns.push_back(std::move(x.pattern));
	}
	const std::vector<Link> links(level.links.begin(), level.links.end());
	std::vector<SizeCount> sizes = at_.sizes;
	sizes.push_back(count);
	const int next_id = at_.next_id + static_cast<int>(patterns.size());
	if (settings_.extension_graph) {
		at_.patterns.reserve(at_.patterns.size() + patterns.size());
		at_.links.reserve(at_.links.size() + links.size());
	}
	Level done{size, patterns, links, {}, next_id, at_.uncompressed, sizes, {}};
	for (const Known& x : last) {
		if (x.generators) {
			done.generators.emplace(x.id, &*x.generators);
		}
	}
	if (settings_.beam_width) {
		done.beam.emplace();
		for (const Known& x : last) {
			done.beam->push_back(x.id);
		}
	}
	for (const Ranked& x : best) {
		done.top.emplace_back(x.pattern.id, &x.smallest);
	}
	store_->commit(done);
	for (const int id : left) {
		store_->drop(id);
	}

	if (settings_.extension_graph) {
		std::move(patterns.begin(), patterns.end(), std::back_inserter(at_.patterns));
		at_.links.insert(at_.links.end(), links.begin(), links.end());
	}
	at_.sizes = std::move(sizes);
	at_.next_id = next_id;
	at_.last = std::move(last);
	at_.best = std::move(best);
	initial_.forget(size);
}

void Miner::add_initial(NewLevel& level, int size, Built& built) {
	for (const Found& x : initial_.of_size(extender_, size)) {
		const Key key =
		    extender_.key(*x.graph, x.instances->vertices(0), x.instances->edges(0));
		if (built.before.count(key) == 0) {
			built.before[key] = add(level, size, x.graph, x.instances, std::nullopt);
		}
	}
}

// Adds every extension of the patterns of the last size.
void Miner::extend(NewLevel& level, int size, Built& built) {
	for (Known& known : at_.last) {
		extend_one(level, size, known, built);
		store_->drop(known.id);
		++level.extended;
		report_within(level, Event::extended, size);
	}
}

// Adds every extension of one pattern. built has the patterns of their size that were
// built before.
void Miner::extend_one(NewLevel& level, int size, Known& known, Built& built) {
	const std::unique_ptr<DuplicateCheck>& check = built.check;
	std::vector<std::optional<int>>& ids = built.ids;
	const bool lookup = settings_.automorphisms == Automorphisms::lookup;
	const bool links =
	    settings_.extension_graph || (ordered_ && ordered_->waiting->needs_children());
	const InstanceListPtr instances = store_->load(known.id, known.graph);
	const int p = known.graph->num_vertices();
	const auto q = static_cast<int>(known.graph->num_edges());
	if (bound_ && q != 0) {
		std::vector<int> rows;
		for (std::size_t i = 0; i < instances->size(); ++i) {
			const int* vertices = instances->vertices(i);
			rows.insert(rows.end(), vertices, vertices + p);
		}
		if (!bound_->allows(p, q, rows, true)) {
			return;
		}
	}
	if (!known.generators) {
		known.generators = canonical_generators(*known.graph);
	}
	const Parent parent(extender_, known.graph, instances, *known.generators);
	check->start(parent);
	extender_.extensions(parent, [&](const Extension& extension) {
		itgm::detail::poll_interrupt();
		if (bound_) {
			const auto added = static_cast<int>(extension.place().num_new());
			if (!bound_->allows(p + added, q + 1, extension.vertices())) {
				return;
			}
		}
		std::optional<int> i = check->find(extension);
		if (!i) {
			const InstanceListPtr found = extension.collect();
			i = check->add(extension, *found);
			if (static_cast<std::size_t>(*i) == ids.size() && !built.before.empty()) {
				const auto before = built.before.find(extender_.key(
				    *extension.graph(), found->vertices(0), found->edges(0)));
				if (before != built.before.end()) {
					ids.emplace_back(before->second);
				}
			}
			if (static_cast<std::size_t>(*i) == ids.size()) {
				const auto id =
				    add(level, size, extension.graph(), found, std::nullopt);
				ids.push_back(id);
				if (lookup && id) {
					level.known.back().generators = extension.lookup_generators(*found);
				}
			}
		}
		const auto& id = ids[static_cast<std::size_t>(*i)];
		if (links && id) {
			level.links.emplace(known.id, *id);
		}
	});
}

// Scores and keeps a new pattern. Returns its ID, or nothing if it has too few
// instances or graphs, or the filter prunes it.
std::optional<int> Miner::add(NewLevel& level, int size,
                              const std::shared_ptr<const Graph>& graph,
                              const InstanceListPtr& instances,
                              std::optional<std::vector<Permutation>> generators) {
	const std::size_t num_graphs = scorer_->num_graphs(*instances);
	if (num_graphs < static_cast<std::size_t>(settings_.min_graphs)) {
		return std::nullopt;
	}
	if (!scorer_->has_disjoint(*graph, *instances,
	                           static_cast<std::size_t>(settings_.min_instances))) {
		return std::nullopt;
	}
	const Candidate candidate(scorer_, graph, size, instances);
	const Verdict verdict = hooks_.filter ? hooks_.filter(candidate) : Verdict::keep;
	if (verdict == Verdict::prune) {
		return std::nullopt;
	}
	const int id = at_.next_id + static_cast<int>(level.known.size());
	store_->save(id, graph, instances);
	level.known.push_back({id, graph, std::move(generators)});
	MinedPattern pattern;
	pattern.id = id;
	pattern.graph = graph;
	pattern.size = size;
	pattern.pattern_length = candidate.pattern_length();
	pattern.data_length = candidate.data_length();
	pattern.uncompressed = candidate.uncompressed();
	pattern.num_instances = instances->size();
	pattern.optimal = candidate.optimal();
	pattern.instances = candidate.instances();
	pattern.importance = importance(candidate);
	pattern.hidden = verdict == Verdict::hide;
	pattern.num_graphs = num_graphs;
	level.ranked.push_back(
	    {std::move(pattern),
		 extender_.key(*graph, instances->vertices(0), instances->edges(0))});
	if (bound_) {
		lower_threshold(level.ranked.back().pattern.mdl());
	}
	report_within(level, Event::pattern, size, &level.ranked.back().pattern);
	return id;
}

void Miner::begin_bound() {
	Settings with_beam = settings_;
	with_beam.search = SearchBy::beam;
	// Exact selection can take too long for patterns that the beam search meets.
	with_beam.selection = selection_of(settings_);
	if (with_beam.selection == SelectBy::exact) {
		with_beam.selection = SelectBy::auto_;
	}
	Miner beam(*joined_->dataset(), with_beam);
	while (beam.size() < *settings_.max_size && !beam.finished()) {
		beam.step();
	}
	auto bound =
	    std::make_unique<Bound>(*data_, *settings_.max_size, settings_.graph_type,
		                        settings_.config, settings_.theoretical);
	const std::vector<Ranked>& best = beam.at_.best;
	// Only patterns that save bits are among the best.
	bound->set_threshold(best.size() == static_cast<std::size_t>(settings_.top_k)
	                         ? best.back().pattern.mdl()
							 : at_.uncompressed);
	bound_ = std::move(bound);
}

// Lowers the threshold if a new score is among the best so far.
void Miner::lower_threshold(double score) {
	const auto top_k = static_cast<std::size_t>(settings_.top_k);
	found_scores_.insert(
	    std::upper_bound(found_scores_.begin(), found_scores_.end(), score), score);
	if (found_scores_.size() > top_k) {
		found_scores_.pop_back();
	}
	if (found_scores_.size() == top_k) {
		bound_->set_threshold(std::min(bound_->threshold(), found_scores_.back()));
	}
}

std::optional<double> Miner::importance(const Candidate& candidate) const {
	if (!hooks_.importance) {
		return std::nullopt;
	}
	const double value = hooks_.importance(candidate);
	if (std::isnan(value)) {
		throw MiningError("the importance function must return a number, got nan");
	}
	return value;
}

// The top k with the patterns of a new size, whose instances are still in the store.
// The best of them are scored again if the selection has two stages.
std::vector<Ranked> Miner::rank(NewLevel& level) {
	if (scorer_->two_stage()) {
		const int most = std::max(settings_.rescore.value(), settings_.top_k);
		std::vector<std::size_t> order =
		    ranking(level.ranked, [](const MinedPattern& p) { return !p.hidden; });
		order.resize(std::min(order.size(), static_cast<std::size_t>(most)));
		for (std::size_t i : order) {
			level.ranked[i] = again(level.ranked[i]);
		}
	}
	std::vector<Ranked> running = at_.best;
	for (const Ranked& x : level.ranked) {
		if (worthy(x)) {
			running.push_back(x);
		}
	}
	return detail::best_of(running, static_cast<std::size_t>(settings_.top_k));
}

// A pattern scored in the second stage. Its instances must be in the store.
Ranked Miner::again(const Ranked& x) const {
	Ranked out = x;
	MinedPattern& p = out.pattern;
	const InstanceListPtr instances = store_->load(p.id, p.graph);
	const Candidate candidate(
	    scorer_, p.graph, p.size, instances,
	    scorer_->select(*p.graph, *instances, compression::Method::auto_));
	p.data_length = candidate.data_length();
	p.instances = candidate.instances();
	p.optimal = candidate.optimal();
	p.importance = importance(candidate);
	return out;
}

// Whether a pattern may be among the best.
bool Miner::worthy(const Ranked& x) const {
	return !x.pattern.hidden && (hooks_.importance || x.pattern.bits_saved() > 0);
}

// Which patterns of a new size the next one is built from: all of them, or in a beam
// search, the best ones. Hidden patterns are ranked too.
std::vector<bool> Miner::to_extend(const NewLevel& level) const {
	const std::size_t count = level.known.size();
	const auto width = static_cast<std::size_t>(settings_.beam_width.value_or(0));
	if (!settings_.beam_width || count <= width) {
		return std::vector<bool>(count, true);
	}
	// Both lists of a new size have the same patterns in the same order.
	const auto order = ranking(level.ranked, [](const MinedPattern&) { return true; });
	std::vector<bool> out(count, false);
	for (std::size_t i = 0; i < width; ++i) {
		out[order[i]] = true;
	}
	return out;
}

std::vector<NextCount> Miner::next_counts() {
	const Busy busy(busy_);
	std::vector<NextCount> out;
	if (ordered_) {
		if (size() >= 0) {
			out.push_back({0, 0, ordered_->held});
		}
		if (ordered_->starting && !initial_.empty()) {
			for (int size = 0; size <= initial_.largest(); ++size) {
				count_initial(size, out);
			}
		} else if (ordered_->starting) {
			std::uint64_t count = extender_.count_vertices();
			if (settings_.max_size != 0) {
				count += extender_.count_edges();
			}
			out.push_back({0, 0, count});
		} else if (ordered_->waiting->size() != 0) {
			out.push_back(next_count(ordered_->waiting->next().known));
		}
		return out;
	}
	if (!initial_.empty()) {
		count_initial(size() + 1, out);
	} else if (size() < 0) {
		out.push_back({0, 0, extender_.count_vertices()});
	} else if (size() == 0) {
		out.push_back({0, 0, extender_.count_edges()});
	}
	for (const Known& known : at_.last) {
		itgm::detail::poll_interrupt();
		out.push_back(next_count(known));
	}
	return out;
}

// The instances of each initial pattern of a size.
void Miner::count_initial(int size, std::vector<NextCount>& out) {
	for (const Found& x : initial_.of_size(extender_, size)) {
		out.push_back({x.graph->num_vertices(), static_cast<int>(x.graph->num_edges()),
		               x.instances->size()});
	}
}

NextCount Miner::next_count(const Known& known) const {
	const InstanceListPtr instances = store_->load(known.id, known.graph);
	return {known.graph->num_vertices(), static_cast<int>(known.graph->edges().size()),
	        extender_.count(*known.graph, *instances)};
}

std::uint64_t Miner::count_next() {
	std::uint64_t total = 0;
	for (const NextCount& x : next_counts()) {
		total += x.instances;
	}
	return total;
}

bool Miner::next_fits() {
	if (!disk_ && !spilling_) {
		return count_next() <= max_instances;
	}
	// An instance takes a number for each vertex, and in the worst case, one for each
	// edge.
	std::size_t most = 1;
	for (const Edge& e : data_->edges()) {
		most = std::max(most, edge_ends(e).size());
	}
	const bool parallel = data_->minimal_type().multi;
	std::uint64_t numbers = 0;
	std::vector<NextCount> counts = next_counts();
	if (spilling_ && size() >= 0) {
		counts.erase(counts.begin()); // the others are in the store already
	}
	for (const NextCount& x : counts) {
		const std::size_t vertices =
		    static_cast<std::size_t>(x.num_vertices) + most - 1;
		const std::size_t edges =
		    parallel ? static_cast<std::size_t>(x.num_edges) + 1 : 0;
		numbers += x.instances * (std::max(vertices, most) + edges);
	}
	return disk_ ? disk_->fits(numbers) : spilled_fits(numbers);
}

bool Miner::exhausted() const {
	if (ordered_) {
		return !ordered_->starting && ordered_->waiting->size() == 0;
	}
	const int first = initial_.empty() ? 1 : initial_.largest();
	return size() >= first && at_.last.empty();
}

bool Miner::complete() const {
	return exhausted() && !(ordered_ && ordered_->skipped != 0);
}

std::vector<MinedPattern> Miner::best() const {
	std::vector<Ranked> running;
	if (ordered_) {
		for (const auto& item : ordered_->shortlists) {
			for (const Ranked* x : item.second.all()) {
				if (worthy(*x)) {
					running.push_back(*x);
				}
			}
		}
		running = detail::best_of(running, static_cast<std::size_t>(settings_.top_k));
	}
	std::vector<MinedPattern> out;
	for (const Ranked& x : ordered_ ? running : at_.best) {
		out.push_back(x.pattern);
	}
	return out;
}

ExtensionGraph Miner::extension_graph() const {
	ExtensionGraph out{at_.patterns, at_.links};
	if (ordered_ && settings_.extension_graph) {
		out.links.assign(ordered_->links.begin(), ordered_->links.end());
		for (const auto& item : ordered_->shortlists) {
			for (const Ranked* x : item.second.second()) {
				out.patterns[static_cast<std::size_t>(x->pattern.id)] = x->pattern;
			}
		}
	}
	return out;
}

MiningResult Miner::result(std::optional<bool> complete,
                           const std::string& reason) const {
	MiningResult out;
	out.patterns = best();
	out.uncompressed = at_.uncompressed;
	out.largest_size = size();
	out.complete = complete.value_or(this->complete());
	out.stopped = reason.empty() ? stopped_ : reason;
	out.sizes = at_.sizes;
	if (settings_.extension_graph) {
		out.extension_graph = extension_graph();
	}
	const auto* memory = dynamic_cast<const MemoryStore*>(store_.get());
	if (settings_.save_instances == SaveInstances::all && memory != nullptr) {
		for (const MinedPattern& p :
		     out.extension_graph ? out.extension_graph->patterns : out.patterns) {
			out.instances.emplace(p.id, memory->get(p.id));
		}
	}
	auto origin = std::make_shared<Origin>(Origin{joined_, settings_, std::nullopt});
	if (const auto* store = dynamic_cast<const FolderStore*>(store_.get())) {
		origin->folder = store->folder();
	}
	out.origin = std::move(origin);
	return out;
}

namespace {

Progress progress_of(const MiningResult& result) {
	Progress out{result.uncompressed, result.sizes, {}};
	for (const MinedPattern& p : result.patterns) {
		out.top.push_back(p.id);
	}
	return out;
}

} // namespace

void Miner::stop_store(const std::string& reason) {
	disk_->stop(reason, progress_of(result()));
}

MiningResult Miner::finish(std::optional<bool> complete, const std::string& reason) {
	MiningResult out = result(complete, reason);
	if (spilling_) {
		finish_spilling(out);
		return out;
	}
	if (!disk_) {
		return out;
	}
	if (!out.complete) {
		stop_store(out.stopped);
		return out;
	}
	try {
		if (out.extension_graph) {
			out.warnings = disk_->finish(out.stopped, progress_of(out),
			                             out.extension_graph->patterns,
			                             &out.extension_graph->links);
		} else {
			std::vector<MinedPattern> patterns = out.patterns;
			detail::sort_by_id(patterns);
			out.warnings =
			    disk_->finish(out.stopped, progress_of(out), patterns, nullptr);
		}
	} catch (const DiskError& e) {
		const std::string why = std::string(e.what()) + " while writing the results";
		stop_store(why);
		throw DiskError(why + "; the run can be resumed with a larger max_disk");
	}
	return out;
}

// Searches as far as the settings say.
MiningResult Miner::run() {
	if (ordered_) {
		return search_ordered();
	}
	try {
		return search();
	} catch (const std::bad_alloc&) {
		const std::string why = "out of memory while searching patterns of size " +
		                        std::to_string(size() + 1);
		if (!disk_) {
			throw MiningError(why + "; use a max_size of at most " +
			                  std::to_string(std::max(size(), 0)));
		}
		stop_store(why);
		throw MiningError(why + "; the smaller sizes are saved");
	}
}

MiningResult Miner::search() {
	const std::optional<int> max_size = settings_.max_size;
	const auto next = [&] { return "size " + std::to_string(size() + 1); };
	std::string why;
	try {
		while (!finished() && size() != max_size) {
			if (!max_size && !next_fits()) {
				why = disk_
				          ? "the instances of " + next() + " may not fit in max_disk"
				          : next() + " may have more than " +
				                itgm::detail::with_commas(max_instances) + " instances";
				break;
			}
			step();
			if (!stopped_.empty() && !exhausted() && size() != max_size) {
				why = stopped_;
				break;
			}
		}
	} catch (const DiskError& e) {
		why = std::string(e.what()) + " while searching " + next();
		if (max_size) {
			stop_store(why);
			throw DiskError(why + "; the smaller sizes are saved, and the run can be "
			                      "resumed with a larger max_disk");
		}
	}
	if (!why.empty()) {
		return finish(false, why);
	}
	return finish_complete();
}

// Ends a search that did everything it was asked for.
MiningResult Miner::finish_complete() {
	if ((size() >= 1 || !initial_.empty()) && at_.sizes.back().patterns == 0) {
		std::string which = "no larger pattern";
		if (!initial_.empty() && at_.next_id == 0) {
			which = "no initial pattern";
		} else if (!result(true).exhaustive()) {
			which = "no pattern grown from the beam";
		} else if (settings_.search == SearchBy::branch_and_bound) {
			return finish(true, "no larger pattern can be among the best");
		}
		return finish(true, which + " has enough instances" +
		                        (settings_.filter ? " and passes the filter" : ""));
	}
	return finish(true, "it reached max_size " + std::to_string(*settings_.max_size));
}

MiningResult mine(Dataset data, const Settings& settings, Hooks hooks,
                  const std::filesystem::path& folder) {
	if (folder.empty()) {
		return Miner(std::move(data), settings, std::move(hooks)).run();
	}
	return Miner(std::move(data), settings, std::move(hooks), folder).run();
}

MiningResult resume(const std::filesystem::path& folder, std::optional<int> max_size,
                    std::optional<std::uint64_t> max_disk, Hooks hooks,
                    std::optional<int> max_patterns) {
	std::optional<Run> run = open_stopped(folder);
	if (!run) {
		return Run(folder).result();
	}
	Settings settings = run->settings();
	const auto same = [](const std::string& name, bool had, bool given) {
		if (had && !given) {
			throw MiningError("the search has a function for " + name +
			                  ", which the folder cannot hold; give it again, as "
			                  "resume(folder, " +
			                  name + "=...)");
		}
		if (given && !had) {
			throw MiningError("the search was started without " + name +
			                  ", so it cannot be resumed with it");
		}
	};
	same("importance", settings.importance, static_cast<bool>(hooks.importance));
	same("filter", settings.filter, static_cast<bool>(hooks.filter));
	if (max_patterns) {
		settings.max_patterns = max_patterns;
		settings.check();
	}
	if (one_at_a_time(settings.search) && max_size && max_size != settings.max_size) {
		throw MiningError("a " + std::string(search_name(settings.search)) +
		                  " search cannot be resumed with another max_size");
	}
	if (max_size) {
		const int done = static_cast<int>(run->sizes().size()) - 1;
		settings.max_size = max_size;
		settings.check();
		if (*max_size < done) {
			throw MiningError(
			    "the run has already searched size " + std::to_string(done) +
			    "; max_size must be at least that, got " + std::to_string(*max_size));
		}
	}
	if (max_disk) {
		settings.max_disk = max_disk;
	}
	return Miner(*run, settings, std::move(hooks)).run();
}

} // namespace itgm::mining
