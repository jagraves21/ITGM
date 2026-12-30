// Searches that extend one pattern at a time: depth-first, best-first and random.
//
// The search keeps the patterns that are still to be extended, and detail/waiting.hpp
// says which one is next. itgm.mining.ordered in Python explains why it finds what a
// breadth-first search does.
#include <algorithm>
#include <new>
#include <utility>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/mining/detail/search.hpp"
#include "itgm/mining/miner.hpp"
#include "itgm/mining/spilling.hpp"

namespace itgm::mining {

namespace detail {

std::optional<int> Shortlist::add(const Ranked& x,
                                  const std::function<Ranked(const Ranked&)>& again) {
	Item item{Rank(x), x, std::nullopt};
	const auto at =
	    std::upper_bound(items_.begin(), items_.end(), item,
		                 [](const Item& a, const Item& b) { return a.rank < b.rank; });
	if (static_cast<std::size_t>(at - items_.begin()) < again_) {
		item.second = again(x);
	}
	items_.insert(at, std::move(item));
	ids_.insert(x.pattern.id);
	if (items_.size() <= room_) {
		return std::nullopt;
	}
	const int out = items_.back().first.pattern.id;
	items_.pop_back();
	ids_.erase(out);
	return out;
}

void Shortlist::put(Ranked first, std::optional<Ranked> second) {
	ids_.insert(first.pattern.id);
	items_.push_back({Rank(first), std::move(first), std::move(second)});
}

std::vector<SearchState::Scored> Shortlist::both() const {
	std::vector<SearchState::Scored> out;
	for (const Item& x : items_) {
		out.push_back({x.first.pattern, std::nullopt});
		if (x.second) {
			out.back().second = x.second->pattern;
		}
	}
	return out;
}

std::vector<const Ranked*> Shortlist::second() const {
	std::vector<const Ranked*> out;
	for (std::size_t i = 0; i < std::min(again_, items_.size()); ++i) {
		// It was among the first ones since it was added.
		out.push_back(&*items_[i].second);
	}
	return out;
}

std::vector<const Ranked*> Shortlist::all() const {
	std::vector<const Ranked*> out = second();
	for (std::size_t i = out.size(); i < items_.size(); ++i) {
		out.push_back(&items_[i].first);
	}
	return out;
}

} // namespace detail

namespace {

const std::string failed_before = "the search failed before, so it cannot go on";

} // namespace

void Miner::step_ordered() {
	const Busy busy(busy_);
	if (ordered_->failed) {
		throw MiningError(failed_before);
	}
	ordered_->failed = true;
	try {
		if (ordered_->starting) {
			find_first();
		} else {
			extend_next();
		}
	} catch (const detail::StoppedWithin&) { // what was found is kept
	}
	ordered_->failed = false;
}

Miner::Built& Miner::built_of(int size) {
	Built& built = ordered_->built[size];
	if (!built.check) {
		built.check = make_check(settings_.duplicates);
	}
	return built;
}

detail::Shortlist& Miner::shortlist_of(int size) {
	const auto top_k = static_cast<std::size_t>(settings_.top_k);
	std::size_t second = 0;
	if (scorer_->two_stage()) {
		second = std::max(static_cast<std::size_t>(settings_.rescore.value()), top_k);
	}
	return ordered_->shortlists.try_emplace(size, second, top_k).first->second;
}

SearchState Miner::state() const {
	if (!ordered_ || !store_->saves_state()) {
		throw MiningError("the search does not keep what it needs to go on later");
	}
	if (busy_) {
		throw MiningError("the search is busy: a step has not returned yet");
	}
	const Ordered& o = *ordered_;
	if (o.failed) {
		throw MiningError(failed_before);
	}
	SearchState out;
	out.uncompressed = at_.uncompressed;
	out.sizes = at_.sizes;
	out.found = o.found;
	for (const detail::Item* x : o.waiting->items()) {
		out.waiting.push_back(x->known);
	}
	for (const auto& item : o.shortlists) {
		out.best.push_back(item.second.both());
	}
	out.extended = o.extended;
	out.skipped = o.skipped;
	out.starting = o.starting;
	out.walks = o.waiting->walks();
	out.patterns = at_.patterns;
	out.links.assign(o.links.begin(), o.links.end());
	return out;
}

void Miner::go_on(SearchState start) {
	auto scorer = std::make_shared<Scorer>(*scorer_);
	scorer->set_uncompressed(start.uncompressed);
	scorer_ = std::move(scorer);
	Ordered& o = *ordered_;
	at_.uncompressed = start.uncompressed;
	at_.sizes = std::move(start.sizes);
	at_.next_id = static_cast<int>(start.found.size());
	at_.patterns = std::move(start.patterns);
	o.links.insert(start.links.begin(), start.links.end());
	o.extended = start.extended;
	o.skipped = start.skipped;
	o.starting = start.starting;
	o.found = std::move(start.found);
	std::vector<detail::Item> items;
	for (Known& known : start.waiting) {
		const FoundPattern& x = o.found.at(static_cast<std::size_t>(known.id));
		o.ids.insert(known.id);
		o.held += x.num_instances;
		items.push_back({detail::Rank(x), std::move(known), x.size, x.num_instances});
	}
	o.waiting->restore(std::move(items), o.found, start.walks);
	for (std::size_t id = 0; id < o.found.size(); ++id) {
		const FoundPattern& x = o.found[id];
		built_of(x.size).before[x.smallest] = static_cast<int>(id);
	}
	for (std::size_t size = 0; size < start.best.size(); ++size) {
		detail::Shortlist& shortlist = shortlist_of(static_cast<int>(size));
		for (auto& [first, second] : start.best[size]) {
			const auto& smallest =
			    o.found.at(static_cast<std::size_t>(first.id)).smallest;
			std::optional<Ranked> again;
			if (second) {
				again = Ranked{std::move(*second), smallest};
			}
			shortlist.put({std::move(first), smallest}, std::move(again));
		}
	}
}

// Finds the single vertices and edges, or the initial patterns. If the search was
// stopped while it did that and then resumed, finds the rest of them.
void Miner::find_first() {
	int last = settings_.max_size == 0 ? 0 : 1;
	if (!initial_.empty()) {
		last = initial_.largest();
	}
	for (int size = 0; size <= last; ++size) {
		find_first(size);
	}
	ordered_->starting = false;
}

// The same for one size.
void Miner::find_first(int size) {
	NewLevel level;
	Built& built = built_of(size);
	try {
		add_initial(level, size, built);
		initial_.forget(size);
		std::vector<Found> single;
		if (initial_.empty()) {
			single = size == 0 ? extender_.single_vertices() : extender_.single_edges();
		}
		for (const Found& x : single) {
			if (built.before.count(extender_.key(*x.graph, x.instances->vertices(0),
			                                     x.instances->edges(0))) != 0) {
				continue;
			}
			add(level, size, x.graph, x.instances, edge_generators(*x.graph));
		}
	} catch (const detail::StoppedWithin&) {
		keep(level, size);
		throw;
	}
	keep(level, size);
}

void Miner::extend_next() {
	detail::Item& x = ordered_->waiting->next();
	const int size = x.size + 1;
	Built& built = built_of(size);
	NewLevel level;
	try {
		extend_one(level, size, x.known, built);
	} catch (const detail::StoppedWithin&) {
		keep(level, size);
		throw;
	}
	const int parent = take();
	keep(level, size, parent);
	++ordered_->extended;
	report_within(NewLevel{}, Event::extended, size);
}

// Adds the patterns of a step to the search. parent is the pattern that was extended,
// if the step was finished.
void Miner::keep(NewLevel& level, int size, std::optional<int> parent) {
	Ordered& o = *ordered_;
	const auto at = static_cast<std::size_t>(size);
	if (at_.sizes.size() == at) {
		at_.sizes.emplace_back();
	}
	for (const Ranked& x : level.ranked) {
		++at_.sizes[at].patterns;
		at_.sizes[at].instances += x.pattern.num_instances;
	}
	at_.next_id += static_cast<int>(level.ranked.size());
	if (settings_.extension_graph) {
		for (const Ranked& x : level.ranked) {
			at_.patterns.push_back(x.pattern);
		}
		o.links.insert(level.links.begin(), level.links.end());
	}
	if (store_->saves_state()) {
		for (const Ranked& x : level.ranked) {
			const MinedPattern& p = x.pattern;
			o.found.push_back({size, p.num_instances, p.mdl(), p.importance, x.smallest,
			                   p.num_graphs});
		}
	}
	wait(level, size, parent);
	detail::Shortlist& shortlist = shortlist_of(size);
	for (const Ranked& x : level.ranked) {
		if (!x.pattern.hidden) {
			const auto out =
			    shortlist.add(x, [&](const Ranked& y) { return again(y); });
			if (out) {
				release(*out, size);
			}
		}
		release(x.pattern.id, size);
	}
}

// Adds the patterns of a step to those that wait to be extended.
void Miner::wait(NewLevel& level, int size, std::optional<int> parent) {
	Ordered& o = *ordered_;
	std::vector<detail::Item> items;
	if (size != settings_.max_size) {
		for (std::size_t i = 0; i < level.ranked.size(); ++i) {
			const Ranked& x = level.ranked[i];
			items.push_back({detail::Rank(x), std::move(level.known[i]), size,
			                 x.pattern.num_instances});
		}
	}
	std::sort(items.begin(), items.end());
	std::set<int> children;
	for (const detail::Item& x : items) {
		o.ids.insert(x.known.id);
		o.held += x.num_instances;
		if (!parent) {
			children.insert(x.known.id);
		}
	}
	if (parent) {
		for (const Link& x : level.links) {
			children.insert(x.second);
		}
	}
	o.waiting->add(std::move(items), parent, children);
}

// Takes the next pattern off the waiting ones, and returns its ID.
int Miner::take() {
	Ordered& o = *ordered_;
	const detail::Item x = o.waiting->take();
	const int id = x.known.id;
	o.ids.erase(id);
	o.held -= x.num_instances;
	release(id, x.size);
	return id;
}

// Lets go of a pattern's instances if nothing needs them any more.
void Miner::release(int id, int size) {
	const Ordered& o = *ordered_;
	const bool wanted =
	    settings_.save_instances == SaveInstances::all &&
	    (settings_.extension_graph || o.shortlists.at(size).contains(id));
	if (!wanted && o.ids.count(id) == 0) {
		store_->discard(id);
	}
}

void Miner::skip() {
	if (!ordered_) {
		throw MiningError("a " + std::string(search_name(settings_.search)) +
		                  " search cannot skip a pattern");
	}
	if (finished() || size() < 0) {
		throw MiningError("there is no pattern to skip");
	}
	const Busy busy(busy_);
	ordered_->waiting->left_out(take());
	++ordered_->skipped;
}

// Extends one pattern after another. Returns why that ended before a watch function
// stopped it or nothing was left, or an empty text.
std::string Miner::extend_all() {
	const std::optional<int> most = settings_.max_patterns;
	while (!finished()) {
		if (most && at_.next_id >= *most) {
			return "it reached max_patterns " + std::to_string(*most);
		}
		if (settings_.max_size || next_fits()) {
			step();
		} else if (spilling_) {
			return "the instances of the next patterns may not fit in max_disk";
		} else if (size() < 0 && !initial_.empty()) {
			return "the initial patterns have more than " +
			       itgm::detail::with_commas(max_instances) + " instances";
		} else if (size() < 0) {
			return "the data has more than " +
			       itgm::detail::with_commas(max_instances) + " vertices and edges";
		} else {
			skip();
		}
	}
	return "";
}

MiningResult Miner::search_ordered() {
	const auto failed = [&](const std::string& what) {
		return what + " after finding " +
		       itgm::detail::with_commas(static_cast<std::uint64_t>(at_.next_id)) +
		       " patterns";
	};
	const std::string from = " from the last time that it was saved";
	std::string why;
	try {
		why = extend_all();
	} catch (const std::bad_alloc&) {
		why = failed("out of memory");
		if (!spilling_) {
			throw MiningError(why + "; use a smaller max_size or max_patterns");
		}
		stop_spilling(why, true);
		throw MiningError(why + "; the run can be resumed" + from);
	} catch (const DiskError& e) {
		why = failed(e.what());
		stop_spilling(why, true);
		throw DiskError(why + "; the run can be resumed with a larger max_disk" + from);
	}
	if (!why.empty() || !exhausted()) {
		return finish(false, why);
	}
	if (const std::size_t left_out = ordered_->skipped; left_out != 0) {
		return finish(false, itgm::detail::with_commas(left_out) +
		                         (left_out == 1 ? " pattern was" : " patterns were") +
		                         " not extended, to keep at most " +
		                         itgm::detail::with_commas(max_instances) +
		                         " instances in memory");
	}
	return finish_complete();
}

// -- with a results folder ----------------------------------------------------------

// Whether there is room for this many more instance numbers. Makes some if needed.
bool Miner::spilled_fits(std::uint64_t numbers) {
	const auto found = static_cast<std::uint64_t>(at_.next_id);
	if (!spilling_->fits(numbers, found) && spilling_->garbage()) {
		save_state();
	}
	return spilling_->fits(numbers, found);
}

// Brings the folder up to date.
void Miner::save_state(const std::optional<std::string>& reason) {
	const auto began = SpillingStore::Clock::now();
	const SearchState now = state();
	Progress progress{at_.uncompressed, at_.sizes, {}};
	std::vector<MinedPattern> patterns = best();
	for (const MinedPattern& p : patterns) {
		progress.top.push_back(p.id);
	}
	if (settings_.extension_graph) {
		const ExtensionGraph graph = extension_graph();
		spilling_->save_state(began, now, progress, graph.patterns, &graph.links,
		                      reason);
	} else {
		detail::sort_by_id(patterns);
		spilling_->save_state(began, now, progress, patterns, nullptr, reason);
	}
}

void Miner::finish_spilling(const MiningResult& result) {
	try {
		if (!result.complete) {
			save_state(result.stopped);
			spilling_->close();
			return;
		}
		Progress progress{result.uncompressed, result.sizes, {}};
		for (const MinedPattern& p : result.patterns) {
			progress.top.push_back(p.id);
		}
		if (const auto& graph = result.extension_graph) {
			spilling_->finish(result.stopped, progress, graph->patterns, &graph->links);
		} else {
			std::vector<MinedPattern> patterns = result.patterns;
			detail::sort_by_id(patterns);
			spilling_->finish(result.stopped, progress, patterns, nullptr);
		}
	} catch (const DiskError& e) {
		const std::string why = std::string(e.what()) + " while writing the results";
		stop_spilling(why, result.complete);
		throw DiskError(why + "; the run can be resumed with a larger max_disk");
	}
}

// Leaves a run that can be resumed: from where the search is now if that can be saved,
// and else from the last time that it was.
void Miner::stop_spilling(const std::string& reason, bool save) {
	if (save) {
		try {
			save_state(reason);
			spilling_->close();
			return;
		} catch (const MiningError&) { // a DiskError, or the search failed
		}
	}
	spilling_->stop(reason);
}

} // namespace itgm::mining
