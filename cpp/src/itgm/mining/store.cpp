#include "itgm/mining/store.hpp"

#include <string>
#include <unordered_set>

#include "itgm/errors.hpp"

namespace itgm::mining {

InstanceList::InstanceList(int num_vertices, int num_edges, std::vector<int> numbers)
    : n_(static_cast<std::size_t>(num_vertices)),
      width_(n_ + static_cast<std::size_t>(num_edges)), numbers_(std::move(numbers)) {
	if (num_vertices < 1 || num_edges < 0 || numbers_.size() % width_ != 0) {
		throw MiningError("an instance list does not fit its pattern");
	}
}

compression::Instance InstanceList::operator[](std::size_t i) const {
	compression::Instance x;
	x.vertices.assign(vertices(i), edges(i));
	x.edges.assign(edges(i), vertices(i + 1));
	return x;
}

std::vector<compression::Instance> InstanceList::instances() const {
	std::vector<compression::Instance> out;
	out.reserve(size());
	for (std::size_t i = 0; i < size(); ++i) {
		out.push_back((*this)[i]);
	}
	return out;
}

void MemoryStore::save(int id, const std::shared_ptr<const Graph>& /*pattern*/,
                       const InstanceListPtr& instances) {
	const std::lock_guard<std::mutex> lock(mutex_);
	lists_[id] = instances;
}

InstanceListPtr MemoryStore::load(int id,
                                  const std::shared_ptr<const Graph>& /*pattern*/) {
	return get(id);
}

std::size_t MemoryStore::size() const {
	const std::lock_guard<std::mutex> lock(mutex_);
	return lists_.size();
}

InstanceListPtr MemoryStore::get(int id) const {
	const std::lock_guard<std::mutex> lock(mutex_);
	const auto it = lists_.find(id);
	if (it == lists_.end()) {
		throw MiningError("the instances of pattern " + std::to_string(id) +
		                  " are not in memory");
	}
	return it->second;
}

void MemoryStore::drop(int id) {
	const std::lock_guard<std::mutex> lock(mutex_);
	if (keep_ == Keep::none) {
		lists_.erase(id);
	}
}

void MemoryStore::discard(int id) {
	const std::lock_guard<std::mutex> lock(mutex_);
	lists_.erase(id);
}

void MemoryStore::commit(const Level& level) {
	if (keep_ != Keep::best) {
		return;
	}
	const std::lock_guard<std::mutex> lock(mutex_);
	std::unordered_set<int> wanted;
	for (const auto& item : level.top) {
		wanted.insert(item.first);
	}
	for (const MinedPattern& p : level.patterns) {
		wanted.insert(p.id);
	}
	for (auto it = lists_.begin(); it != lists_.end();) {
		it = wanted.count(it->first) ? std::next(it) : lists_.erase(it);
	}
}

} // namespace itgm::mining
