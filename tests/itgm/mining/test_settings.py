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
from itgm.mining.settings import SAVE_INSTANCES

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


def test_the_run_number():
	number = PLAIN.run_number("data")
	assert 0 <= number < 1 << 64
	limits = replace(PLAIN, max_size=3, max_disk=10, combine=True)
	assert limits.run_number("data") == number
	assert PLAIN.run_number("other") != number
	assert replace(PLAIN, top_k=11).run_number("data") != number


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
	):
		with pytest.raises(MiningError, match=message):
			replace(PLAIN, **how)
