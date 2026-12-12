"""The shared test vectors are up to date with the Python implementation.

Each JSON file written by ``make_vectors`` is rebuilt and compared with the file in
the repository. A failure means the Python code changed what it computes; if the
change is intended, regenerate the files with ``python -m tests.vectors.make_vectors``
and check that the C++ tests still pass.
"""

import json

import pytest

from tests.vectors import make_vectors


@pytest.mark.parametrize("name", sorted(make_vectors.FILES))
def test_vectors_are_current(name):
	stored = json.loads((make_vectors.VECTORS / name).read_text(encoding="utf-8"))
	built = json.loads(make_vectors.dumps(make_vectors.FILES[name]()))
	assert built == stored, (
		f"{name} is out of date; run python -m tests.vectors.make_vectors"
	)
