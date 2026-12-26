"""Build script for the optional C++ extension ``itgm._core``.

All package metadata lives in ``pyproject.toml``. This file only describes the
C++ extension and makes it optional:

* If the extension compiles, ``itgm`` uses the C++ backend.
* If it fails to compile (no compiler, missing headers, ...), installation
  still succeeds and ``itgm`` falls back to its pure-Python backend.

Environment variables (read at build time):

* ``ITGM_FORCE_PURE=1``  -- do not try to build the extension at all.
* ``ITGM_REQUIRE_CPP=1`` -- make a failed extension build an installation error.

On macOS the extension targets macOS 10.15 or later (``std::filesystem`` needs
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

	setuptools compiles the files of one extension one after another.
	"""
	compile_all = compiler.compile
	# The Windows compiler sets itself up on first use; do it before the threads.
	if not getattr(compiler, "initialized", True):
		compiler.initialize()

	def compile_parallel(sources, *args, **kwargs):
		def compile_one(source):
			return compile_all([source], *args, **kwargs)

		with ThreadPoolExecutor(os.cpu_count()) as pool:
			return [obj for objs in pool.map(compile_one, sources) for obj in objs]

	compiler.compile = compile_parallel


class OptionalBuildExt(build_ext):
	"""``build_ext`` that compiles in parallel and makes the extension optional.

	Any failure becomes a warning unless C++ is required.
	"""

	def build_extensions(self):
		_compile_in_parallel(self.compiler)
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
			"WARNING: the itgm C++ extension could not be built:\n"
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
	sources = sorted(
		p.relative_to(ROOT).as_posix()
		for folder in (ROOT / "bindings", ROOT / "cpp" / "src")
		for p in folder.rglob("*.cpp")
	)
	return [
		Pybind11Extension(
			"itgm._core",
			sources=sources,
			include_dirs=["cpp/include"],
			define_macros=[("ITGM_VERSION_RAW", version)],
			cxx_std=17,
		)
	]


setup(ext_modules=_extensions(), cmdclass={"build_ext": OptionalBuildExt})
