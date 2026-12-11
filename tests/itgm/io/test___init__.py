"""Tests for src/itgm/io/__init__.py."""

import sys

import itgm.io


def test_public_names_are_exported():
	for name in itgm.io.__all__:
		assert hasattr(itgm.io, name), name


def test_importing_io_does_not_import_networkx():
	# networkx may already be loaded by another test, so check a fresh process.
	import subprocess

	code = "import itgm.io, sys; print('networkx' in sys.modules)"
	out = subprocess.run(
		[sys.executable, "-c", code], capture_output=True, text=True, check=True
	)
	assert out.stdout.strip() == "False"
