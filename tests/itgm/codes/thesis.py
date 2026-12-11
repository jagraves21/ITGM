"""The worked examples of the thesis's Chapter 6, as graphs.

Vertices a, b, c, ... are 0, 1, 2, ...; labels follow the Greek alphabet order
(alpha < beta, zeta < xi, omega alone).
"""

from itgm import Alphabets, DirectedEdge, Graph, UndirectedEdge

a, b, c, d, e, f = range(6)


def simple() -> Graph:
	return Graph(4, [UndirectedEdge(s) for s in ({a, b}, {b, c}, {c, d})])


def directed() -> Graph:
	return Graph(4, [DirectedEdge(t, h) for t, h in ((a, d), (c, a), (d, b))])


def mixed() -> Graph:
	return Graph(4, [*simple().edges, *directed().edges])


def hypergraph() -> Graph:
	sets = ({a, c}, {a, c, e}, {b}, {c, d, f})
	return Graph(6, [UndirectedEdge(s) for s in sets])


def multigraph() -> Graph:
	sets = ({a, b}, {a, b}, {b, c}, {c, d})
	return Graph(4, [UndirectedEdge(s) for s in sets])


def labeled_mixed() -> Graph:
	alpha, beta, zeta, xi, omega = 0, 1, 0, 1, 0
	edges = [
		UndirectedEdge({a, b}, zeta),
		UndirectedEdge({b, c}, xi),
		UndirectedEdge({c, d}, zeta),
		*(DirectedEdge(t, h, omega) for t, h in ((a, d), (c, a), (d, b))),
	]
	return Graph(4, edges, [alpha, beta, alpha, beta], Alphabets(2, 2, 1))


def labeled_simple() -> Graph:
	alpha, beta, zeta, xi = 0, 1, 0, 1
	edges = [
		UndirectedEdge({a, b}, zeta),
		UndirectedEdge({b, c}, xi),
		UndirectedEdge({c, d}, zeta),
	]
	return Graph(4, edges, [alpha, beta, alpha, beta], Alphabets(2, 2, 0))


EXAMPLES = {
	"simple": simple,
	"directed": directed,
	"mixed": mixed,
	"hypergraph": hypergraph,
	"multigraph": multigraph,
	"labeled_mixed": labeled_mixed,
	"labeled_simple": labeled_simple,
}
