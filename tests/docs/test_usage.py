"""Tests for docs/usage.md: every Python and command-line example runs as shown.

The ``pycon`` blocks run in order as one doctest session, and the ``console``
blocks run in order with the ``itgm`` tools in-process; each command's output
must match the lines under it. Both run in a temporary folder holding a copy of
``docs/examples``, so files the examples write do not land in the repository.
"""

import doctest
import re
import shlex
import shutil
from pathlib import Path

import pytest

from itgm.cli import COMMANDS
from itgm.cli import main as itgm_main
from tests.itgm.cli.run import run

DOCS = Path(__file__).parents[2] / "docs"
USAGE = (DOCS / "usage.md").read_text(encoding="utf-8")


def blocks(language: str) -> list[str]:
	return re.findall(rf"^```{language}\n(.*?)^```$", USAGE, re.M | re.S)


def commands() -> list[tuple[str, str]]:
	"""``(command line, expected output)`` pairs from the console blocks."""
	pairs = []
	for block in blocks("console"):
		for chunk in re.split(r"^\$ ", block, flags=re.M)[1:]:
			line, _, output = chunk.partition("\n")
			pairs.append((line, output))
	return pairs


@pytest.fixture
def workdir(tmp_path, monkeypatch):
	shutil.copytree(DOCS / "examples", tmp_path / "docs" / "examples")
	monkeypatch.chdir(tmp_path)
	return tmp_path


def test_there_are_examples():
	assert len(blocks("pycon")) >= 5
	assert len(commands()) >= 10


def test_python_examples(workdir):
	parser = doctest.DocTestParser()
	test = parser.get_doctest(
		"\n".join(blocks("pycon")), {}, "usage.md", str(DOCS / "usage.md"), 0
	)
	runner = doctest.DocTestRunner(optionflags=doctest.ELLIPSIS)
	runner.run(test)
	assert runner.summarize(verbose=False).failed == 0


def test_command_examples(workdir):
	for line, expected in commands():
		argv = shlex.split(line)
		if argv[0] == "itgm":
			main, argv = itgm_main, argv[1:]
		else:
			assert argv[0].startswith("itgm-"), line
			main, argv = COMMANDS[argv[0].removeprefix("itgm-")].main, argv[1:]
		r = run(argv, main=main)
		assert (r.status, r.err) == (0, ""), line
		assert r.out == expected, line


def test_codewords_match_encoding_md():
	"""Every codeword in usage.md is in encoding.md's table, without spaces."""
	from tests.docs.test_docs import documented_codewords

	documented = {bits.replace(" ", "") for _, bits, _ in documented_codewords()}
	shown = {
		out.strip()
		for line, out in commands()
		if line.startswith("itgm encode") and "--" not in line
	}
	shown |= set(re.findall(r"^'([01]+)'$", USAGE, re.M)) - {
		"0010000100001000110110010"  # the Elias gamma example
	}
	assert shown and shown <= documented
