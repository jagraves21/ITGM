"""Tests for src/itgm/cli/options.py."""

import argparse
import itertools

import pytest

from itgm import Alphabets, Dataset, Directedness, GraphType, Labeling
from itgm.cli.options import (
	add_code_options,
	add_type_options,
	code_alphabets,
	config_from_args,
	parse_alphabets,
	select_graphs,
	type_flags,
	type_from_args,
)
from itgm.codes import CodeConfig, EliasGamma, K
from itgm.errors import GraphError
from itgm.io import read_dataset
from tests.itgm.cli.run import example


def _type_args(argv):
	p = argparse.ArgumentParser()
	add_type_options(p, "a simple graph")
	return p.parse_args(argv)


def _all_types():
	for d, h, m, lo, v, u, a in itertools.product(
		Directedness, *[[False, True]] * 3, *[list(Labeling)] * 3
	):
		yield GraphType(d, h, m, lo, v, u, a)


def test_no_flags_keep_the_base():
	base = GraphType(Directedness.MIXED, vertex_labeling=Labeling.SINGLE)
	assert type_from_args(_type_args([]), base, True) == base


def test_flags_turn_features_on():
	args = _type_args(["--multi", "--loops", "--vertex-labels", "single"])
	t = type_from_args(args, GraphType.simple(), True)
	assert t == GraphType(multi=True, loops=True, vertex_labeling=Labeling.SINGLE)


def test_flags_never_lower_the_base():
	base = GraphType(hyper=True, vertex_labeling=Labeling.MULTI)
	t = type_from_args(_type_args(["--vertex-labels", "single"]), base, True)
	assert t == base


def test_directed_with_and_without_undirected_edges():
	args = _type_args(["--directed"])
	simple = GraphType.simple()
	assert type_from_args(args, simple, True).directedness is Directedness.MIXED
	assert type_from_args(args, simple, False).directedness is Directedness.DIRECTED


def test_mixed_and_general():
	assert type_from_args(_type_args(["--mixed"]), GraphType.simple(), False) == (
		GraphType(Directedness.MIXED)
	)
	assert type_from_args(_type_args(["--general"]), GraphType.simple(), False) == (
		GraphType.general()
	)


def test_type_flags_examples():
	assert type_flags(GraphType.simple()) == []
	t = GraphType(Directedness.MIXED, multi=True, vertex_labeling=Labeling.SINGLE)
	assert type_flags(t) == ["--mixed", "--multi", "--vertex-labels", "single"]


def test_type_flags_rebuild_every_type():
	for t in _all_types():
		args = _type_args(type_flags(t))
		assert type_from_args(args, GraphType.simple(), False) == t


def test_parse_alphabets():
	assert parse_alphabets("2,0,1") == Alphabets(2, 0, 1)
	for bad in ["2,0", "a,b,c", "1,2,3,4", "-1,0,0", ""]:
		with pytest.raises(argparse.ArgumentTypeError):
			parse_alphabets(bad)


def test_code_alphabets_give_new_labeled_parts_one_label():
	data = read_dataset(example("path"))
	t = GraphType(vertex_labeling=Labeling.SINGLE, undirected_labeling=Labeling.MULTI)
	assert code_alphabets(data, t) == Alphabets(1, 1, 0)
	assert code_alphabets(data, GraphType.simple()) == Alphabets(0, 0, 0)


def test_code_options():
	p = argparse.ArgumentParser()
	add_code_options(p, canonical=True)
	assert config_from_args(p.parse_args([])) == CodeConfig()
	args = p.parse_args(
		["--integer-code", "gamma", "--count-code", "k", "--canonical", "lexmin"]
	)
	assert config_from_args(args) == CodeConfig(
		count_code=K(), canonical_form="lexmin", integer_code=EliasGamma()
	)


def test_code_options_without_canonical():
	p = argparse.ArgumentParser()
	add_code_options(p, canonical=False)
	with pytest.raises(SystemExit):
		p.parse_args(["--canonical", "lexmin"])
	assert config_from_args(p.parse_args([])) == CodeConfig()


def test_select_graphs():
	data = read_dataset(example("path"))
	collection = Dataset([data[0], data[0]])
	assert [i for i, _ in select_graphs(collection, None)] == [0, 1]
	assert [i for i, _ in select_graphs(collection, 1)] == [1]
	with pytest.raises(GraphError, match="out of range: the input has 2 graphs"):
		select_graphs(collection, 2)
