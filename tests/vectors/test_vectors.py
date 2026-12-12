"""The shared test vectors are up to date with the Python implementation.

Each JSON file written by ``make_vectors`` is rebuilt and compared with the file in
the repository. A failure means the Python code changed what it computes; if the
change is intended, regenerate the files with ``python -m tests.vectors.make_vectors``
and check that the C++ tests still pass.

Theoretical lengths above n = 1024 come from ``math.lgamma``, which uses the
platform's C library, so they are compared to 11 significant digits, as the C++
tests compare them; everything else must match exactly.
"""

import json
import math

import pytest

from tests.vectors import make_vectors


def same(built, stored, where="") -> None:
	if isinstance(stored, float) or isinstance(built, float):
		assert math.isclose(built, stored, rel_tol=1e-11, abs_tol=1e-8), where
	elif isinstance(stored, dict):
		assert isinstance(built, dict) and built.keys() == stored.keys(), where
		for key in stored:
			same(built[key], stored[key], f"{where}/{key}")
	elif isinstance(stored, list):
		assert isinstance(built, list) and len(built) == len(stored), where
		for i, (b, s) in enumerate(zip(built, stored, strict=True)):
			same(b, s, f"{where}/{i}")
	else:
		assert built == stored, where


@pytest.mark.parametrize("name", sorted(make_vectors.FILES))
def test_vectors_are_current(name):
	stored = json.loads((make_vectors.VECTORS / name).read_text(encoding="utf-8"))
	built = json.loads(make_vectors.dumps(make_vectors.FILES[name]()))
	same(
		built,
		stored,
		f"{name} is out of date; run python -m tests.vectors.make_vectors: ",
	)
