#include "itgm/graphs/edges.hpp"

#include <algorithm>
#include <iterator>

#include "itgm/detail/sets.hpp"
#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"

namespace itgm {

const IntSet Edge::empty_;

IntSet make_int_set(std::vector<int> values, const char* what) {
	for (int v : values) {
		if (v < 0) {
			throw GraphError(std::string(what) + " must be ints >= 0, got " +
			                 std::to_string(v));
		}
	}
	std::sort(values.begin(), values.end());
	values.erase(std::unique(values.begin(), values.end()), values.end());
	return values;
}

namespace {

IntSet vertex_set(std::vector<int> values, const char* what) {
	IntSet s = make_int_set(std::move(values), what);
	if (s.empty()) {
		throw GraphError(std::string(what) + " must not be empty");
	}
	return s;
}

} // namespace

Edge Edge::undirected(std::vector<int> vertices, std::vector<int> labels) {
	Edge e;
	e.plus_ = vertex_set(std::move(vertices), "edge vertices");
	e.labels_ = make_int_set(std::move(labels), "edge labels");
	return e;
}

Edge Edge::directed(std::vector<int> tail, std::vector<int> head,
                    std::vector<int> labels) {
	Edge e;
	e.directed_ = true;
	e.minus_ = vertex_set(std::move(tail), "edge tail");
	e.plus_ = vertex_set(std::move(head), "edge head");
	e.labels_ = make_int_set(std::move(labels), "edge labels");
	return e;
}

IntSet Edge::all_vertices() const {
	if (!directed_) {
		return plus_;
	}
	IntSet out;
	std::set_union(minus_.begin(), minus_.end(), plus_.begin(), plus_.end(),
	               std::back_inserter(out));
	return out;
}

bool Edge::is_loop() const {
	if (!directed_) {
		return plus_.size() == 1;
	}
	auto a = minus_.begin();
	auto b = plus_.begin();
	while (a != minus_.end() && b != plus_.end()) {
		if (*a == *b) {
			return true;
		}
		if (*a < *b) {
			++a;
		} else {
			++b;
		}
	}
	return false;
}

bool Edge::is_hyper() const {
	if (!directed_) {
		return plus_.size() > 2;
	}
	return minus_.size() > 1 || plus_.size() > 1;
}

Edge Edge::with_labels(std::vector<int> labels) const {
	Edge e = *this;
	e.labels_ = make_int_set(std::move(labels), "edge labels");
	return e;
}

bool endpoints_less(const Edge& a, const Edge& b) {
	// Python: (0, vertices, ()) for undirected, (1, tail, head) for directed.
	if (a.directed_ != b.directed_) {
		return !a.directed_;
	}
	if (!a.directed_) {
		return a.plus_ < b.plus_;
	}
	return std::tie(a.minus_, a.plus_) < std::tie(b.minus_, b.plus_);
}

bool same_endpoints(const Edge& a, const Edge& b) {
	return a.endpoint_tuple() == b.endpoint_tuple();
}

bool operator<(const Edge& a, const Edge& b) {
	if (endpoints_less(a, b)) {
		return true;
	}
	if (endpoints_less(b, a)) {
		return false;
	}
	return a.labels_ < b.labels_;
}

bool operator==(const Edge& a, const Edge& b) {
	return same_endpoints(a, b) && a.labels_ == b.labels_;
}

std::string Edge::repr() const {
	const std::string labels =
	    labels_.empty() ? "" : ", labels=" + detail::set_repr(labels_);
	if (!directed_) {
		return "UndirectedEdge(" + detail::set_repr(plus_) + labels + ")";
	}
	return "DirectedEdge(" + detail::set_repr(minus_) + ", " + detail::set_repr(plus_) +
	       labels + ")";
}

Ends edge_ends(const Edge& edge) {
	Ends out;
	if (!edge.is_directed()) {
		for (int v : edge.vertices()) {
			out.emplace_back(v, member);
		}
		return out;
	}
	for (int v : edge.all_vertices()) {
		const bool in_head = detail::contains(edge.head(), v);
		const bool in_tail = detail::contains(edge.tail(), v);
		out.emplace_back(v, in_head ? (in_tail ? both : head) : tail);
	}
	return out;
}

} // namespace itgm
