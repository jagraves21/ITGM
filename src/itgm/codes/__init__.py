"""Graph codes: coding primitives, incidence-matrix codes, canonical form.

=====================  ====================================================
Module                 Contents
=====================  ====================================================
:mod:`.bits`           ``Bits``, ``BitWriter``, ``BitReader``
:mod:`.integers`       Elias gamma, the fixed-length code U_n, quasi-uniform
:mod:`.subsets`        binomials, k-subset rank and unrank, subset codes
:mod:`.matrix`         Gamma and the count codes ``GammaK``, ``GammaKPlus1``,
                       ``GammaKMinusNPlus1``
:mod:`.config`         ``CodeConfig``
:mod:`.components`     the components graph codes are built from; ``GraphStats``
:mod:`.graph_code`     ``GraphCode``, ``encode``, ``decode``, ``length``,
                       ``view_offset``
:mod:`.canonical`      ``canonical_order``, ``canonical_graph``, ``is_isomorphic``
=====================  ====================================================

Lengths need no canonical form and are cheap; concrete codewords need the
canonical form, which is exponential in the worst case.
"""

from itgm.codes.bits import BitReader, Bits, BitWriter
from itgm.codes.canonical import canonical_graph, canonical_order, is_isomorphic
from itgm.codes.components import GraphStats
from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode, decode, encode, length, view_offset
from itgm.codes.matrix import (
	COUNT_CODES,
	CountCode,
	GammaK,
	GammaKMinusNPlus1,
	GammaKPlus1,
)

__all__ = [
	"COUNT_CODES",
	"BitReader",
	"BitWriter",
	"Bits",
	"CodeConfig",
	"CountCode",
	"GammaK",
	"GammaKMinusNPlus1",
	"GammaKPlus1",
	"GraphCode",
	"GraphStats",
	"canonical_graph",
	"canonical_order",
	"decode",
	"encode",
	"is_isomorphic",
	"length",
	"view_offset",
]
