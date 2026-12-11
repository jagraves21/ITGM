"""Package version, read from the installed distribution metadata."""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _dist_version

try:
	__version__: str = _dist_version("itgm")
except PackageNotFoundError:  # pragma: no cover - running from an uninstalled tree
	__version__ = "0+unknown"
