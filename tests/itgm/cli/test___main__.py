"""Tests for src/itgm/cli/__main__.py."""

import subprocess
import sys

import itgm


def test_python_m_itgm_cli():
	done = subprocess.run(
		[sys.executable, "-m", "itgm.cli", "--version"],
		capture_output=True,
		text=True,
		check=False,
	)
	assert done.returncode == 0
	assert done.stdout.strip() == f"itgm {itgm.__version__}"
