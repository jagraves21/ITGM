"""Tests for src/itgm/cli/formats.py."""

import pytest

from itgm.cli.formats import FORMATS, detect
from itgm.errors import GraphError
from itgm.io import read_dataset
from tests.itgm.cli.run import EXAMPLES, example, run


@pytest.mark.parametrize(
	("path", "name"),
	[
		("a.itgm", "itgm"),
		("a.g", "subdue"),
		("a.gspan", "gspan"),
		("a.edges", "edgelist"),
		("a.TSV", "edgelist"),
		("a.csv", "edgelist"),
		("a.graphml", "graphml"),
		("a.gml", "gml"),
		("-", "itgm"),
	],
)
def test_detect_by_extension(path, name):
	assert detect(path, None).name == name


def test_detect_folder_is_tu(tmp_path):
	assert detect(str(tmp_path), None).name == "tu"


def test_detect_explicit_name_wins():
	assert detect("a.txt", "edgelist").name == "edgelist"


def test_detect_unknown_extension():
	with pytest.raises(GraphError, match="use --from"):
		detect("a.txt", None)
	with pytest.raises(GraphError, match="use --to"):
		detect("a.txt", None, writing=True)


def test_tu_is_read_only_and_needs_a_folder():
	with pytest.raises(GraphError, match="can only be read"):
		detect("out", "tu", writing=True)
	with pytest.raises(GraphError, match="reads a folder"):
		detect("-", "tu")


def test_every_format_has_a_name_and_only_tu_has_no_extension():
	assert {n for n, f in FORMATS.items() if not f.extensions} == {"tu"}


def test_labels_beside_an_itgm_file_are_read():
	r = run(["convert", example("labeled-path"), "-", "--to", "subdue"])
	assert r.status == 0
	assert "v 1 A" in r.out


def test_labels_option_overrides(tmp_path):
	other = tmp_path / "other.labels"
	other.write_text("itgm labels 1\n[vertex]\n0 P\n1 Q\n", encoding="utf-8")
	r = run(
		[
			"convert",
			example("labeled-path"),
			"-",
			"--to",
			"subdue",
			"--labels",
			str(other),
		]
	)
	assert "v 1 P" in r.out


def test_labels_option_needs_an_itgm_input(tmp_path):
	g = tmp_path / "a.g"
	run(["convert", example("path"), str(g)])
	r = run(["convert", str(g), "-", "--labels", str(EXAMPLES / "labeled-path.labels")])
	assert r.status == 1
	assert "--labels applies only to an itgm input" in r.err


def test_itgm_output_gets_a_labels_file_when_there_are_names(tmp_path):
	out = tmp_path / "out.itgm"
	assert run(["convert", example("labeled-path"), str(out)]).status == 0
	assert (tmp_path / "out.labels").is_file()
	assert read_dataset(out, tmp_path / "out.labels") == read_dataset(
		example("labeled-path"), EXAMPLES / "labeled-path.labels"
	)
	plain = tmp_path / "plain.itgm"
	run(["convert", example("path"), str(plain)])
	assert not (tmp_path / "plain.labels").exists()


def test_out_labels_needs_an_itgm_output(tmp_path):
	r = run(["convert", example("path"), str(tmp_path / "a.g"), "--out-labels", "x"])
	assert r.status == 1
	assert "--out-labels applies only to an itgm output" in r.err


def test_stdin(tmp_path):
	text = (EXAMPLES / "path.itgm").read_text(encoding="utf-8")
	r = run(["convert", "-", "-"], stdin=text)
	assert (r.status, r.out) == (0, text)
