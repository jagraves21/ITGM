"""The settings of a search, and how a results folder writes them down."""

from __future__ import annotations

import zlib
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace

from itgm.codes import COUNT_CODES, INTEGER_CODES
from itgm.codes.config import CodeConfig
from itgm.compression import Mode
from itgm.errors import FormatError, MiningError
from itgm.graphs.graph_type import Directedness, GraphType, Labeling
from itgm.graphs.labels import Part
from itgm.mining.duplicates import CHECKS
from itgm.mining.places import AUTOMORPHISMS
from itgm.mining.scoring import SELECTIONS, TWO_STAGE

SAVE_INSTANCES = ("none", "chosen", "all")
"""Which instances of the saved patterns are kept after the search."""

LIMITS = ("max_size", "max_patterns", "max_disk", "combine")
"""The settings that do not change what a run finds, only how far it gets and in how
many files. They are not part of the run number."""

FUNCTIONS = ("importance", "filter")
"""The settings that say whether the search used a function of the user's that changes
what it finds. The function itself cannot be saved. They are only written down when they
are true, so other runs look the same as before there were such functions."""

_WHEN_TRUE = (*FUNCTIONS, "initial_patterns")
"""The settings that are only written down when they are true."""

_WHEN_SET = ("min_graphs",)
"""The settings that are only written down when they are not the default. Searches of a
single graph never have them, so their runs look the same as before there were
collections."""

BREADTH_FIRST, BEAM = "breadth-first", "beam"
DEPTH_FIRST, BEST_FIRST, RANDOM = "depth-first", "best-first", "random"
SEARCHES = (BREADTH_FIRST, BEAM, DEPTH_FIRST, BEST_FIRST, RANDOM)
"""How to search. ``"breadth-first"`` extends every pattern of one size after another,
and ``"beam"`` only the best ``beam_width`` of each size. The others extend one pattern
at a time: ``"depth-first"`` the best of those that came from the last one,
``"best-first"`` the best of all, and ``"random"`` one that a random walk from a small
pattern to larger ones comes to."""

BRANCH_AND_BOUND = "branch-and-bound"
"""A breadth-first search that leaves out the patterns that cannot lead to one of the
best. It needs a ``max_size``, and is not one of the :data:`SEARCHES`, which the
command-line tools offer; see :mod:`~itgm.mining.bound`."""

ONE_AT_A_TIME = (DEPTH_FIRST, BEST_FIRST, RANDOM)

BEAM_WIDTH = 50
"""The ``beam_width`` of a beam search that is not given one."""

MAX_PATTERNS = 10_000
"""The ``max_patterns`` of a search that extends one pattern at a time and has neither
that nor a ``max_size``. Without a limit, it could go on forever."""

DRAWS, MAX_DRAWS = 8, 1000
"""The ``draws`` of a random search that is not given any, and the most it can have."""

RESCORE = 50
"""The ``rescore`` of a search with two-stage selection that is not given one. A beam
search gets twice its ``beam_width`` if that is more: scoring no more patterns again
than the beam extends cannot change which ones those are, as no score gets worse."""

FIRST_RESCORE = 10
"""What that number was before it was a setting. It is only written down when it is
another one, so a folder without it is from a search with this number."""

_SEARCH = {
	"search": (*SEARCHES[1:], BRANCH_AND_BOUND),
	"beam_width": (BEAM,),
	"max_patterns": ONE_AT_A_TIME,
	"draws": (RANDOM,),
	"seed": (RANDOM,),
}
"""The settings that are only written down for some searches, and which. A breadth-first
search has none of them, so such runs look the same as before there were others."""

_CODES = {"integer_code": INTEGER_CODES, "count_code": COUNT_CODES}


def check_int(name: str, value: object, least: int) -> None:
	if isinstance(value, bool) or not isinstance(value, int) or value < least:
		raise MiningError(f"{name} must be an int >= {least}, got {value!r}")


def check_name(name: str, value: object, names) -> None:
	if value not in tuple(names):
		raise MiningError(
			f"unknown {name} {value!r}; expected one of {', '.join(map(repr, names))}"
		)


@dataclass(frozen=True)
class Settings:
	"""What :func:`~itgm.mining.miner.mine` was asked for."""

	graph_type: GraphType
	top_k: int = 10
	min_instances: int = 2
	duplicates: str = "auto"
	automorphisms: str = "canonical"
	selection: str = "two-stage"
	mode: Mode = Mode.LOSSLESS
	config: CodeConfig = CodeConfig()
	theoretical: bool = False
	save_instances: str = "chosen"
	extension_graph: bool = False
	max_size: int | None = None
	max_disk: int | None = None
	combine: bool = False
	importance: bool = False
	filter: bool = False
	initial_patterns: bool = False
	"""Whether the search started from patterns that it was given. The run has them in
	a file of their own."""
	search: str = BREADTH_FIRST
	beam_width: int | None = None
	"""Only for a beam search, which gets :data:`BEAM_WIDTH` without one."""
	max_patterns: int | None = None
	"""Only for the searches that extend one pattern at a time, which get
	:data:`MAX_PATTERNS` with neither this nor a ``max_size``."""
	draws: int | None = None
	"""Only for a random search, which gets :data:`DRAWS` without one."""
	seed: int | None = None
	"""Only for a random search, which gets 0 without one."""
	min_graphs: int = 1
	"""How many graphs of a collection must have an instance."""
	rescore: int | None = None
	"""How many patterns of each size two-stage selection scores again, or ``top_k`` if
	that is larger. Only for that selection, which gets :data:`RESCORE` without one. A
	branch and bound search has no second stage and so no such number."""

	def __post_init__(self) -> None:
		check_int("top_k", self.top_k, 1)
		check_int("min_instances", self.min_instances, 1)
		check_int("min_graphs", self.min_graphs, 1)
		check_name("duplicates", self.duplicates, CHECKS)
		check_name("automorphisms", self.automorphisms, AUTOMORPHISMS)
		check_name("selection", self.selection, SELECTIONS)
		check_name("save_instances", self.save_instances, SAVE_INSTANCES)
		if self.max_size is not None:
			check_int("max_size", self.max_size, 0)
		if self.max_disk is not None:
			check_int("max_disk", self.max_disk, 1)
		check_name("search", self.search, (*SEARCHES, BRANCH_AND_BOUND))
		if self.search == BRANCH_AND_BOUND:
			self._check_bounded()
		if self.search == BEAM:
			if self.beam_width is None:
				object.__setattr__(self, "beam_width", BEAM_WIDTH)
			check_int("beam_width", self.beam_width, 1)
		elif self.beam_width is not None:
			raise MiningError('beam_width is only for search="beam"')
		if self.search in ONE_AT_A_TIME:
			if self.max_patterns is None and self.max_size is None:
				object.__setattr__(self, "max_patterns", MAX_PATTERNS)
			if self.max_patterns is not None:
				check_int("max_patterns", self.max_patterns, 1)
		elif self.max_patterns is not None:
			raise MiningError(
				"max_patterns is only for a depth-first, best-first or random search"
			)
		if self.search == RANDOM:
			if self.draws is None:
				object.__setattr__(self, "draws", DRAWS)
			if self.seed is None:
				object.__setattr__(self, "seed", 0)
			check_int("draws", self.draws, 1)
			if self.draws > MAX_DRAWS:
				most = f"at most {MAX_DRAWS}, got {self.draws}"
				raise MiningError(f"draws must be {most}")
			check_int("seed", self.seed, 0)
			if self.seed >= 1 << 64:
				raise MiningError(f"seed must be less than 2^64, got {self.seed}")
		elif self.draws is not None:
			raise MiningError('draws is only for search="random"')
		elif self.seed is not None:
			raise MiningError('seed is only for search="random"')
		if self.selection == TWO_STAGE and self.search != BRANCH_AND_BOUND:
			if self.rescore is None:
				usual = max(RESCORE, 2 * (self.beam_width or 0))
				object.__setattr__(self, "rescore", usual)
			check_int("rescore", self.rescore, 1)
		elif self.rescore is not None:
			if self.search == BRANCH_AND_BOUND:
				raise MiningError(f"a {self.search} search cannot have rescore")
			raise MiningError('rescore is only for selection="two-stage"')

	def _check_bounded(self) -> None:
		"""What a branch and bound search cannot do."""
		if self.mode is not Mode.LOSSLESS:
			raise MiningError(f"a {self.search} search needs the lossless mode")
		for name in (*FUNCTIONS, "extension_graph"):
			if getattr(self, name):
				raise MiningError(f"a {self.search} search cannot have {name}")

	def values(self) -> dict[str, str]:
		"""The settings as text, by the names that ``run.txt`` gives them."""
		out: dict[str, str] = {}
		for f in fields(self):
			value = getattr(self, f.name)
			if f.name in _WHEN_TRUE and not value:
				continue
			if f.name in _WHEN_SET and value == f.default:
				continue
			if f.name == "rescore" and value in (None, FIRST_RESCORE):
				continue
			if f.name in _SEARCH and self.search not in _SEARCH[f.name]:
				continue
			if f.name == "graph_type":
				out["directedness"] = value.directedness.value
				for name in ("hyper", "multi", "loops"):
					out[name] = _text(getattr(value, name))
				for part in Part:
					out[f"{part.value}-labels"] = value.labeling(part).name.lower()
			elif f.name == "config":
				for name, codes in _CODES.items():
					code = getattr(value, name)
					if code not in codes:
						raise MiningError(
							f"a run with the {name} {code!r} cannot be saved: "
							"it is not one of ITGM's own"
						)
					out[name.replace("_", "-")] = code.name
				out["canonical-form"] = value.canonical_form
			elif f.name == "mode":
				out["mode"] = value.value
			else:
				out[f.name.replace("_", "-")] = _text(value)
		return out

	@classmethod
	def parse(cls, values: Mapping[str, str]) -> Settings:
		"""The settings that :meth:`values` wrote."""
		try:
			graph_type = GraphType(
				directedness=Directedness(values["directedness"]),
				**{x: _FLAGS[values[x]] for x in ("hyper", "multi", "loops")},
				**{
					f"{part.value}_labeling": Labeling[
						values[f"{part.value}-labels"].upper()
					]
					for part in Part
				},
			)
			codes = {
				name: {c.name: c for c in known}[values[name.replace("_", "-")]]
				for name, known in _CODES.items()
			}
			rest = {}
			for f in fields(cls):
				if f.name in ("graph_type", "config", "mode"):
					continue
				key = f.name.replace("_", "-")
				optional = (*_WHEN_TRUE, *_WHEN_SET, *_SEARCH, "rescore")
				if f.name in optional and key not in values:
					continue
				text = values[key]
				if f.type == "bool":
					rest[f.name] = _FLAGS[text]
				elif f.type == "str":
					rest[f.name] = text
				else:
					rest[f.name] = None if text == "none" else int(text)
			if (
				rest["selection"] == TWO_STAGE
				and rest.get("search") != BRANCH_AND_BOUND
			):
				rest.setdefault("rescore", FIRST_RESCORE)
			return cls(
				graph_type=graph_type,
				config=CodeConfig(canonical_form=values["canonical-form"], **codes),
				mode=Mode(values["mode"]),
				**rest,
			)
		except KeyError as exc:
			raise FormatError(f"a setting is missing or unknown: {exc}") from None
		except ValueError as exc:
			raise FormatError(f"a setting is wrong: {exc}") from None

	def run_number(self, data_text: str, initial_text: str = "") -> int:
		"""A number that tells runs apart: a checksum of the data graph and of the
		initial patterns, as ``.itgm`` files, and of the settings other than the
		:data:`LIMITS`. Its upper half is a CRC-32 and its lower half an Adler-32."""
		plain = replace(
			self, max_size=None, max_patterns=None, max_disk=None, combine=False
		)
		text = "".join(f"{k} {v}\n" for k, v in plain.values().items())
		data = (text + data_text + initial_text).encode()
		return zlib.crc32(data) << 32 | zlib.adler32(data)


_FLAGS = {"yes": True, "no": False}


def _text(value: object) -> str:
	if isinstance(value, bool):
		return "yes" if value else "no"
	return "none" if value is None else str(value)
