"""Build script for the optional C++ extensions ``itgm._core`` and ``itgad._core``.

All package metadata lives in ``pyproject.toml``. This file only describes the
C++ extensions and makes them optional:

* If the extensions compile, ``itgm`` and ``itgad`` use the C++ backend.
* If they fail to compile (no compiler, missing headers, ...), installation
  still succeeds and the packages fall back to their pure-Python backends.

Environment variables (read at build time):

* ``ITGM_FORCE_PURE=1``  -- do not try to build the extensions at all.
* ``ITGM_REQUIRE_CPP=1`` -- make a failed extension build an installation error.
* ``ITGM_WARNINGS_AS_ERRORS=1`` -- make a compiler warning fail the build. It is off by
  default, so that a warning of a compiler we have not tried does not cost a user the
  C++ backend.

On macOS the extensions target macOS 10.15 or later (``std::filesystem`` needs
it), unless ``MACOSX_DEPLOYMENT_TARGET`` already names a later version.
"""

import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from setuptools import setup
from setuptools.command.build_ext import build_ext

ROOT = Path(__file__).parent.resolve()


def _env_flag(name: str) -> bool:
	return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


FORCE_PURE = _env_flag("ITGM_FORCE_PURE")
REQUIRE_CPP = _env_flag("ITGM_REQUIRE_CPP")

if FORCE_PURE and REQUIRE_CPP:
	sys.exit("ITGM_FORCE_PURE and ITGM_REQUIRE_CPP cannot both be set.")

WARNINGS_AS_ERRORS = _env_flag("ITGM_WARNINGS_AS_ERRORS")

# The same lists as in cpp/CMakeLists.txt.
WARNINGS = """
	-Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wsign-conversion -Wdouble-promotion
	-Wformat=2 -Wcast-align -Wcast-qual -Wold-style-cast -Wnon-virtual-dtor
	-Woverloaded-virtual -Wundef -Wextra-semi -Wimplicit-fallthrough
	-Wzero-as-null-pointer-constant -Wredundant-decls
""".split()

INCLUDE = "cpp/include"

MACOS_MIN = (10, 15)


def _macos_target() -> None:
	"""Raise MACOSX_DEPLOYMENT_TARGET to MACOS_MIN; python.org builds use 10.13."""
	current = os.environ.get("MACOSX_DEPLOYMENT_TARGET", "")
	try:
		version = tuple(int(x) for x in current.split("."))
	except ValueError:
		version = ()
	if version < MACOS_MIN:
		os.environ["MACOSX_DEPLOYMENT_TARGET"] = ".".join(map(str, MACOS_MIN))


if sys.platform == "darwin":
	_macos_target()


def _compile_in_parallel(compiler) -> None:
	"""Make ``compiler.compile`` compile its source files at the same time.

	setuptools compiles the files of one extension one after another. A file that two
	extensions share is compiled once.
	"""
	compile_all = compiler.compile
	# The Windows compiler sets itself up on first use; do it before the threads.
	if not getattr(compiler, "initialized", True):
		compiler.initialize()

	compiled = {}

	def compile_parallel(sources, *args, **kwargs):
		def compile_one(source):
			if source not in compiled:
				compiled[source] = compile_all([source], *args, **kwargs)
			return compiled[source]

		with ThreadPoolExecutor(os.cpu_count()) as pool:
			return [obj for objs in pool.map(compile_one, sources) for obj in objs]

	compiler.compile = compile_parallel


def _warning_flags(compiler, headers: list[str]) -> list[str]:
	"""The compiler's flags for warnings about our code, but not about the ``headers``
	of Python and pybind11 (folders)."""
	if compiler.compiler_type == "msvc":
		flags = ["/W4", "/permissive-", "/external:anglebrackets", "/external:W0"]
		return flags + ["/WX"] * WARNINGS_AS_ERRORS
	system = [flag for folder in headers for flag in ("-isystem", folder)]
	return [*WARNINGS, *["-Werror"] * WARNINGS_AS_ERRORS, *system]


class OptionalBuildExt(build_ext):
	"""``build_ext`` that compiles in parallel and makes the extensions optional.

	Any failure becomes a warning unless C++ is required.
	"""

	def build_extensions(self):
		_compile_in_parallel(self.compiler)
		for ext in self.extensions:
			headers = [d for d in ext.include_dirs if d != INCLUDE] + self.include_dirs
			ext.extra_compile_args += _warning_flags(self.compiler, headers)
		super().build_extensions()

	def run(self):
		try:
			super().run()
		except Exception as exc:  # noqa: BLE001 - any failure means "fall back"
			self._fallback(exc)

	def build_extension(self, ext):
		try:
			super().build_extension(ext)
		except Exception as exc:  # noqa: BLE001
			self._fallback(exc)

	def _fallback(self, exc: Exception) -> None:
		if REQUIRE_CPP:
			raise exc
		bar = "*" * 72
		print(
			f"\n{bar}\n"
			"WARNING: an itgm C++ extension could not be built:\n"
			f"    {type(exc).__name__}: {exc}\n"
			"itgm will be installed with its pure-Python backend, which is slower.\n"
			"Set ITGM_REQUIRE_CPP=1 to turn this warning into an error.\n"
			f"{bar}\n",
			file=sys.stderr,
		)


def _extensions():
	if FORCE_PURE:
		return []
	try:
		from pybind11.setup_helpers import Pybind11Extension
	except ImportError as exc:
		if REQUIRE_CPP:
			raise
		print(f"WARNING: pybind11 unavailable ({exc}); building pure Python only.")
		return []

	version = (ROOT / "VERSION").read_text().strip()

	def sources(pattern):
		return sorted(p.relative_to(ROOT).as_posix() for p in ROOT.glob(pattern))

	itgm = sources("cpp/src/itgm/**/*.cpp")
	extensions = {
		"itgm._core": sources("bindings/*.cpp") + itgm,
		"itgad._core": sources("bindings/itgad/*.cpp")
		+ sources("cpp/src/itgad/**/*.cpp")
		+ itgm,
	}
	return [
		Pybind11Extension(
			name,
			sources=files,
			include_dirs=[INCLUDE],
			# The same for all, since they share the compiled files of itgm.
			define_macros=[("ITGM_VERSION_RAW", version)],
			cxx_std=17,
		)
		for name, files in extensions.items()
	]


setup(ext_modules=_extensions(), cmdclass={"build_ext": OptionalBuildExt})
