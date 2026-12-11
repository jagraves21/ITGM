"""Settings that the sender and receiver of a graph code agree on in advance."""

from __future__ import annotations

from dataclasses import dataclass, field

from itgm.codes.canonical import CANONICAL_FORMS
from itgm.codes.matrix import CountCode, GammaKMinusNPlus1
from itgm.errors import CodeError


@dataclass(frozen=True)
class CodeConfig:
	"""Choices inside the graph codes that can be swapped without other changes.

	``count_code`` encodes the number of 1s in each incidence matrix; see
	:mod:`itgm.codes.matrix`. ``canonical_form`` picks the vertex and edge order
	the encoder uses: ``"refined"`` (fast) or ``"lexmin"`` (the thesis's form,
	small graphs only); see :mod:`itgm.codes.canonical`. The decoder reads either,
	and codeword lengths do not depend on it.
	"""

	count_code: CountCode = field(default_factory=GammaKMinusNPlus1)
	canonical_form: str = "refined"

	def __post_init__(self) -> None:
		if not isinstance(self.count_code, CountCode):
			raise CodeError(f"count_code must be a CountCode, got {self.count_code!r}")
		if self.canonical_form not in CANONICAL_FORMS:
			raise CodeError(
				f"canonical_form must be one of {CANONICAL_FORMS}, "
				f"got {self.canonical_form!r}"
			)
