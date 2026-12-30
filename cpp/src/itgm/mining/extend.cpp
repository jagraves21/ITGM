#include "itgm/mining/extend.hpp"

#include <algorithm>
#include <numeric>
#include <set>
#include <tuple>

#include "itgm/detail/sets.hpp"
#include "itgm/errors.hpp"
#include "itgm/interrupt.hpp"

namespace itgm::mining {

namespace {

std::size_t at(int i) {
	return static_cast<std::size_t>(i);
}

int to_int(std::size_t i) {
	return static_cast<int>(i);
}

template <typename T>
int number_in(const std::vector<T>& sorted, const T& x) {
	return to_int(static_cast<std::size_t>(
	    std::lower_bound(sorted.begin(), sorted.end(), x) - sorted.begin()));
}

using Outside = std::vector<Step::End>;

void sort_ends(Outside& ends) {
	std::sort(ends.begin(), ends.end(), [](const Step::End& a, const Step::End& b) {
		return std::tie(a.role, a.label, a.vertex) <
		       std::tie(b.role, b.label, b.vertex);
	});
}

// What a place says of the new vertices.
std::vector<int> outside_of(const Outside& ends) {
	std::vector<int> out;
	out.reserve(2 * ends.size());
	for (const Step::End& end : ends) {
		out.push_back(end.role);
		out.push_back(end.label);
	}
	return out;
}

} // namespace

std::size_t KeyHash::operator()(const Key& key) const {
	std::size_t seed = key.size();
	detail::hash_items(seed, key);
	return seed;
}

// -- the data -----------------------------------------------------------------------

Extender::Extender(std::shared_ptr<const Graph> data, bool from_vertices)
    : data_(std::move(data)), from_vertices_(from_vertices) {
	const Graph& g = *data_;
	const GraphType& t = g.minimal_type();
	multi_ = std::any_of(parts.begin(), parts.end(),
	                     [&](Part p) { return t.labeling(p) == Labeling::multi; });

	// The label sets that an element can have when it is new.
	const auto single = [&](const IntSet& labels, Part part) {
		std::vector<Labels> out;
		if (t.labeling(part) == Labeling::multi) {
			for (int label : labels) {
				out.push_back({label});
			}
		} else {
			out.push_back(labels);
		}
		return out;
	};
	const auto numbered = [](auto& values, const auto& of_each,
	                         std::vector<std::vector<int>>& numbers) {
		for (const auto& xs : of_each) {
			values.insert(values.end(), xs.begin(), xs.end());
		}
		std::sort(values.begin(), values.end());
		values.erase(std::unique(values.begin(), values.end()), values.end());
		for (const auto& xs : of_each) {
			auto& out = numbers.emplace_back();
			for (const auto& x : xs) {
				out.push_back(number_in(values, x));
			}
		}
	};
	std::vector<std::vector<Kind>> kinds;
	for (const Edge& e : g.edges()) {
		ends_.push_back(edge_ends(e));
		auto& out = kinds.emplace_back();
		for (Labels& x : single(e.labels(), e.part())) {
			out.emplace_back(e.is_directed(), std::move(x));
		}
	}
	std::vector<std::vector<Labels>> labels;
	for (const IntSet& x : g.vertex_labels()) {
		labels.push_back(single(x, Part::vertex));
	}
	numbered(kinds_, kinds, edge_kinds_);
	numbered(labels_, labels, vertex_labels_);

	first_vertex_ = to_int(g.num_edges());
	int number = first_vertex_ + g.num_vertices();
	const auto add_tokens = [&](std::vector<Tokens>& all, const IntSet& x) {
		Tokens& tokens = all.emplace_back();
		if (x.size() > 1) {
			for (int label : x) {
				tokens.emplace_back(label, number++);
			}
		}
	};
	for (const IntSet& x : g.vertex_labels()) {
		add_tokens(vertex_tokens_, x);
	}
	for (const Edge& e : g.edges()) {
		add_tokens(edge_tokens_, e.labels());
	}
}

int Extender::token(const Tokens& tokens, int label) {
	for (const auto& [x, number] : tokens) {
		if (x == label) {
			return number;
		}
	}
	return -1;
}

int Extender::kind_number(const Edge& e) const {
	return number_in(kinds_, Kind(e.is_directed(), e.labels()));
}

int Extender::label_number(const Labels& labels) const {
	return number_in(labels_, labels);
}

Edge Extender::edge(int kind, const std::vector<std::pair<int, int>>& ends) const {
	const auto& [directed, labels] = kinds_[at(kind)];
	std::vector<int> from;
	std::vector<int> to;
	for (const auto& [x, role] : ends) {
		if (role == tail || role == both) {
			from.push_back(x);
		}
		if (role != tail) {
			to.push_back(x);
		}
	}
	return directed ? Edge::directed(std::move(from), std::move(to), labels)
	                : Edge::undirected(std::move(to), labels);
}

// -- the smallest patterns ----------------------------------------------------------

std::vector<Found> Extender::single_vertices() const {
	std::map<int, std::vector<int>> found;
	for (std::size_t v = 0; v < vertex_labels_.size(); ++v) {
		for (int label : vertex_labels_[v]) {
			found[label].push_back(to_int(v));
		}
	}
	std::vector<Found> out;
	for (auto& [label, vertices] : found) {
		out.push_back({std::make_shared<Graph>(1, std::vector<Edge>{},
		                                       std::vector<IntSet>{labels_[at(label)]},
		                                       data_->alphabets()),
		               std::make_shared<InstanceList>(1, 0, std::move(vertices))});
	}
	return out;
}

std::vector<Found> Extender::single_edges() const {
	std::map<std::pair<int, std::vector<int>>, std::vector<int>> found;
	const std::vector<int> nowhere(at(data_->num_vertices()), -1);
	for (int e = 0; e < to_int(data_->num_edges()); ++e) {
		new_edges(e, nowhere, [&](const Place& place, const Outside& ends) {
			auto& numbers = found[{place.kind, place.outside}];
			for (const Step::End& end : ends) {
				numbers.push_back(end.vertex);
			}
			numbers.push_back(e);
		});
	}
	std::vector<Found> out;
	for (auto& [key, numbers] : found) {
		const auto& [kind, outside] = key;
		const std::size_t n = outside.size() / 2;
		std::vector<std::pair<int, int>> ends;
		std::vector<IntSet> labels;
		for (std::size_t x = 0; x < n; ++x) {
			ends.emplace_back(to_int(x), outside[2 * x]);
			labels.push_back(labels_[at(outside[2 * x + 1])]);
		}
		auto graph = std::make_shared<Graph>(to_int(n), std::vector{edge(kind, ends)},
		                                     std::move(labels), data_->alphabets());
		if (multi_) {
			const KeyMaker keyed(*this, *graph);
			std::vector<std::pair<Key, std::size_t>> order(numbers.size() / (n + 1));
			for (std::size_t i = 0; i < order.size(); ++i) {
				const int* row = numbers.data() + i * (n + 1);
				keyed(row, row + n, order[i].first);
				order[i].second = i;
			}
			std::sort(order.begin(), order.end());
			std::vector<int> sorted;
			sorted.reserve(numbers.size());
			for (const auto& item : order) {
				const int* row = numbers.data() + item.second * (n + 1);
				sorted.insert(sorted.end(), row, row + n + 1);
			}
			numbers = std::move(sorted);
		}
		out.push_back({std::move(graph), std::make_shared<InstanceList>(
		                                     to_int(n), 1, std::move(numbers))});
	}
	return out;
}

std::uint64_t Extender::count_vertices() const {
	std::uint64_t total = 0;
	for (const auto& labels : vertex_labels_) {
		total += labels.size();
	}
	return total;
}

std::uint64_t Extender::count_edges() const {
	std::uint64_t total = 0;
	for (std::size_t e = 0; e < ends_.size(); ++e) {
		std::uint64_t ways = edge_kinds_[e].size();
		for (const auto& end : ends_[e]) {
			ways *= vertex_labels_[at(end.first)].size();
		}
		total += ways;
	}
	return total;
}

// -- instances ----------------------------------------------------------------------

KeyMaker::KeyMaker(const Extender& extender, const Graph& pattern)
    : x_(extender), num_edges_(pattern.num_edges()) {
	if (!extender.multi_) {
		return;
	}
	for (std::size_t x = 0; x < pattern.vertex_labels().size(); ++x) {
		for (int label : pattern.vertex_labels()[x]) {
			vertex_labels_.emplace_back(to_int(x), label);
		}
	}
	for (std::size_t k = 0; k < num_edges_; ++k) {
		for (int label : pattern.edges()[k].labels()) {
			edge_labels_.emplace_back(to_int(k), label);
		}
	}
}

void KeyMaker::operator()(const int* vertices, const int* edges, Key& out) const {
	out.assign(edges, edges + num_edges_);
	if (num_edges_ == 0) {
		out.push_back(x_.first_vertex_ + vertices[0]);
	}
	const auto add = [&](const Extender::Tokens& tokens, int label) {
		if (!tokens.empty()) {
			out.push_back(Extender::token(tokens, label));
		}
	};
	for (const auto& [x, label] : vertex_labels_) {
		add(x_.vertex_tokens_[at(vertices[x])], label);
	}
	for (const auto& [k, label] : edge_labels_) {
		add(x_.edge_tokens_[at(edges[k])], label);
	}
	std::sort(out.begin(), out.end());
}

Key Extender::key(const Graph& pattern, const int* vertices, const int* edges) const {
	Key out;
	KeyMaker(*this, pattern)(vertices, edges, out);
	return out;
}

std::vector<std::pair<Key, Step>>
Extender::undo(const Graph& pattern, const int* vertices, const int* edges) const {
	const Key whole = key(pattern, vertices, edges);
	std::vector<std::pair<Key, Step>> out;
	const auto add = [&](const std::vector<int>& gone, Step step) {
		Key rest;
		for (int x : whole) {
			if (std::find(gone.begin(), gone.end(), x) == gone.end()) {
				rest.push_back(x);
			}
		}
		out.emplace_back(std::move(rest), std::move(step));
	};
	const auto& vertex_labels = pattern.vertex_labels();
	for (std::size_t x = 0; x < vertex_labels.size(); ++x) {
		if (vertex_labels[x].size() > 1) {
			for (int label : vertex_labels[x]) {
				add({token(vertex_tokens_[at(vertices[x])], label)},
				    {vertex_label, vertices[x], label, {}});
			}
		}
	}
	for (std::size_t k = 0; k < pattern.num_edges(); ++k) {
		const int e = edges[k];
		const Edge& edge = pattern.edges()[k];
		if (edge.labels().size() > 1) {
			for (int label : edge.labels()) {
				add({token(edge_tokens_[at(e)], label)}, {edge_label, e, label, {}});
			}
			continue;
		}
		if (pattern.num_edges() == 1) {
			if (from_vertices_) {
				undo_only_edge(pattern, vertices, e, whole, out);
			}
			continue;
		}
		// The vertices that only this edge touches go with it. A label without a token
		// is -1, which no key has.
		std::vector<int> gone{e};
		for (int label : edge.labels()) {
			gone.push_back(token(edge_tokens_[at(e)], label));
		}
		Step step{kind_number(edge), e, 0, {}};
		bool one_step = true;
		for (const auto& [x, role] : edge_ends(edge)) {
			if (pattern.incident_edges(x).size() > 1) {
				continue;
			}
			const IntSet& labels = vertex_labels[at(x)];
			if (labels.size() > 1) {
				one_step = false;
				break;
			}
			const int v = vertices[x];
			step.ends.push_back({role, label_number(labels), v});
			for (int label : labels) {
				gone.push_back(token(vertex_tokens_[at(v)], label));
			}
		}
		if (one_step) {
			sort_ends(step.ends);
			add(gone, std::move(step));
		}
	}
	return out;
}

void Extender::undo_only_edge(const Graph& pattern, const int* vertices, int e,
                              const Key& whole,
                              std::vector<std::pair<Key, Step>>& out) const {
	const Edge& edge = pattern.edges()[0];
	const Ends ends = edge_ends(edge);
	for (const auto& [left, left_role] : ends) {
		std::vector<int> gone{e};
		for (int label : edge.labels()) {
			gone.push_back(token(edge_tokens_[at(e)], label));
		}
		Step step{kind_number(edge), e, 0, {}};
		bool one_step = true;
		for (const auto& [x, role] : ends) {
			const IntSet& labels = pattern.vertex_labels()[at(x)];
			if (x == left) {
				continue;
			}
			if (labels.size() > 1) {
				one_step = false;
				break;
			}
			const int v = vertices[x];
			step.ends.push_back({role, label_number(labels), v});
			for (int label : labels) {
				gone.push_back(token(vertex_tokens_[at(v)], label));
			}
		}
		if (!one_step) {
			continue;
		}
		sort_ends(step.ends);
		// Without an edge, the key has the vertex.
		Key rest{first_vertex_ + vertices[left]};
		for (int x : whole) {
			if (std::find(gone.begin(), gone.end(), x) == gone.end()) {
				rest.push_back(x);
			}
		}
		out.emplace_back(std::move(rest), std::move(step));
	}
}

// -- extensions ---------------------------------------------------------------------

template <typename Visit>
void Extender::new_edges(int e, const std::vector<int>& where, Visit&& visit) const {
	Place place;
	Outside outside;
	for (const auto& [v, role] : ends_[at(e)]) {
		if (where[at(v)] >= 0) {
			place.inside.emplace_back(where[at(v)], role);
		} else {
			outside.push_back({role, 0, v});
		}
	}
	std::sort(place.inside.begin(), place.inside.end());
	// Every choice of one label set for each new vertex, the last one changing fastest.
	std::vector<std::size_t> choice(outside.size(), 0);
	while (true) {
		Outside ends = outside;
		for (std::size_t i = 0; i < ends.size(); ++i) {
			ends[i].label = vertex_labels_[at(ends[i].vertex)][choice[i]];
		}
		sort_ends(ends);
		place.outside = outside_of(ends);
		for (int kind : edge_kinds_[at(e)]) {
			place.kind = kind;
			visit(place, ends);
		}
		std::size_t i = choice.size();
		while (i > 0 &&
		       ++choice[i - 1] == vertex_labels_[at(outside[i - 1].vertex)].size()) {
			choice[--i] = 0;
		}
		if (i == 0) {
			return;
		}
	}
}

void Extender::around(const InstanceList& instances, std::size_t i,
                      std::vector<char>& marks, std::vector<int>& out) const {
	const int* vertices = instances.vertices(i);
	const int* edges = instances.edges(i);
	const int* end = instances.vertices(i + 1);
	for (const int* e = edges; e != end; ++e) {
		marks[at(*e)] = 1;
	}
	out.clear();
	for (const int* v = vertices; v != edges; ++v) {
		for (int e : data_->incident_edges(*v)) {
			if (!marks[at(e)]) {
				marks[at(e)] = 1;
				out.push_back(e);
			}
		}
	}
	for (const int* e = edges; e != end; ++e) {
		marks[at(*e)] = 0;
	}
	for (int e : out) {
		marks[at(e)] = 0;
	}
	std::sort(out.begin(), out.end());
}

std::uint64_t Extender::count(const Graph& pattern,
                              const InstanceList& instances) const {
	const bool grows = from_vertices_ || !pattern.edges().empty();
	if (!multi_ && !grows) {
		return 0;
	}
	std::size_t used = 0;
	for (const IntSet& x : pattern.vertex_labels()) {
		used += x.size();
	}
	for (const Edge& e : pattern.edges()) {
		used += e.labels().size();
	}
	std::vector<char> marks(data_->num_edges(), 0);
	std::vector<int> near;
	std::uint64_t total = 0;
	for (std::size_t i = 0; i < instances.size(); ++i) {
		itgm::detail::poll_interrupt();
		if (grows) {
			around(instances, i, marks, near);
		}
		if (!multi_) {
			total += near.size();
			continue;
		}
		const int* vertices = instances.vertices(i);
		const int* edges = instances.edges(i);
		const int* end = instances.vertices(i + 1);
		std::uint64_t labels = 0;
		for (const int* v = vertices; v != edges; ++v) {
			labels += data_->vertex_labels()[at(*v)].size();
		}
		for (const int* e = edges; e != end; ++e) {
			labels += data_->edges()[at(*e)].labels().size();
		}
		total += labels - used;
		for (int e : near) {
			std::uint64_t ways = edge_kinds_[at(e)].size();
			for (const auto& item : ends_[at(e)]) {
				if (std::find(vertices, edges, item.first) == edges) {
					ways *= vertex_labels_[at(item.first)].size();
				}
			}
			total += ways;
		}
	}
	return total;
}

void Extender::extensions(const Parent& parent,
                          const std::function<void(const Extension&)>& visit) const {
	const Graph& pattern = parent.graph();
	const InstanceList& instances = parent.instances();
	const auto n = at(pattern.num_vertices());
	// The places in the order they are found.
	Extension::Records found;
	std::unordered_map<Place, std::size_t, PlaceHash> index;
	const auto records = [&](const Place& place) -> std::vector<int>& {
		const auto it = index.find(place);
		if (it != index.end()) {
			return found[it->second].second;
		}
		index.emplace(place, found.size());
		return found.emplace_back(place, std::vector<int>{}).second;
	};
	std::vector<int> where(at(data_->num_vertices()), -1);
	std::vector<char> marks(data_->num_edges(), 0);
	std::vector<int> near;
	for (std::size_t i = 0; i < instances.size(); ++i) {
		itgm::detail::poll_interrupt();
		const int* vertices = instances.vertices(i);
		const int* edges = instances.edges(i);
		if (from_vertices_ || !pattern.edges().empty()) {
			for (std::size_t x = 0; x < n; ++x) {
				where[at(vertices[x])] = to_int(x);
			}
			around(instances, i, marks, near);
			for (int e : near) {
				new_edges(e, where, [&](const Place& place, const Outside& ends) {
					auto& out = records(place);
					out.push_back(to_int(i));
					out.push_back(e);
					for (const Step::End& end : ends) {
						out.push_back(end.vertex);
					}
				});
			}
			for (std::size_t x = 0; x < n; ++x) {
				where[at(vertices[x])] = -1;
			}
		}
		if (!multi_) {
			continue;
		}
		for (std::size_t x = 0; x < n; ++x) {
			for (const auto& item : vertex_tokens_[at(vertices[x])]) {
				if (!detail::contains(pattern.vertex_labels()[x], item.first)) {
					records({vertex_label, {{to_int(x), member}}, {item.first}})
					    .push_back(to_int(i));
				}
			}
		}
		for (std::size_t k = 0; k < pattern.num_edges(); ++k) {
			for (const auto& item : edge_tokens_[at(edges[k])]) {
				if (!detail::contains(pattern.edges()[k].labels(), item.first)) {
					auto& out = records(parent.edge_label_place(k, item.first));
					out.push_back(to_int(i));
					out.push_back(to_int(k));
				}
			}
		}
	}
	// An orbit goes by its smallest place, whether an instance shows that place or not,
	// so that neither the order nor the patterns built depend on which embeddings are
	// stored.
	std::vector<char> taken(found.size(), 0);
	std::map<Place, std::vector<std::size_t>> orbits;
	for (std::size_t i = 0; i < found.size(); ++i) {
		if (taken[i]) {
			continue;
		}
		const Orbit reached(found[i].first, parent.generators(), to_int(n));
		const auto& places = reached.places();
		auto& members = orbits[*std::min_element(places.begin(), places.end())];
		for (const Place& place : places) {
			const auto it = index.find(place);
			if (it != index.end()) {
				taken[it->second] = 1;
				members.push_back(it->second);
			}
		}
	}
	for (const auto& [place, members] : orbits) {
		Extension::Records mine;
		for (std::size_t i : members) {
			mine.push_back(std::move(found[i]));
		}
		visit(Extension(parent, Orbit(place, parent.generators(), to_int(n)),
		                std::move(mine)));
	}
}

// -- the pattern being extended -----------------------------------------------------

Parent::Parent(const Extender& extender, std::shared_ptr<const Graph> graph,
               InstanceListPtr instances, std::vector<Permutation> generators)
    : extender_(extender), graph_(std::move(graph)), instances_(std::move(instances)),
      generators_(std::move(generators)), key_(extender, *graph_) {
	if (instances_->num_vertices() != graph_->num_vertices() ||
	    at(instances_->num_edges()) != graph_->num_edges()) {
		throw MiningError("an instance list does not fit its pattern");
	}
	for (const Edge& e : graph_->edges()) {
		// As in an edge_label place.
		std::vector<int> kind{e.is_directed() ? 1 : 0};
		for (int label : e.labels()) {
			kind.push_back(label + 1);
		}
		kind.push_back(0);
		edges_.emplace_back(edge_ends(e), std::move(kind));
	}
}

std::optional<std::size_t> Parent::lookup(const Key& key) const {
	// The instances are sorted by key.
	Key other;
	std::size_t low = 0;
	std::size_t high = instances_->size();
	while (low < high) {
		const std::size_t middle = low + (high - low) / 2;
		key_(instances_->vertices(middle), instances_->edges(middle), other);
		if (other < key) {
			low = middle + 1;
		} else if (other == key) {
			return middle;
		} else {
			high = middle;
		}
	}
	return std::nullopt;
}

void Parent::for_each_key(
    const std::function<void(const Key&, std::size_t)>& visit) const {
	Key key;
	for (std::size_t i = 0; i < instances_->size(); ++i) {
		key_(instances_->vertices(i), instances_->edges(i), key);
		visit(key, i);
	}
}

Place Parent::edge_label_place(std::size_t k, int label) const {
	Place place{edge_label, edges_[k].first, edges_[k].second};
	place.outside.push_back(label);
	return place;
}

std::size_t Parent::first_edge(const Place& place) const {
	const auto same = [&](const auto& edge) {
		return edge.first == place.inside &&
		       std::equal(edge.second.begin(), edge.second.end(), place.outside.begin(),
		                  place.outside.end() - 1);
	};
	return static_cast<std::size_t>(std::find_if(edges_.begin(), edges_.end(), same) -
	                                edges_.begin());
}

Place Parent::place_of(const Step& step, std::size_t i) const {
	const int* vertices = instances_->vertices(i);
	const int* edges = instances_->edges(i);
	if (step.kind == edge_label) {
		const int* end = instances_->vertices(i + 1);
		return edge_label_place(
		    static_cast<std::size_t>(std::find(edges, end, step.element) - edges),
		    step.label);
	}
	const auto where = [&](int v) {
		const int* found = std::find(vertices, edges, v);
		return found == edges ? -1 : static_cast<int>(found - vertices);
	};
	if (step.kind == vertex_label) {
		return {vertex_label, {{where(step.element), member}}, {step.label}};
	}
	Place place{step.kind, {}, outside_of(step.ends)};
	for (const auto& [v, role] : extender_.ends_[at(step.element)]) {
		if (const int x = where(v); x >= 0) {
			place.inside.emplace_back(x, role);
		}
	}
	std::sort(place.inside.begin(), place.inside.end());
	return place;
}

std::vector<std::size_t> Parent::moved_edges(const Permutation& a) const {
	std::vector<std::size_t> out;
	out.reserve(edges_.size());
	std::vector<char> taken(edges_.size(), 0);
	for (const auto& [ends, kind] : edges_) {
		const Ends moved = move_ends(ends, a);
		std::size_t k = 0;
		while (taken.at(k) || edges_[k].second != kind || edges_[k].first != moved) {
			++k;
		}
		taken[k] = 1;
		out.push_back(k);
	}
	return out;
}

// -- the new pattern ----------------------------------------------------------------

Extension::Extension(const Parent& parent, Orbit reached, Records found)
    : parent_(parent), reached_(std::move(reached)), found_(std::move(found)) {}

const std::shared_ptr<const Graph>& Extension::graph() const {
	if (graph_) {
		return graph_;
	}
	const Graph& old = parent_.graph();
	const Extender& x = parent_.extender();
	const Place& p = place();
	std::vector<IntSet> vertex_labels = old.vertex_labels();
	std::vector<Edge> edges = old.edges();
	if (p.kind == vertex_label) {
		vertex_labels[at(p.inside[0].first)].push_back(p.outside[0]);
	} else if (p.kind == edge_label) {
		Edge& e = edges[parent_.first_edge(p)];
		std::vector<int> labels = e.labels();
		labels.push_back(p.outside.back());
		e = e.with_labels(std::move(labels));
	} else {
		std::vector<std::pair<int, int>> ends = p.inside;
		for (std::size_t i = 0; i < p.num_new(); ++i) {
			ends.emplace_back(old.num_vertices() + to_int(i), p.outside[2 * i]);
			vertex_labels.push_back(x.labels_[at(p.outside[2 * i + 1])]);
		}
		edges.push_back(x.edge(p.kind, ends));
	}
	const int n = to_int(vertex_labels.size());
	graph_ = std::make_shared<Graph>(n, std::move(edges), std::move(vertex_labels),
	                                 old.alphabets());
	return graph_;
}

std::size_t Extension::record_width() const {
	switch (place().kind) {
	case vertex_label:
		return 1;
	case edge_label:
		return 2;
	default:
		return 2 + place().num_new();
	}
}

std::size_t Extension::num_found() const {
	std::size_t total = 0;
	for (const auto& item : found_) {
		total += item.second.size();
	}
	return total / record_width();
}

void Extension::rows(std::vector<int>& out, bool only_one) const {
	const InstanceList& instances = parent_.instances();
	const std::size_t width = record_width();
	const int kind = place().kind;
	const std::size_t first = kind == edge_label ? parent_.first_edge(place()) : 0;
	for (const auto& [where, records] : found_) {
		const Permutation& a = *reached_.find(where);
		const std::vector<std::size_t> moved = parent_.moved_edges(a);
		std::vector<std::size_t> to = moved;
		for (std::size_t j = 0; j < records.size(); j += width) {
			itgm::detail::poll_interrupt();
			const auto i = at(records[j]);
			const int* vertices = instances.vertices(i);
			const int* edges = instances.edges(i);
			if (kind == edge_label) {
				// Of parallel edges, the one that gets the label.
				to = moved;
				const auto k = at(records[j + 1]);
				std::swap(to[first], *std::find(to.begin(), to.end(), k));
			}
			for (int y : a) {
				out.push_back(vertices[y]);
			}
			for (std::size_t end = j + 2; kind >= 0 && end < j + width; ++end) {
				out.push_back(records[end]);
			}
			for (std::size_t k : to) {
				out.push_back(edges[k]);
			}
			if (kind >= 0) {
				out.push_back(records[j + 1]);
			}
			if (only_one) {
				return;
			}
		}
	}
}

std::vector<int> Extension::vertices() const {
	const std::size_t n = at(parent_.graph().num_vertices()) + place().num_new();
	const std::size_t width = n + graph()->num_edges();
	std::vector<int> all;
	rows(all, false);
	std::vector<int> out;
	out.reserve(all.size() / width * n);
	for (std::size_t i = 0; i < all.size(); i += width) {
		const int* row = all.data() + i;
		out.insert(out.end(), row, row + n);
	}
	return out;
}

Key Extension::one_key() const {
	std::vector<int> row;
	rows(row, true);
	return parent_.extender().key(*graph(), row.data(),
	                              row.data() + graph()->num_vertices());
}

InstanceListPtr Extension::collect() const {
	const Graph& g = *graph();
	const auto n = at(g.num_vertices());
	const std::size_t width = n + g.num_edges();
	std::vector<int> all;
	all.reserve(num_found() * width);
	rows(all, false);
	const std::size_t count = all.size() / width;

	// The keys, one after another, and where each one starts.
	const KeyMaker keyed(parent_.extender(), g);
	std::vector<int> keys;
	std::vector<std::size_t> starts{0};
	keys.reserve(count * std::max<std::size_t>(g.num_edges(), 1));
	starts.reserve(count + 1);
	Key key;
	for (std::size_t i = 0; i < count; ++i) {
		const int* row = all.data() + i * width;
		keyed(row, row + n, key);
		keys.insert(keys.end(), key.begin(), key.end());
		starts.push_back(keys.size());
	}
	const auto begin = [&](std::size_t i) { return keys.data() + starts[i]; };
	const auto less = [&](std::size_t a, std::size_t b) {
		return std::lexicographical_compare(begin(a), begin(a + 1), begin(b),
		                                    begin(b + 1));
	};
	// Of equal instances, the first one stays.
	std::vector<std::size_t> order(count);
	std::iota(order.begin(), order.end(), std::size_t{0});
	std::sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) {
		return less(a, b) || (!less(b, a) && a < b);
	});
	order.erase(std::unique(order.begin(), order.end(),
	                        [&](std::size_t a, std::size_t b) {
		                        return std::equal(begin(a), begin(a + 1), begin(b),
								                  begin(b + 1));
	                        }),
	            order.end());
	std::vector<int> numbers;
	numbers.reserve(order.size() * width);
	for (std::size_t i : order) {
		const int* row = all.data() + i * width;
		numbers.insert(numbers.end(), row, row + width);
	}
	return std::make_shared<InstanceList>(to_int(n), to_int(width - n),
	                                      std::move(numbers));
}

std::vector<Permutation>
Extension::lookup_generators(const InstanceList& instances) const {
	const int* vertices = instances.vertices(0);
	const int* edges = instances.edges(0);
	std::vector<OtherStep> others;
	for (const auto& [rest, step] :
	     parent_.extender().undo(*graph(), vertices, edges)) {
		const auto i = parent_.lookup(rest);
		if (!i) {
			continue;
		}
		const InstanceList& of = parent_.instances();
		OtherStep other{
		    parent_.place_of(step, *i), {of.vertices(*i), of.edges(*i)}, {}};
		for (const Step::End& end : step.ends) {
			other.ends.push_back(end.vertex);
		}
		others.push_back(std::move(other));
	}
	return mining::lookup_generators(place(), reached_, parent_.generators(),
	                                 parent_.graph().num_vertices(), {vertices, edges},
	                                 others);
}

} // namespace itgm::mining
