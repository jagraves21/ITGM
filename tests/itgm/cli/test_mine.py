"""Tests for src/itgm/cli/mine.py."""

import argparse
from pathlib import Path

import pytest

from itgm.cli import mine as command
from itgm.codes import CodeConfig, EliasGamma
from itgm.compression import Mode
from itgm.io import read_dataset
from itgm.mining import Miner, mine, open_run
from itgm.mining.settings import DRAWS, ONE_AT_A_TIME
from tests.itgm.cli.run import doc_example, run

DATA = doc_example("compression-data")


def ok(*argv, **kwargs):
	r = run(["mine", *map(str, argv)], **kwargs)
	assert (r.status, r.err) == (0, "")
	return r.out


def fails(*argv, status=1):
	r = run(["mine", *map(str, argv)])
	assert (r.status, r.out) == (status, "")
	return r.err


def test_example():
	assert ok(DATA, "--top", 3) == (
		"L(D) = 201\n"
		"rank  pattern  size  instances  L(H)  L(D|H)  total  saved\n"
		"1     15       4     3          51    83      134    67\n"
		"2     11       3     3          43    112     155    46\n"
		"3     12       3     3          43    112     155    46\n"
		"searched up to size 5: no larger pattern has enough instances\n"
	)


RINGS = str(Path(__file__).parent / "examples" / "collection" / "rings.itgm")


def test_a_collection(tmp_path):
	assert ok(RINGS, "--top", 2, "--min-graphs", 2) == (
		"L(D) = 299\n"
		"rank  pattern  size  instances  graphs  L(H)  L(D|H)  total  saved\n"
		"1     17       5     2          2       47    209     256    43\n"
		"2     14       2     3          2       22    242     264    35\n"
		"searched up to size 6: no larger pattern has enough instances\n"
	)
	every = ok(RINGS, "--top", 100).splitlines()[2:-1]
	some = ok(RINGS, "--top", 100, "--min-graphs", 3).splitlines()[2:-1]
	assert 0 < len(some) < len(every)
	assert all(int(row.split()[4]) >= 3 for row in some)
	assert "graphs" not in ok(RINGS, "--graph", 0)
	assert "min_graphs is 5, but the data has 4 graphs" in fails(
		RINGS, "--min-graphs", 5
	)
	assert "min_graphs is 2, but the data has 1 graph" in fails(
		RINGS, "--graph", 0, "--min-graphs", 2
	)
	folder = tmp_path / "run"
	ok(RINGS, "-o", folder, "--max-disk", "20MB", "--min-graphs", 2)
	assert "cannot be given with --resume" in fails(
		"--resume", folder, "--min-graphs", 3
	)


def test_theoretical():
	out = ok(DATA, "--top", 1, "--theoretical", "--precision", 1)
	assert out.splitlines()[0] == "L(D) = 190.5"
	assert out.splitlines()[2].split()[-1] == "63.8"


def test_nothing_saves_bits():
	out = ok("-", stdin="itgm graph 1\ngraph 2\nu 0 1\n")
	assert out.splitlines()[1] == "no pattern saves bits"


def test_every_option_reaches_the_search(tmp_path):
	folder = tmp_path / "run"
	options = "--top 4 --max-size 3 --min-instances 3 --selection greedy"
	options += " --duplicates backward --automorphisms lookup --mode collapsing"
	options += " --save-instances all --extension-graph --combine --max-disk 20MB"
	options += " --multi --integer-code gamma --search beam --beam-width 7"
	ok(DATA, "-o", folder, *options.split())
	data = read_dataset(DATA)
	with open_run(folder) as saved:
		t = saved.settings.graph_type
		assert t.multi
		assert saved.settings.max_disk == 20_000_000
		assert (folder / "all.instances.bin").exists()
		names = DATA.removesuffix("itgm") + "labels"
		assert saved.label_maps == read_dataset(DATA, names).label_maps
		assert saved.result() == mine(
			data,
			top_k=4,
			max_size=3,
			min_instances=3,
			selection="greedy",
			duplicates="backward",
			automorphisms="lookup",
			mode=Mode.COLLAPSING,
			graph_type=t,
			config=CodeConfig(integer_code=EliasGamma()),
			save_instances="all",
			extension_graph=True,
			search="beam",
			beam_width=7,
		)


def test_a_beam_that_may_miss_better_patterns():
	line = "beam width 1: other patterns were not extended and may be better"
	assert ok(DATA, "--search", "beam", "--beam-width", 1).splitlines()[-1] == line
	assert "may be better" not in ok(DATA, "--search", "beam")
	assert "needs --search beam" in fails(DATA, "--beam-width", 3)


def test_how_many_patterns_are_scored_again(tmp_path):
	ok(DATA, "-o", tmp_path / "run", "--rescore", 3, "--max-size", 2)
	with open_run(tmp_path / "run") as saved:
		assert saved.settings.rescore == 3
	assert "must be" in fails(DATA, "--rescore", 0)
	message = "--rescore needs --selection two-stage"
	assert message in fails(DATA, "--rescore", 3, "--selection", "auto")


@pytest.mark.parametrize("search", ONE_AT_A_TIME)
def test_an_ordered_search(tmp_path, search):
	last = ok(DATA, "--search", search, "--max-patterns", 9).splitlines()[-1]
	assert last.endswith("it reached max_patterns 9")
	out = ok(DATA, "--search", search, "--max-size", 3).splitlines()
	assert out[-1] == "searched up to size 3: it reached max_size 3"
	folder = tmp_path / "run"
	out = ok(DATA, "--search", search, "--max-patterns", 9, "-o", folder)
	assert out.endswith(f"go on with: itgm mine --resume {folder} --max-patterns N\n")
	assert (
		"stopped: it reached max_patterns 9"
		in run(["results", "info", str(folder)]).out
	)
	assert "cannot be resumed with another max_size" in fails(
		"--resume", folder, "--max-size", 3
	)
	whole = ok(DATA, "--search", search, "--max-patterns", 20)
	assert ok("--resume", folder, "--max-patterns", 20).startswith(whole)
	assert "needs --search best-first" in fails(DATA, "--max-patterns", 3)


def test_a_random_search():
	how = (DATA, "--search", "random", "--max-patterns", 60)
	assert ok(*how) == ok(*how, "--seed", 0, "--draws", DRAWS)
	assert len({ok(*how, "--seed", seed) for seed in range(4)}) > 1
	assert "seed must be less than 2^64" in fails(*how, "--seed", 1 << 64)
	assert "draws must be an int >= 1, got 0" in fails(*how, "--draws", 0)
	assert "--draws needs --search random" in fails(DATA, "--draws", 3)
	assert "--seed needs --search random" in fails(DATA, "--seed", 3)


def test_initial_patterns(tmp_path):
	"""The names in the pattern's file are those of the data, in another order."""
	pattern, labels = tmp_path / "p.itgm", tmp_path / "p.labels"
	pattern.write_text("itgm graph 1\ngraph 2\nv 0 0\nv 1 1\nd 0 -> 1 : 0\n")
	labels.write_text(
		"itgm labels 1\n[vertex]\n0 γ\n1 α\n[undirected]\n0 ω\n[directed]\n0 τ\n",
		encoding="utf-8",
	)
	data = read_dataset(DATA)
	out = ok(DATA, "--initial-patterns", pattern, "--max-size", 2)
	result = mine(data, initial_patterns=read_dataset(pattern), max_size=2)
	assert result.sizes[1].patterns == 1
	assert f"{result.uncompressed}" in out.splitlines()[0]
	assert len(out.splitlines()) == 3 + len(result.patterns)
	folder = tmp_path / "run"
	with_stdin = ok(
		DATA,
		*("--initial-patterns", "-", "--pattern-from", "itgm", "--max-size", 2),
		*("--pattern-labels", labels, "-o", folder),
		stdin=pattern.read_text(),
	)
	assert with_stdin == out
	with open_run(folder) as saved:
		assert len(saved.initial_patterns) == 1


def test_initial_pattern_errors(tmp_path):
	pattern = tmp_path / "p.itgm"
	pattern.write_text("itgm graph 1\ngraph 2\nv 0 0\nv 1 1\n")
	assert "the initial pattern must be connected" in fails(
		DATA, "--initial-patterns", pattern
	)
	for option, value in [("from", "itgm"), ("labels", pattern), ("graph", 0)]:
		option = f"--pattern-{option}"
		assert f"{option} needs --initial-patterns" in fails(DATA, option, value)
	assert "--initial-patterns cannot be given with --resume" in fails(
		"--resume", tmp_path, "--initial-patterns", pattern
	)


def test_stopping_and_resuming(tmp_path):
	folder = tmp_path / "run"
	out = ok(DATA, "-o", folder, "--max-disk", 4000)
	assert f"go on with: itgm mine --resume {folder}" in out
	assert ok("--resume", folder, "--max-disk", "1MB") == ok(DATA)
	assert "is finished" in fails("--resume", folder)


def test_interrupting(tmp_path, monkeypatch):
	def interrupt(*args, **kwargs):
		raise KeyboardInterrupt

	monkeypatch.setattr(command, "mine", interrupt)
	assert fails(DATA) == "itgm mine: error: interrupted\n"
	err = fails(DATA, "-o", "x")
	assert err == "itgm mine: error: interrupted; go on with --resume x\n"


def test_warnings_are_printed(monkeypatch):
	def warn(*args, **kwargs):
		import warnings

		warnings.warn("careful", stacklevel=1)
		return mine(read_dataset(DATA), max_size=1)

	monkeypatch.setattr(command, "mine", warn)
	assert run(["mine", DATA]).err == "itgm mine: warning: careful\n"


def test_errors(tmp_path):
	assert "give a DATA file, or --resume" in fails()
	assert "DATA cannot be given with --resume" in fails(DATA, "--resume", tmp_path)
	assert "--top cannot be given" in fails("--resume", tmp_path, "--top", 3)
	assert "holds no saved run" in fails("--resume", tmp_path)
	assert "--extension-graph needs a folder" in fails(DATA, "--extension-graph")
	assert "top_k must be an int >= 1" in fails(DATA, "--top", 0)
	(tmp_path / "x").write_text("")
	assert "is not empty" in fails(DATA, "-o", tmp_path)
	assert "expected a size such as" in fails(DATA, "--max-disk", "lots", status=2)


@pytest.mark.parametrize(
	"text, value",
	[("12", 12), ("500MB", 5 * 10**8), ("1.5 gb", 15 * 10**8), ("2kb", 2000)],
)
def test_size_in_bytes(text, value):
	assert command.size_in_bytes(text) == value


@pytest.mark.parametrize("text", ["", "0", "-3", "GB", "nan", "inf", "3XB"])
def test_bad_sizes(text):
	with pytest.raises(argparse.ArgumentTypeError):
		command.size_in_bytes(text)


def test_a_search_with_functions_cannot_be_resumed(tmp_path):
	miner = Miner(read_dataset(DATA), output=tmp_path / "run", filter=lambda c: True)
	miner.step()
	r = run(["mine", "--resume", str(tmp_path / "run")])
	assert (r.status, r.out) == (1, "")
	assert "has a function for filter" in r.err
