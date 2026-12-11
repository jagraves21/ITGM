"""Exceptions raised by itgm."""


class GraphError(ValueError):
	"""A graph, label alphabet or dataset is malformed."""


class GraphTypeError(GraphError):
	"""A graph breaks a required :class:`~itgm.graphs.graph_type.GraphType`."""
