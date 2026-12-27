// itgm/mining/store.hpp -- instance lists, and where the search keeps them.
//
// The search saves, loads and drops the instance list of each pattern through a Store,
// and does not know where the lists are. MemoryStore keeps them in memory.
#pragma once

#include <cstddef>
#include <map>
#include <memory>
#include <mutex>
#include <optional>
#include <unordered_map>
#include <utility>
#include <vector>

#include "itgm/compression/instances.hpp"
#include "itgm/graphs/graph.hpp"
#include "itgm/mining/places.hpp"
#include "itgm/mining/result.hpp"

namespace itgm::mining {

// The instances of one pattern, packed as numbers.
//
// Every instance takes the same room: its data vertices in the order of the pattern's
// vertices, then its data edges in the order of the pattern's edges. They are sorted by
// their keys (see Extender::key), so the first one is the pattern's smallest instance.
class InstanceList {
public:
	// The list whose rows, one after another, are numbers. Throws MiningError if they
	// are not whole rows.
	InstanceList(int num_vertices, int num_edges, std::vector<int> numbers = {});

	int num_vertices() const {
		return static_cast<int>(n_);
	}
	int num_edges() const {
		return static_cast<int>(width_ - n_);
	}
	// How many numbers an instance takes.
	std::size_t width() const {
		return width_;
	}
	std::size_t size() const {
		return numbers_.size() / width_;
	}
	const std::vector<int>& numbers() const {
		return numbers_;
	}
	// The data vertices of instance i, and its data edges.
	const int* vertices(std::size_t i) const {
		return numbers_.data() + i * width_;
	}
	const int* edges(std::size_t i) const {
		return vertices(i) + n_;
	}
	compression::Instance operator[](std::size_t i) const;
	// All of them.
	std::vector<compression::Instance> instances() const;

private:
	std::size_t n_;
	std::size_t width_;
	std::vector<int> numbers_;
};

using InstanceListPtr = std::shared_ptr<const InstanceList>;

// What the search knows when it has finished a size.
struct Level {
	int size = 0;
	// The patterns of this size, by ID.
	const std::vector<MinedPattern>& patterns;
	// (parent, child) for every step that leads to one of them, sorted. Empty unless
	// the extension graph is wanted.
	const std::vector<Link>& links;
	// The automorphisms of those whose generators are known already, by ID.
	std::map<int, const std::vector<Permutation>*> generators;
	int next_id = 0;
	double uncompressed = 0;
	// Every size so far.
	const std::vector<SizeCount>& sizes;
	// The best patterns so far, best first, each with the key of its smallest instance.
	std::vector<std::pair<int, const std::vector<int>*>> top;
	// In a beam search, the IDs of the patterns of this size to extend, sorted.
	std::optional<std::vector<int>> beam = std::nullopt;
};

// Keeps the instance lists of the size being built and of the one before.
class Store {
public:
	virtual ~Store() = default;
	// Get ready for the patterns of the next size.
	virtual void start(int size) = 0;
	// Keep the instance list of the pattern with this ID.
	virtual void save(int id, const std::shared_ptr<const Graph>& pattern,
	                  const InstanceListPtr& instances) = 0;
	// The instance list of a pattern of the size being built or the one before.
	virtual InstanceListPtr load(int id,
	                             const std::shared_ptr<const Graph>& pattern) = 0;
	// The list of this pattern is not needed to search further.
	virtual void drop(int /*id*/) {}
	// The same from a search that knows itself which lists the result needs, so that
	// this one can go in any case.
	virtual void discard(int id) {
		drop(id);
	}
	// The size being built is finished.
	virtual void commit(const Level& /*level*/) {}
	// The size being built cannot be finished.
	virtual void abandon() {}
	// Whether a search that extends one pattern at a time can be resumed, and so must
	// remember every pattern that it found.
	virtual bool saves_state() const {
		return false;
	}
};

// Keeps the instance lists in memory. Lists can be read from another thread while a
// search runs.
class MemoryStore : public Store {
public:
	// Which lists are kept after the search is done with them.
	enum class Keep { none, best, all };

	explicit MemoryStore(Keep keep = Keep::none) : keep_(keep) {}

	void start(int /*size*/) override {}
	void save(int id, const std::shared_ptr<const Graph>& pattern,
	          const InstanceListPtr& instances) override;
	InstanceListPtr load(int id, const std::shared_ptr<const Graph>& pattern) override;
	void drop(int id) override;
	void discard(int id) override;
	void commit(const Level& level) override;

	// The list of a pattern. Throws MiningError if it was not kept.
	InstanceListPtr get(int id) const;
	// How many lists there are.
	std::size_t size() const;

private:
	Keep keep_;
	mutable std::mutex mutex_; // guards the lists
	std::unordered_map<int, InstanceListPtr> lists_;
};

} // namespace itgm::mining
