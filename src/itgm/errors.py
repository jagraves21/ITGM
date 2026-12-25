"""Exceptions raised by itgm."""


class GraphError(ValueError):
	"""A graph, label alphabet or dataset is malformed."""


class GraphTypeError(GraphError):
	"""A graph breaks a required :class:`~itgm.graphs.graph_type.GraphType`."""


class FormatError(GraphError):
	"""A file or other input in a graph or label-map format is malformed."""


class CodeError(ValueError):
	"""A value cannot be encoded, or a code is used outside its domain."""


class DecodeError(CodeError):
	"""A bit string is not a valid codeword (truncated, out of range, or invalid)."""


class CompressionError(ValueError):
	"""Instances, a pattern or a compressed graph do not fit the compression."""


class MiningError(ValueError):
	"""A mining option is invalid, or a search cannot be finished."""


class DiskError(MiningError):
	"""A search reached its disk limit, or could not write to its folder."""
