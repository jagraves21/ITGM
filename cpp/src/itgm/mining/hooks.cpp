#include "itgm/mining/hooks.hpp"

#include <mutex>

#include "itgm/mining/miner.hpp"

namespace itgm::mining {

struct Candidate::State {
	std::shared_ptr<const Scorer> scorer;
	std::shared_ptr<const Graph> graph;
	int size;
	InstanceListPtr instances;
	std::mutex mutex; // guards what is worked out later
	std::optional<compression::Selection> selection;
	std::optional<double> pattern_length;

	State(std::shared_ptr<const Scorer> s, std::shared_ptr<const Graph> g, int n,
	      InstanceListPtr list, std::optional<compression::Selection> chosen)
	    : scorer(std::move(s)), graph(std::move(g)), size(n),
	      instances(std::move(list)), selection(std::move(chosen)) {}
};

Candidate::Candidate(std::shared_ptr<const Scorer> scorer,
                     std::shared_ptr<const Graph> graph, int size,
                     InstanceListPtr instances,
                     std::optional<compression::Selection> selection)
    : state_(std::make_shared<State>(std::move(scorer), std::move(graph), size,
	                                 std::move(instances), std::move(selection))) {}

const std::shared_ptr<const Graph>& Candidate::graph() const {
	return state_->graph;
}

int Candidate::size() const {
	return state_->size;
}

const InstanceListPtr& Candidate::all_instances() const {
	return state_->instances;
}

std::size_t Candidate::num_graphs() const {
	return state_->scorer->num_graphs(*state_->instances);
}

compression::InstanceLists
Candidate::by_graph(const std::vector<compression::Instance>& instances) const {
	const Joined* data = state_->scorer->collection();
	return data != nullptr ? data->split(instances)
	                       : compression::InstanceLists{instances};
}

const compression::Selection& Candidate::selection() const {
	const std::lock_guard<std::mutex> lock(state_->mutex);
	if (!state_->selection) {
		state_->selection = state_->scorer->select(*state_->graph, *state_->instances);
	}
	return *state_->selection;
}

bool Candidate::scored() const {
	const std::lock_guard<std::mutex> lock(state_->mutex);
	return state_->selection.has_value();
}

double Candidate::pattern_length() const {
	const std::lock_guard<std::mutex> lock(state_->mutex);
	if (!state_->pattern_length) {
		state_->pattern_length = state_->scorer->pattern_length(*state_->graph);
	}
	return *state_->pattern_length;
}

double Candidate::uncompressed() const {
	return state_->scorer->uncompressed();
}

const char* event_name(Event event) {
	switch (event) {
	case Event::pattern:
		return "pattern";
	case Event::extended:
		return "extended";
	case Event::size:
		return "size";
	}
	return "";
}

std::vector<MinedPattern> Status::best() const {
	return miner_.best();
}

const std::vector<SizeCount>& Status::sizes() const {
	return miner_.sizes();
}

MiningResult Status::result() const {
	return miner_.result(std::nullopt, "the search was still going on");
}

void Status::stop(const std::string& reason) const {
	miner_.stop(reason);
}

} // namespace itgm::mining
