"""Graph codes: coding primitives, incidence-matrix codes, canonical form.

=====================  ====================================================
Module                 Contents
=====================  ====================================================
:mod:`.bits`           ``Bits``, ``BitWriter``, ``BitReader``
:mod:`.integers`       Elias gamma, delta and omega and the ``IntegerCode``
                       classes, the fixed-length code U_n, quasi-uniform
:mod:`.subsets`        binomials, k-subset rank and unrank, subset codes
:mod:`.matrix`         Gamma and the count codes ``K``, ``KPlus1``,
                       ``KMinusNPlus1``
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
from itgm.codes.integers import (
	INTEGER_CODES,
	EliasDelta,
	EliasGamma,
	EliasOmega,
	IntegerCode,
)
from itgm.codes.matrix import COUNT_CODES, CountCode, K, KMinusNPlus1, KPlus1

__all__ = [
	"COUNT_CODES",
	"BitReader",
	"BitWriter",
	"Bits",
	"CodeConfig",
	"CountCode",
	"EliasDelta",
	"EliasGamma",
	"EliasOmega",
	"GraphCode",
	"GraphStats",
	"INTEGER_CODES",
	"IntegerCode",
	"K",
	"KMinusNPlus1",
	"KPlus1",
	"canonical_graph",
	"canonical_order",
	"decode",
	"encode",
	"is_isomorphic",
	"length",
	"view_offset",
]
