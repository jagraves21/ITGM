"""Exceptions raised by itgm."""


class GraphError(ValueError):
	"""A graph, label alphabet or dataset is malformed."""


class GraphTypeError(GraphError):
	"""A graph breaks a required :class:`~itgm.graphs.graph_type.GraphType`."""


class FormatError(GraphError):
	"""A file or other input in a graph or label-map format is malformed."""
