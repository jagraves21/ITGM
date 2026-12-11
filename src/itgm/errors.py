"""Exceptions raised by itgm."""


class GraphError(ValueError):
	"""A graph, label alphabet or dataset is malformed."""


class GraphTypeError(GraphError):
	"""A graph does not satisfy a required :class:`~itgm.graph_type.GraphType`."""
