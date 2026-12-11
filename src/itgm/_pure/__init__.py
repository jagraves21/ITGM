"""Pure-Python backend for itgm.

Every public function here has a C++ counterpart with the same name and
signature in the ``itgm._core`` extension module.
"""

from itgm._version import __version__


def version() -> str:
	"""Return the version of the backend."""
	return __version__
