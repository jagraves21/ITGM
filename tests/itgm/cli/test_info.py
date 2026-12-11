"""Tests for src/itgm/cli/info.py."""

from itgm import Dataset
from itgm.io import read_dataset, write_dataset
from tests.itgm.cli.run import example, run


def test_info_labeled_mixed():
	r = run(["info", example("labeled-mixed")])
	assert r.status == 0
	assert r.out == (
		"graphs     1\n"
		"vertices   4\n"
		"edges      3 undirected, 3 directed\n"
		"alphabets  2,2,1\n"
		"type       --mixed --vertex-labels single --undirected-labels single "
		"--directed-labels single\n"
	)


def test_info_simple():
	r = run(["info", example("path")])
	assert r.out.splitlines()[-1] == "type       simple (no flags)"


def test_info_dataset(tmp_path):
	g = read_dataset(example("path"))[0]
	h = read_dataset(example("directed"))[0]
	path = tmp_path / "d.itgm"
	write_dataset(Dataset([g, h]), path)
	lines = run(["info", str(path)]).out.splitlines()
	assert lines[0] == "graphs     2"
	assert lines[1] == f"vertices   {g.num_vertices + h.num_vertices}"
	assert lines[-1] == "type       --mixed"
