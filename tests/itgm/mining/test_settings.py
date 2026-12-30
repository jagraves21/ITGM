"""Tests for src/itgm/mining/settings.py."""

from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from itgm import Directedness, GraphType, Labeling
from itgm.codes import COUNT_CODES, INTEGER_CODES, CodeConfig
from itgm.codes.matrix import CountCode
from itgm.compression import Mode
from itgm.errors import FormatError, MiningError
from itgm.mining import Settings
from itgm.mining.duplicates import CHECKS
from itgm.mining.places import AUTOMORPHISMS
from itgm.mining.scoring import SELECTIONS
from itgm.mining.settings import (
	BEAM_WIDTH,
	DRAWS,
	FIRST_RESCORE,
	MAX_DRAWS,
	MAX_PATTERNS,
	ONE_AT_A_TIME,
	RESCORE,
	SAVE_INSTANCES,
)

PLAIN = Settings(GraphType())
flags, limits = st.booleans(), st.none() | st.integers(1, 10**12)


@given(
	st.builds(
		Settings,
		graph_type=st.builds(
			GraphType,
			st.sampled_from(Directedness),
			*[flags] * 3,
			*[st.sampled_from(Labeling)] * 3,
		),
		top_k=st.integers(1, 99),
		min_instances=st.integers(1, 99),
		duplicates=st.sampled_from(list(CHECKS)),
		automorphisms=st.sampled_from(AUTOMORPHISMS),
		selection=st.sampled_from(SELECTIONS),
		mode=st.sampled_from(Mode),
		config=st.builds(
			CodeConfig,
			st.sampled_from(COUNT_CODES),
			st.sampled_from(["refined", "lexmin"]),
			st.sampled_from(INTEGER_CODES),
		),
		theoretical=flags,
		save_instances=st.sampled_from(SAVE_INSTANCES),
		extension_graph=flags,
		max_size=limits,
		max_disk=limits,
		combine=flags,
	)
)
def test_settings_read_back(settings):
	assert Settings.parse(settings.values()) == settings


@pytest.mark.parametrize("width", [None, 1, 10**12])
def test_a_beam_reads_back(width):
	beam = replace(PLAIN, search="beam", beam_width=width)
	assert beam.beam_width == (width or BEAM_WIDTH)
	assert Settings.parse(beam.values()) == beam
	assert beam.run_number("data") != PLAIN.run_number("data")
	# Folders of breadth-first searches look the same as before there were others.
	assert not {"search", "beam-width"} & PLAIN.values().keys()


@pytest.mark.parametrize("search", ONE_AT_A_TIME)
def test_an_ordered_search_reads_back(search):
	usual = replace(PLAIN, search=search)
	assert usual.max_patterns == MAX_PATTERNS
	sized = replace(PLAIN, search=search, max_size=3)
	assert sized.max_patterns is None
	few = replace(PLAIN, search=search, max_patterns=7)
	for s in (usual, sized, few):
		assert Settings.parse(s.values()) == s
		assert "beam-width" not in s.values()
		assert s.run_number("data") == usual.run_number("data")
	assert usual.run_number("data") != PLAIN.run_number("data")
	assert "max-patterns" not in PLAIN.values()


def test_a_random_search_reads_back():
	usual = replace(PLAIN, search="random")
	assert (usual.draws, usual.seed) == (DRAWS, 0)
	assert replace(PLAIN, search="random", draws=DRAWS, seed=0) == usual
	most = replace(PLAIN, search="random", draws=MAX_DRAWS, seed=2**64 - 1)
	for s in (usual, most):
		assert Settings.parse(s.values()) == s
	assert most.run_number("data") != usual.run_number("data")
	other = replace(PLAIN, search="best-first")
	assert not {"draws", "seed"} & {*PLAIN.values(), *other.values()}


def test_how_many_patterns_are_scored_again():
	assert PLAIN.rescore == RESCORE
	assert PLAIN.values()["rescore"] == str(RESCORE)
	for width, usual in (None, 2 * BEAM_WIDTH), (3, RESCORE), (70, 140):
		beam = Settings(GraphType(), search="beam", beam_width=width)
		assert beam.rescore == usual
		assert Settings.parse(beam.values()) == beam
	more = replace(PLAIN, rescore=70)
	assert Settings.parse(more.values()) == more
	assert more.run_number("data") != PLAIN.run_number("data")
	# Folders look the same as before there was the setting, and go on as they began.
	before = replace(PLAIN, rescore=FIRST_RESCORE)
	assert "rescore" not in before.values()
	assert Settings.parse(before.values()) == before
	for one_stage in (
		replace(PLAIN, selection="auto", rescore=None),
		replace(PLAIN, search="branch-and-bound", rescore=None),
	):
		assert one_stage.rescore is None
		assert "rescore" not in one_stage.values()
		assert Settings.parse(one_stage.values()) == one_stage


def test_the_run_number():
	number = PLAIN.run_number("data")
	assert 0 <= number < 1 << 64
	limits = replace(PLAIN, max_size=3, max_disk=10, combine=True)
	assert limits.run_number("data") == number
	assert PLAIN.run_number("other") != number
	assert replace(PLAIN, top_k=11).run_number("data") != number


def test_initial_patterns():
	some = replace(PLAIN, initial_patterns=True)
	assert "initial-patterns" not in PLAIN.values()
	assert some.values()["initial-patterns"] == "yes"
	assert Settings.parse(some.values()) == some
	numbers = {some.run_number("data", text) for text in ("one", "two")}
	assert len(numbers | {PLAIN.run_number("data")}) == 3


@pytest.mark.parametrize(
	"change, message",
	[
		({"mode": None}, "missing or unknown: 'mode'"),
		({"hyper": "maybe"}, "missing or unknown: 'maybe'"),
		({"top-k": "x"}, "a setting is wrong"),
		({"top-k": "0"}, "top_k must be an int >= 1"),
	],
)
def test_damaged_settings(change, message):
	values = {k: v for k, v in {**PLAIN.values(), **change}.items() if v is not None}
	with pytest.raises(FormatError, match=message):
		Settings.parse(values)


def test_a_code_of_your_own_cannot_be_saved():
	class Mine(CountCode):
		pass

	with pytest.raises(MiningError, match="cannot be saved"):
		replace(PLAIN, config=CodeConfig(Mine())).values()


def test_bad_values():
	for how, message in (
		({"save_instances": "some"}, "unknown save_instances 'some'"),
		({"max_disk": 0}, "max_disk must be an int >= 1"),
		({"search": "deep"}, "unknown search 'deep'.*'breadth-first', 'beam'"),
		({"search": "beam", "beam_width": 0}, "beam_width must be an int >= 1"),
		({"beam_width": 5}, 'only for search="beam"'),
		({"rescore": 0}, "rescore must be an int >= 1, got 0"),
		({"rescore": 5, "selection": "auto"}, 'only for selection="two-stage"'),
		({"rescore": 5, "search": "branch-and-bound"}, "search cannot have rescore"),
		({"max_patterns": 5}, "only for a depth-first, best-first or random search"),
		({"search": "beam", "max_patterns": 5}, "max_patterns is only for"),
		({"search": "best-first", "beam_width": 5}, "beam_width is only for"),
		({"search": "best-first", "max_patterns": 0}, "max_patterns must be an int"),
		({"draws": 5}, 'draws is only for search="random"'),
		({"search": "best-first", "seed": 5}, 'seed is only for search="random"'),
		({"search": "random", "draws": 0}, "draws must be an int >= 1"),
		({"search": "random", "draws": 1001}, "draws must be at most 1000, got 1001"),
		({"search": "random", "seed": -1}, "seed must be an int >= 0"),
		({"search": "random", "seed": 1 << 64}, "seed must be less than 2.64"),
	):
		with pytest.raises(MiningError, match=message):
			replace(PLAIN, **how)
