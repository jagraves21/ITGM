// Depth-first and best-first search, which extend one pattern at a time.
//
// The search keeps the patterns that are still to be extended, and takes the best one
// next: for best-first the best of all, and for depth-first the best of those that came
// from the last pattern extended or, if there are none left, from the one before it.
// itgm.mining.ordered in Python explains why it finds what a breadth-first search does.
#include <algorithm>
#include <new>
#include <utility>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/mining/detail/search.hpp"
#include "itgm/mining/miner.hpp"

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

void Miner::step_ordered() {
	if (ordered_->failed) {
		throw MiningError("the search failed before, so it cannot go on");
	}
	ordered_->failed = true;
	try {
		if (size() < 0) {
			find_single(0);
			if (settings_.max_size != 0) {
				find_single(1);
			}
		} else {
			extend_next();
		}
	} catch (const detail::StoppedWithin&) { // what was found is kept
	}
	ordered_->failed = false;
}

// Finds the single vertices, of size 0, or the single edges, of size 1.
void Miner::find_single(int size) {
	NewLevel level;
	try {
		for (const Found& x :
		     size == 0 ? extender_.single_vertices() : extender_.single_edges()) {
			add(level, size, x.graph, x.instances, edge_generators(*x.graph));
		}
	} catch (const detail::StoppedWithin&) {
		keep(level, size);
		throw;
	}
	keep(level, size);
}

void Miner::extend_next() {
	Ordered::Waiting& x = ordered_->next(settings_.search);
	const int size = x.size + 1;
	Built& built = ordered_->built[size];
	if (!built.check) {
		built.check = make_check(settings_.duplicates);
	}
	NewLevel level;
	try {
		extend_one(level, size, x.known, built);
	} catch (const detail::StoppedWithin&) {
		keep(level, size);
		throw;
	}
	take();
	keep(level, size);
	++ordered_->extended;
	report_within(NewLevel{}, Event::extended, size);
}

// Adds the patterns of a step to the search.
void Miner::keep(NewLevel& level, int size) {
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
	if (size != settings_.max_size) {
		wait(level, size);
	}
	const auto top_k = static_cast<std::size_t>(settings_.top_k);
	const std::size_t second = scorer_->two_stage() ? std::max(rescored, top_k) : 0;
	detail::Shortlist& shortlist =
	    o.shortlists.try_emplace(size, second, top_k).first->second;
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
void Miner::wait(NewLevel& level, int size) {
	Ordered& o = *ordered_;
	std::vector<Ordered::Waiting> waiting;
	for (std::size_t i = 0; i < level.ranked.size(); ++i) {
		const Ranked& x = level.ranked[i];
		waiting.push_back({detail::Rank(x), std::move(level.known[i]), size,
		                   x.pattern.num_instances});
	}
	std::sort(waiting.begin(), waiting.end());
	for (const Ordered::Waiting& x : waiting) {
		o.ids.insert(x.known.id);
		o.held += x.num_instances;
	}
	if (settings_.search == SearchBy::best_first) {
		for (Ordered::Waiting& x : waiting) {
			o.waiting.push_back(std::move(x));
			std::push_heap(o.waiting.begin(), o.waiting.end(), Ordered::Later{});
		}
	} else {
		std::move(waiting.rbegin(), waiting.rend(), std::back_inserter(o.waiting));
	}
}

// Takes the next pattern off the waiting ones.
void Miner::take() {
	Ordered& o = *ordered_;
	if (settings_.search == SearchBy::best_first) {
		std::pop_heap(o.waiting.begin(), o.waiting.end(), Ordered::Later{});
	}
	const int id = o.waiting.back().known.id;
	const int size = o.waiting.back().size;
	o.held -= o.waiting.back().num_instances;
	o.waiting.pop_back();
	o.ids.erase(id);
	release(id, size);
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
	take();
	++ordered_->skipped;
}

MiningResult Miner::search_ordered() {
	const std::optional<int> most = settings_.max_patterns;
	const std::string limit = itgm::detail::with_commas(max_instances);
	try {
		while (!finished()) {
			if (most && at_.next_id >= *most) {
				return finish(false,
				              "it reached max_patterns " + std::to_string(*most));
			}
			if (settings_.max_size || next_fits()) {
				step();
			} else if (size() < 0) {
				return finish(false, "the data has more than " + limit +
				                         " vertices and edges");
			} else {
				skip();
			}
		}
	} catch (const std::bad_alloc&) {
		throw MiningError(
		    "out of memory after finding " +
		    itgm::detail::with_commas(static_cast<std::uint64_t>(at_.next_id)) +
		    " patterns; use a smaller max_size or max_patterns");
	}
	if (!exhausted()) {
		return finish(false);
	}
	if (const std::size_t left_out = ordered_->skipped; left_out != 0) {
		return finish(false, itgm::detail::with_commas(left_out) +
		                         (left_out == 1 ? " pattern was" : " patterns were") +
		                         " not extended, to keep at most " + limit +
		                         " instances in memory");
	}
	return finish_complete();
}

} // namespace itgm::mining
