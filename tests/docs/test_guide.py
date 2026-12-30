"""Tests for docs/guide/: every Python and command-line example runs as shown.

In each guide page, the ``pycon`` blocks run in order as one doctest session,
and the ``console`` blocks run in order with ``itgm`` and ``itgad`` in-process; each
command's output must match the lines under it. Each page runs in a temporary
folder holding a copy of ``docs/examples``, so files the examples write do not
land in the repository.
"""

import doctest
import re
import shlex
import shutil
from pathlib import Path

import pytest

from itgad.cli import main as itgad_main
from itgm.cli import COMMANDS
from itgm.cli import main as itgm_main
from tests.docs.test_docs import documented_codewords
from tests.itgm.cli.run import run

DOCS = Path(__file__).parents[2] / "docs"
GUIDE = sorted((DOCS / "guide").glob("*.md"))
PAGES = pytest.mark.parametrize("page", GUIDE, ids=lambda p: p.name)


def blocks(page: Path, language: str) -> list[str]:
	text = page.read_text(encoding="utf-8")
	return re.findall(rf"^```{language}\n(.*?)^```$", text, re.M | re.S)


def commands(page: Path) -> list[tuple[str, str]]:
	"""``(command line, expected output)`` pairs from the console blocks."""
	pairs = []
	for block in blocks(page, "console"):
		for chunk in re.split(r"^\$ ", block, flags=re.M)[1:]:
			line, _, output = chunk.partition("\n")
			pairs.append((line, output))
	return pairs


@pytest.fixture
def workdir(tmp_path, monkeypatch):
	shutil.copytree(DOCS / "examples", tmp_path / "docs" / "examples")
	monkeypatch.chdir(tmp_path)
	return tmp_path


def test_the_guide_has_examples():
	names = {p.name for p in GUIDE}
	assert {"python.md", "command-line.md", "file-formats.md"} <= names
	assert len(blocks(DOCS / "guide" / "python.md", "pycon")) >= 5
	assert len(commands(DOCS / "guide" / "command-line.md")) >= 10


@PAGES
def test_python_examples(page, workdir):
	text = "\n".join(blocks(page, "pycon"))
	test = doctest.DocTestParser().get_doctest(text, {}, page.name, str(page), 0)
	runner = doctest.DocTestRunner(optionflags=doctest.ELLIPSIS)
	runner.run(test)
	assert runner.summarize(verbose=False).failed == 0


@PAGES
def test_command_examples(page, workdir):
	for line, expected in commands(page):
		argv = shlex.split(line)
		if argv[0] == "itgm":
			main, argv = itgm_main, argv[1:]
		elif argv[0] == "itgad":
			main, argv = itgad_main, argv[1:]
		else:
			assert argv[0].startswith("itgm-"), line
			main, argv = COMMANDS[argv[0].removeprefix("itgm-")].main, argv[1:]
		r = run(argv, main=main)
		assert (r.status, r.err) == (0, ""), line
		assert r.out == expected, line


@PAGES
def test_codewords_match_the_theory(page):
	"""Default-code codewords in the guide are in theory/encoding.md's table."""
	documented = {bits.replace(" ", "") for _, bits, _ in documented_codewords()}
	shown = {
		out.strip()
		for line, out in commands(page)
		if line.startswith("itgm encode") and "--" not in line
	}
	text = "\n".join(blocks(page, "pycon"))
	shown |= set(re.findall(r"^'([01]+)'$", text, re.M))
	shown.discard("0011000110001100100001000010110110111101")  # the Elias gamma example
	assert shown <= documented


def test_cpp_examples_are_the_files_the_cpp_tests_run():
	"""cpp.md shows each docs/guide/cpp/<name>.cpp and its output <name>.txt.

	The C++ tests build and run the files and compare the output with the .txt.
	"""
	page = DOCS / "guide" / "cpp.md"
	text = page.read_text(encoding="utf-8")
	names = re.findall(r"^\[`(\w+)\.cpp`\]\(cpp/\1\.cpp\):$", text, re.M)
	files = sorted(p.stem for p in (DOCS / "guide" / "cpp").glob("*.cpp"))
	assert sorted(names) == files
	assert len(names) >= 4
	sources, outputs = blocks(page, "cpp"), blocks(page, "text")
	assert len(sources) == len(outputs) == len(names)
	folder = DOCS / "guide" / "cpp"
	for name, source, output in zip(names, sources, outputs, strict=True):
		assert source == (folder / f"{name}.cpp").read_text(encoding="utf-8"), name
		assert output == (folder / f"{name}.txt").read_text(encoding="utf-8"), name
