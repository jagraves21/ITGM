"""Settings that the sender and receiver of a graph code agree on in advance."""

from __future__ import annotations

from dataclasses import dataclass, field

from itgm.codes.canonical import CANONICAL_FORMS
from itgm.codes.integers import EliasDelta, IntegerCode
from itgm.codes.matrix import CountCode, KMinusNPlus1
from itgm.errors import CodeError


@dataclass(frozen=True)
class CodeConfig:
	"""Choices inside the graph codes that can be swapped without other changes.

	``count_code`` picks the integer sent for the number of 1s in each incidence
	matrix; see :mod:`itgm.codes.matrix`. ``integer_code`` writes every integer
	a graph code sends (vertex and edge counts, the count code's value and the
	label-set bounds): ``EliasDelta()`` (default), ``EliasGamma()`` (the thesis)
	or ``EliasOmega()``; see :mod:`itgm.codes.integers`. ``canonical_form``
	picks the vertex and edge order the encoder uses: ``"refined"`` (fast) or
	``"lexmin"`` (the thesis's form, small graphs only); see
	:mod:`itgm.codes.canonical`. The decoder reads either, and codeword lengths
	do not depend on it.
	"""

	count_code: CountCode = field(default_factory=KMinusNPlus1)
	canonical_form: str = "refined"
	integer_code: IntegerCode = field(default_factory=EliasDelta)

	def __post_init__(self) -> None:
		if not isinstance(self.count_code, CountCode):
			raise CodeError(f"count_code must be a CountCode, got {self.count_code!r}")
		if not isinstance(self.integer_code, IntegerCode):
			raise CodeError(
				f"integer_code must be an IntegerCode, got {self.integer_code!r}"
			)
		if self.canonical_form not in CANONICAL_FORMS:
			raise CodeError(
				f"canonical_form must be one of {CANONICAL_FORMS}, "
				f"got {self.canonical_form!r}"
			)
