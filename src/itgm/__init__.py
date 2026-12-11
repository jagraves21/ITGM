"""ITGM: Information-Theoretic Graph Mining.

The attribute :data:`backend` reports which implementation is active:
``"cpp"`` for the compiled extension or ``"python"`` for the pure-Python
fallback. See :mod:`itgm._backend` for how it is chosen.
"""

from itgm import _backend
from itgm._version import __version__

backend, _impl = _backend.select()

__all__ = ["__version__", "backend"]
