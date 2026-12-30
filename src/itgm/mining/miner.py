"""The search for the patterns that compress a graph best.

:class:`Miner` searches one pattern size at a time: :meth:`Miner.step` extends every
pattern of the last size (breadth-first search), or the best ones (beam search), by one
edge or label, in every way that occurs in the data, and scores the new patterns.
In a depth-first, best-first or random search, a step extends one pattern instead of one
size.
:func:`mine` runs it to the end.
"""

from __future__ import annotations

import os
import time
from collections.abc import Iterable, Sequence
from contextlib import suppress
from dataclasses import replace
from pathlib import Path

from itgm import _backend
from itgm.codes.config import CodeConfig
from itgm.codes.graph_code import GraphCode
from itgm.compression import Mode
from itgm.compression.collection import check_labels
from itgm.errors import DiskError, MiningError
from itgm.graphs import Dataset
from itgm.graphs.graph import Graph
from itgm.graphs.graph_type import GraphType
from itgm.mining.bound import check_data
from itgm.mining.disk import DiskStore, open_stopped
from itgm.mining.hooks import Filter, Hooks, Importance, Status, Watch
from itgm.mining.initial import check_sizes, fit_initial
from itgm.mining.joined import Joined
from itgm.mining.result import (
	ExtensionGraph,
	MinedPattern,
	MiningResult,
	Origin,
	Progress,
)
from itgm.mining.saved import Run
from itgm.mining.scoring import TWO_STAGE
from itgm.mining.search import Known, Ranked, Start
from itgm.mining.settings import (
	BRANCH_AND_BOUND,
	BREADTH_FIRST,
	FUNCTIONS,
	ONE_AT_A_TIME,
	Settings,
	check_int,
)
from itgm.mining.spilling import SpillingStore
from itgm.mining.state import SearchState
from itgm.mining.store import Store

MAX_INSTANCES = 1_000_000
"""How many instances one size may have, in memory, when :func:`mine` chooses the
largest size. In a search that extends one pattern at a time, how many all the patterns
that are still to be extended may have together."""


class Miner:
	"""A search, one step at a time.

	The first :meth:`step` searches size 0, the single vertices, the next one size 1,
	the single edges and the vertices with two labels, and so on. The miner never
	decides how far to go, but a ``watch`` function can stop it: call :meth:`step` while
	:attr:`finished` is ``False``, :meth:`result` at any time, and :meth:`finish` at the
	end. The arguments are those of :func:`mine`; ``max_size`` is only written down for
	:func:`resume`.

	With ``search="depth-first"``, ``"best-first"`` or ``"random"``, the first
	:meth:`step` finds the single vertices and edges, or the ``initial_patterns``, and
	each other one extends one pattern, unless it has ``max_size``.
	:meth:`skip` leaves the next pattern out. ``max_patterns`` is only written
	down."""

	def __init__(
		self,
		data: Graph | Dataset,
		top_k: int = 10,
		min_instances: int = 2,
		duplicates: str = "auto",
		automorphisms: str = "canonical",
		selection: str = TWO_STAGE,
		mode: Mode | str = Mode.LOSSLESS,
		graph_type: GraphType | None = None,
		config: CodeConfig | None = None,
		theoretical: bool = False,
		save_instances: str = "chosen",
		extension_graph: bool = False,
		output: str | os.PathLike | None = None,
		max_disk: int | None = None,
		combine: bool = False,
		max_size: int | None = None,
		importance: Importance | None = None,
		filter: Filter | None = None,
		watch: Watch | None = None,
		search: str = BREADTH_FIRST,
		beam_width: int | None = None,
		max_patterns: int | None = None,
		draws: int | None = None,
		seed: int | None = None,
		initial_patterns: Graph | Dataset | Iterable[Graph] | None = None,
		min_graphs: int = 1,
		rescore: int | None = None,
	) -> None:
		if isinstance(data, Graph):
			data = Dataset(data)
		elif not isinstance(data, Dataset):
			raise MiningError(f"the data must be a Graph or a Dataset, got {data!r}")
		check_labels(data)
		initial: tuple[Graph, ...] = ()
		if initial_patterns is not None:
			t = graph_type or data.minimal_type()
			for g in data:
				g.as_type(t)  # an error about the data comes first
			initial = fit_initial(initial_patterns, data, t)
		if graph_type is None:
			graph_type = data.minimal_type()
		else:
			graphs = [g.as_type(graph_type) for g in data]
			data = Dataset(graphs[0] if data.is_single else graphs, data.label_maps)
		settings = Settings(
			graph_type=graph_type,
			top_k=top_k,
			min_instances=min_instances,
			duplicates=duplicates,
			automorphisms=automorphisms,
			selection=selection,
			mode=Mode.of(mode),
			config=config or CodeConfig(),
			theoretical=theoretical,
			save_instances=save_instances,
			extension_graph=extension_graph,
			max_size=max_size,
			max_disk=max_disk,
			combine=combine,
			importance=importance is not None,
			filter=filter is not None,
			initial_patterns=bool(initial),
			search=search,
			beam_width=beam_width,
			max_patterns=max_patterns,
			draws=draws,
			seed=seed,
			min_graphs=min_graphs,
			rescore=rescore,
		)
		if min_graphs > len(data):
			has = "1 graph" if len(data) == 1 else f"{len(data)} graphs"
			raise MiningError(f"min_graphs is {min_graphs}, but the data has {has}")
		check_sizes(initial, max_size)
		if search == BRANCH_AND_BOUND:
			check_data(data)
			if max_size is None:
				raise MiningError(f"a {search} search needs a max_size")
			if output is not None:
				raise MiningError(f"a {search} search cannot have an output folder")
		hooks = Hooks(importance, filter, watch)
		# A type that cannot be coded is found before there is a folder.
		GraphCode(graph_type, data.alphabets, settings.config)
		joined = Joined(data)
		if output is None:
			keep = "none"
			if save_instances == "all":
				keep = "all" if extension_graph else "best"
			folder, store = None, _backend.active().memory_store(keep)
		else:
			folder = Path(output)
			kind = SpillingStore if search in ONE_AT_A_TIME else DiskStore
			store = kind.create(folder, joined, settings, initial)
		self._begin(joined, settings, hooks, folder, store, None, initial)

	def _begin(
		self,
		data: Joined,
		settings: Settings,
		hooks: Hooks,
		folder: Path | None,
		store: Store,
		start: Start | SearchState | None = None,
		initial: tuple[Graph, ...] = (),
	) -> None:
		self.data, self.settings = data.graph, settings
		"""The data graph. The graphs of a collection are side by side in it."""
		self.stopped = ""
		"""Why the ``watch`` function stopped the search, if it did."""
		self._joined, self._hooks = data, hooks
		self._folder, self._store, self._initial = folder, store, initial
		self._search = _backend.active().search(
			data, settings, hooks, store, start, initial
		)

	@classmethod
	def _resumed(cls, run: Run, settings: Settings, hooks: Hooks) -> Miner:
		"""Go on with a stopped run."""
		if settings.search in ONE_AT_A_TIME:
			store, state = SpillingStore.resume(run.folder, run.joined, settings, run)
			self = cls.__new__(cls)
			begin = (run.folder, store, state, run.initial_patterns)
			self._begin(run.joined, settings, hooks, *begin)
			return self
		checkpoint = run.checkpoint
		start = Start(
			uncompressed=run.uncompressed if run.sizes else 0,
			sizes=run.sizes,
			next_id=checkpoint.next_id,
			best=[
				Ranked(run.with_instances(p), checkpoint.smallest[p.id])
				for p in run.top
			],
			last=[
				Known(p.id, p.graph, checkpoint.generators.get(p.id))
				for p in (
					run.last_patterns(run.sizes[-1].patterns) if run.sizes else ()
				)
				if checkpoint.beam is None or p.id in checkpoint.beam
			],
			patterns=[],
			links=[],
		)
		if settings.extension_graph:
			start.patterns.extend(run.with_instances(p) for p in run.patterns())
			start.links.extend(run.links())
		store = DiskStore.resume(run.folder, run.joined, settings, run)
		self = cls.__new__(cls)
		begin = (run.folder, store, start, run.initial_patterns)
		self._begin(run.joined, settings, hooks, *begin)
		return self

	@property
	def size(self) -> int:
		"""The last size searched, or -1 before the first step. In a search
		that extends one pattern at a time, the largest size that was looked for."""
		return len(self._search.sizes) - 1

	@property
	def finished(self) -> bool:
		"""Whether there is nothing left to extend, or the search was stopped."""
		return self._exhausted or bool(self.stopped)

	@property
	def _exhausted(self) -> bool:
		return self._search.exhausted

	@property
	def _one_at_a_time(self) -> bool:
		return self.settings.search in ONE_AT_A_TIME

	def step(self) -> None:
		"""Search the next size. With an output folder, what was found is safe on the
		disk when this returns, and if it raises, the search is where it was before.

		If a ``watch`` function stops the search before the size is finished, nothing
		of that size is kept.

		A depth-first, best-first or random search extends one pattern. If it is stopped
		inside, it keeps what it found, and if the step raises, the search cannot go
		on. An output folder is only brought up to date every few minutes and by
		:meth:`finish`. After a step that raised, the search can be resumed from what
		the folder has."""
		if self.finished:
			raise MiningError("the search is finished")
		self._search.step(None if self._hooks.watch is None else self._report)
		if self._spills and self._store.due:
			self._save_state()

	@property
	def _num_found(self) -> int:
		return sum(x.patterns for x in self._search.sizes)

	@property
	def _spills(self) -> bool:
		"""Whether this is a search one pattern at a time with an output folder."""
		return self._folder is not None and self._one_at_a_time

	def _save_state(self, reason: str | None = None) -> None:
		"""Bring the output folder of such a search up to date."""
		began = time.monotonic()
		patterns, links = self._saved_patterns()
		self._store.save_state(
			began, self._search.state, self._progress(), patterns, links, reason
		)

	def _saved_patterns(
		self,
	) -> tuple[Sequence[MinedPattern], Sequence[tuple[int, int]] | None]:
		"""The patterns that an output folder keeps, by ID, and the steps between
		them."""
		if self.settings.extension_graph:
			return self._search.patterns, self._search.links
		return sorted(self._search.best, key=lambda p: p.id), None

	def _report(
		self,
		event: str,
		size: int,
		found: int,
		extended: int,
		to_extend: int,
		pattern: MinedPattern | None,
	) -> bool:
		"""Tell the ``watch`` function. Returns whether it stopped the search."""
		seconds = time.monotonic() - self._hooks.started
		self._hooks.watch(
			Status(event, size, pattern, found, extended, to_extend, seconds, self)
		)
		return bool(self.stopped)

	def _stop(self, reason: str) -> None:
		# The reason is one line of run.txt.
		self.stopped = " ".join(str(reason).split()) or "it was stopped"

	def skip(self) -> None:
		"""Leave out the pattern that a depth-first, best-first or random search
		would extend next. The result is then never complete."""
		if not self._one_at_a_time:
			raise MiningError(f"a {self.settings.search} search cannot skip a pattern")
		if self.finished or self.size < 0:
			raise MiningError("there is no pattern to skip")
		self._search.skip()

	def count_next(self) -> int:
		"""The most instances that the patterns of the next size can have together. In a
		search that extends one pattern at a time, the instances of the patterns that
		are still to be extended, and the most that the next step can add.

		It is the number of ways to add one edge or label to an instance of the last
		size, or of the next pattern, so it can count an instance once for each step
		back from it.
		"""
		return sum(count for _, _, count in self._search.next_counts())

	def next_fits(self) -> bool:
		"""Whether there is sure to be room for the instances of the next size: within
		the disk limit, or without an output folder, :data:`MAX_INSTANCES`."""
		if self._folder is None:
			return self.count_next() <= MAX_INSTANCES
		# An instance takes a number for each vertex, and in the worst case, one for
		# each edge.
		most = max((len(e.all_vertices()) for e in self.data.edges), default=1)
		parallel = self.data.minimal_type().multi
		numbers = 0
		counts = self._search.next_counts()
		if self._spills and self.size >= 0:
			counts = counts[1:]  # the others are in the store already
		for n, m, count in counts:
			numbers += count * (max(n + most - 1, most) + (m + 1) * parallel)
		if not self._spills:
			return self._store.fits(numbers)
		found = self._num_found
		if not self._store.fits(numbers, found) and self._store.garbage:
			self._save_state()
		return self._store.fits(numbers, found)

	def _progress(self) -> Progress:
		search = self._search
		top = tuple(p.id for p in search.best)
		return Progress(search.uncompressed, search.sizes, top)

	@property
	def _complete(self) -> bool:
		skipped = self._search.skipped if self._one_at_a_time else 0
		return self._exhausted and not skipped

	def _finish_spilling(self, result: MiningResult) -> None:
		try:
			if result.complete:
				self._store.finish(
					result.stopped, result._origin.progress, *self._saved_patterns()
				)
			else:
				self._save_state(result.stopped)
				self._store.close()
		except DiskError as exc:
			why = f"{exc} while writing the results"
			self._stop_spilling(why, result.complete)
			raise DiskError(
				f"{why}; the run can be resumed with a larger max_disk"
			) from None

	def _stop_spilling(self, reason: str, save: bool = True) -> None:
		"""Leave a run that can be resumed: from where the search is now if that can be
		saved, and else from the last time that it was."""
		if save:
			with suppress(DiskError, MiningError):
				self._save_state(reason)
				self._store.close()
				return
		self._store.stop(reason)

	def result(self, complete: bool | None = None, stopped: str = "") -> MiningResult:
		"""The best patterns so far. ``complete`` defaults to whether nothing is left to
		extend and no pattern was skipped, and ``stopped``, which says why the search
		ended, to :attr:`stopped`."""
		graph, folder = None, self._folder
		if self.settings.extension_graph:
			graph = ExtensionGraph(self._search.patterns, self._search.links)

		def load(number: int):
			if folder is None:
				return self._store.load(number)
			with Run(folder) as run:
				return run.instances(number)

		progress = self._progress()
		return MiningResult(
			patterns=self._search.best,
			uncompressed=progress.uncompressed,
			largest_size=self.size,
			complete=self._complete if complete is None else complete,
			stopped=stopped or self.stopped,
			sizes=progress.sizes,
			extension_graph=graph,
			_origin=Origin(
				self._joined, self.settings, progress, folder, load, self._initial
			),
		)

	def finish(self, complete: bool | None = None, stopped: str = "") -> MiningResult:
		"""End the search and return its :meth:`result`.

		With an output folder, a ``complete`` search leaves only the files that were
		asked for, and cannot be resumed. Otherwise the folder keeps what :func:`resume`
		needs.
		"""
		result = self.result(complete, stopped)
		if self._folder is None:
			return result
		if self._spills:
			self._finish_spilling(result)
			return result
		progress = result._origin.progress
		if result.complete:
			graph = result.extension_graph
			if graph is None:
				patterns, links = sorted(result.patterns, key=lambda p: p.id), None
			else:
				patterns, links = graph.patterns, graph.links
			try:
				self._store.finish(result.stopped, progress, patterns, links)
			except DiskError as exc:
				why = f"{exc} while writing the results"
				self._store.stop(why, progress)
				raise DiskError(
					f"{why}; the run can be resumed with a larger max_disk"
				) from None
		else:
			self._store.stop(result.stopped, progress)
		return result


def mine(
	data: Graph | Dataset,
	top_k: int = 10,
	max_size: int | None = None,
	min_instances: int = 2,
	duplicates: str = "auto",
	automorphisms: str = "canonical",
	selection: str = TWO_STAGE,
	mode: Mode | str = Mode.LOSSLESS,
	graph_type: GraphType | None = None,
	config: CodeConfig | None = None,
	theoretical: bool = False,
	save_instances: str = "chosen",
	extension_graph: bool = False,
	output: str | os.PathLike | None = None,
	max_disk: int | None = None,
	combine: bool = False,
	importance: Importance | None = None,
	filter: Filter | None = None,
	watch: Watch | None = None,
	search: str = BREADTH_FIRST,
	beam_width: int | None = None,
	max_patterns: int | None = None,
	draws: int | None = None,
	seed: int | None = None,
	initial_patterns: Graph | Dataset | Iterable[Graph] | None = None,
	min_graphs: int = 1,
	rescore: int | None = None,
) -> MiningResult:
	"""The ``top_k`` patterns with the smallest :math:`L(H) + L(D \\mid H)`.

	Every connected pattern of size up to ``max_size`` with at least ``min_instances``
	disjoint instances is scored on its own. A pattern's size is its number of edges,
	plus the labels beyond the first of each vertex and edge. Without a ``max_size``,
	the search goes on while the next size is sure to fit: in memory, at most
	:data:`MAX_INSTANCES` instances, and on the disk, within ``max_disk``. The result
	says how far it got. Ties go to the smaller pattern, then to the one with the
	smallest instance.

	``data`` is a graph, or a dataset with one graph or a collection of several. Every
	pattern is then scored on the whole collection (see
	:mod:`~itgm.compression.collection`), and ``min_instances`` counts disjoint
	instances in all graphs together, so one in each of two graphs is enough for 2.
	``min_graphs`` is how many graphs must have an instance; it has no influence on the
	scores. All graphs must be labeled alike.

	``search`` is how to search. ``"breadth-first"`` extends every pattern, so it misses
	none. ``"beam"`` scores every pattern it builds, but extends only the best
	``beam_width`` of each size (:data:`~itgm.mining.settings.BEAM_WIDTH` by default),
	as the same ranking as the final one orders them, ``importance`` included. It is
	faster and can miss the best patterns;
	:attr:`~itgm.mining.result.MiningResult.exhaustive` says whether it left any out.

	``"best-first"`` and ``"depth-first"`` extend one pattern at a time: the best that
	was found so far, or the best of those that came from the last one. They reach
	large patterns early, and end once they have found ``max_patterns``, which defaults
	to :data:`~itgm.mining.settings.MAX_PATTERNS` without a ``max_size``. If they end
	because nothing is left to extend, they found what a breadth-first search finds.
	In memory and without a ``max_size``, they leave out a pattern if the instances
	could then be more than :data:`MAX_INSTANCES`.

	``"random"`` is like them, but gets to the next pattern by a random walk from a
	single vertex or edge to larger and larger patterns. At each step it draws
	``draws`` of the patterns one step larger (:data:`~itgm.mining.settings.DRAWS` by
	default) at random and goes to the best of them, so more draws are less random. It
	starts again when it cannot go on. The same ``seed``, 0 by default, gives the same
	walks.

	``"branch-and-bound"`` finds the best patterns of a breadth-first search without
	scoring all of them: it leaves out those that cannot be among the best, nor lead to
	one that is (see :mod:`~itgm.mining.bound`). It first runs a beam search, for scores
	to compare with. It pays off with a small ``max_size``, a small ``top_k`` and many
	different patterns, and otherwise takes longer than ``"breadth-first"``. It needs a
	``max_size``, the lossless mode and a single undirected graph without hyperedges,
	loops, parallel edges or several labels on one vertex or edge. It cannot have an
	``output``, ``extension_graph``, ``importance`` or ``filter``. With ``"two-stage"``
	selection, it scores every pattern with ``auto``. The command-line tools do not have
	it.

	``initial_patterns`` are one or more patterns to start from instead of every single
	vertex and edge: a graph, several, or a dataset, whose labels are matched to the
	data's by name if both have names. The search then finds only patterns that contain
	one of them, with the same scores. Each must be connected and fit the data, and none
	may be larger than ``max_size``. All their instances are found first, however many
	there are. From a pattern of one vertex, the search goes on to the edges at such
	vertices.

	``duplicates`` is how a pattern reached before is recognized (see
	:mod:`~itgm.mining.duplicates`), and ``automorphisms`` where the symmetries of a
	pattern come from (see :mod:`~itgm.mining.places`). Neither changes the result,
	except that the vertices of an instance of a symmetric pattern can be listed in
	another order that fits the pattern as well.

	``selection`` is how the disjoint instances behind a score are chosen: a
	:class:`~itgm.compression.select.Method`, or ``"two-stage"``, which scores every
	pattern with ``greedy`` and the best ``rescore`` of each size again with ``auto``:
	:data:`~itgm.mining.settings.RESCORE` by default, in a beam search twice the
	``beam_width`` if that is more, and at least ``top_k``. A larger
	number takes longer and can find better patterns, which ``greedy`` underrates. Only
	``"exact"`` guarantees the true best patterns; it raises
	:class:`~itgm.errors.CompressionError` if a choice takes too many steps. Choosing
	instances takes most of the time; ``greedy`` is the fastest.
	``mode``, ``graph_type``, ``config`` and ``theoretical`` say how lengths are
	measured, as in :func:`~itgm.compression.length.mdl_score`.

	``output`` is a new folder to search in. The disk then holds the instances of each
	size, the results are saved there (see :mod:`~itgm.mining.saved`), and
	:func:`resume` can go on with a run that was stopped. A search that extends one
	pattern at a time writes there what does not fit in memory, and saves the rest every
	few minutes (see :mod:`~itgm.mining.spilling`). The files take at most
	``max_disk`` bytes at a time: by default 10 GB, or less if half of the free space is
	less or if that would leave less than 5 GB free. Without ``output``, everything
	stays in memory, and :meth:`~itgm.mining.result.MiningResult.save` can save the
	result.

	What is saved are the best patterns, or with ``extension_graph=True``, every pattern
	searched and the steps between them. ``save_instances`` says which of their
	instances: ``"none"``, the ``"chosen"`` disjoint ones or ``"all"``. ``combine``
	joins the files with all instances, one for each size, into a single one.

	``importance``, ``filter`` and ``watch`` are your own functions (see
	:mod:`~itgm.mining.hooks`). ``importance(candidate)`` returns a number, and the best
	patterns are then those with the largest, whether or not they save bits; ties go to
	the smaller :math:`L(H) + L(D \\mid H)`. ``filter(candidate)`` returns ``"keep"``
	or ``True``; ``"hide"``, to extend a pattern but not report it; or ``"prune"`` or
	``False``, to drop it. It is called once for each pattern with enough instances,
	and the search finds every pattern that can be built one step at a time without a
	pruned one. ``watch(status)`` follows the search and can end it with
	``status.stop()``. With ``"two-stage"`` selection, a filter sees the ``greedy``
	score, and ``importance`` is asked again for the patterns that are scored again.
	``importance`` and ``filter`` should give the same answer each time for the same
	pattern. An exception in one of the functions ends the search.

	Raises :class:`~itgm.errors.MiningError` for bad arguments and if memory runs out,
	and :class:`~itgm.errors.DiskError` if the disk is too small for a given
	``max_size``.
	"""
	miner = Miner(
		data,
		top_k=top_k,
		min_instances=min_instances,
		duplicates=duplicates,
		automorphisms=automorphisms,
		selection=selection,
		mode=mode,
		graph_type=graph_type,
		config=config,
		theoretical=theoretical,
		save_instances=save_instances,
		extension_graph=extension_graph,
		output=output,
		max_disk=max_disk,
		combine=combine,
		max_size=max_size,
		importance=importance,
		filter=filter,
		watch=watch,
		search=search,
		beam_width=beam_width,
		max_patterns=max_patterns,
		draws=draws,
		seed=seed,
		initial_patterns=initial_patterns,
		min_graphs=min_graphs,
		rescore=rescore,
	)
	return _run(miner)


def resume(
	folder: str | os.PathLike,
	max_size: int | None = None,
	max_disk: int | None = None,
	importance: Importance | None = None,
	filter: Filter | None = None,
	watch: Watch | None = None,
	max_patterns: int | None = None,
) -> MiningResult:
	"""Go on with a search that was stopped, from the last size that it finished.

	``folder`` is the ``output`` of :func:`mine`. It holds the data graph and the
	settings, so nothing else is needed. A new ``max_size`` or ``max_disk`` replaces the
	one given before. The result is the same as if the search had never stopped.

	A search that extends one pattern at a time goes on from the last time that it was
	saved: where it ended, or if it was interrupted, a few minutes before. It takes a
	new ``max_patterns``, but not another ``max_size``.

	Functions cannot be saved. If the search had an ``importance`` function or a
	``filter``, give the same one again. ``watch`` can be a new one, or left out.
	"""
	hooks = Hooks(importance, filter, watch)
	run = open_stopped(Path(folder))
	if run is None:
		with Run(folder) as finished:
			return finished.result()
	with run:
		settings = run.settings
		given = {"importance": importance, "filter": filter}
		for name in FUNCTIONS:
			if getattr(settings, name) and given[name] is None:
				raise MiningError(
					f"the search has a function for {name}, which the folder cannot "
					f"hold; give it again, as resume(folder, {name}=...)"
				)
			if given[name] is not None and not getattr(settings, name):
				raise MiningError(
					f"the search was started without {name}, so it cannot be resumed "
					"with it"
				)
		if max_patterns is not None:
			settings = replace(settings, max_patterns=max_patterns)
		if settings.search in ONE_AT_A_TIME and max_size not in (
			None,
			settings.max_size,
		):
			raise MiningError(
				f"a {settings.search} search cannot be resumed with another max_size"
			)
		if max_size is not None:
			check_int("max_size", max_size, 0)
			if max_size < len(run.sizes) - 1:
				raise MiningError(
					f"the run has already searched size {len(run.sizes) - 1}; "
					f"max_size must be at least that, got {max_size}"
				)
			check_sizes(run.initial_patterns, max_size)
			settings = replace(settings, max_size=max_size)
		if max_disk is not None:
			settings = replace(settings, max_disk=max_disk)
		miner = Miner._resumed(run, settings, hooks)
	return _run(miner)


def _run(miner: Miner) -> MiningResult:
	"""Search as far as the settings say."""
	try:
		return (_run_ordered if miner._one_at_a_time else _run_open)(miner)
	finally:
		miner._store.close()


def _run_open(miner: Miner) -> MiningResult:
	max_size, on_disk = miner.settings.max_size, miner._folder is not None
	try:
		while not miner.finished and miner.size != max_size:
			if max_size is None and not miner.next_fits():
				size = miner.size + 1
				if on_disk:
					why = f"the instances of size {size} may not fit in max_disk"
				else:
					why = f"size {size} may have more than {MAX_INSTANCES:,} instances"
				return miner.finish(False, why)
			miner.step()
			if miner.stopped and not miner._exhausted and miner.size != max_size:
				return miner.finish(False)
	except MemoryError:
		size = miner.size
		why = f"out of memory while searching patterns of size {size + 1}"
		if on_disk:
			miner._store.stop(why, miner._progress())
			raise MiningError(f"{why}; the smaller sizes are saved") from None
		raise MiningError(f"{why}; use a max_size of at most {max(size, 0)}") from None
	except DiskError as exc:
		why = f"{exc} while searching size {miner.size + 1}"
		if max_size is None:
			return miner.finish(False, why)
		miner._store.stop(why, miner._progress())
		raise DiskError(
			f"{why}; the smaller sizes are saved, and the run can be resumed with a "
			"larger max_disk"
		) from None
	return _finish(miner)


def _run_ordered(miner: Miner) -> MiningResult:
	"""The same for a search that extends one pattern at a time."""
	try:
		why = _extend_all(miner)
	except (MemoryError, DiskError) as exc:
		what = "out of memory" if isinstance(exc, MemoryError) else str(exc)
		why = f"{what} after finding {miner._num_found:,} patterns"
		if miner._folder is None:
			raise MiningError(
				f"{why}; use a smaller max_size or max_patterns"
			) from None
		miner._stop_spilling(why)
		kind, more = MiningError, ""
		if isinstance(exc, DiskError):
			kind, more = DiskError, " with a larger max_disk"
		raise kind(
			f"{why}; the run can be resumed{more} from the last time that it was saved"
		) from None
	if why or not miner._exhausted:
		return miner.finish(False, why)
	if left_out := miner._search.skipped:
		return miner.finish(
			False,
			f"{left_out:,} {'pattern was' if left_out == 1 else 'patterns were'} not "
			"extended, to keep at most "
			f"{MAX_INSTANCES:,} instances in memory",
		)
	return _finish(miner)


def _extend_all(miner: Miner) -> str:
	"""Extend one pattern after another. Returns why that ended before a ``watch``
	function stopped it or nothing was left, or an empty text."""
	on_disk, open_end = miner._folder is not None, miner.settings.max_size is None
	most = miner.settings.max_patterns
	while not miner.finished:
		if most is not None and miner._num_found >= most:
			return f"it reached max_patterns {most}"
		if not open_end or miner.next_fits():
			miner.step()
		elif on_disk:
			return "the instances of the next patterns may not fit in max_disk"
		elif miner.size < 0 and miner._initial:
			return f"the initial patterns have more than {MAX_INSTANCES:,} instances"
		elif miner.size < 0:
			return f"the data has more than {MAX_INSTANCES:,} vertices and edges"
		else:
			miner.skip()
	return ""


def _finish(miner: Miner) -> MiningResult:
	"""End a search that did everything it was asked for."""
	if not miner._search.sizes[-1].patterns and (miner.size >= 1 or miner._initial):
		why = "no larger pattern has enough instances"
		if miner._initial and not miner._num_found:
			why = "no initial pattern has enough instances"
		elif not miner.result(True).exhaustive:
			why = "no pattern grown from the beam has enough instances"
		elif miner.settings.search == BRANCH_AND_BOUND:
			why = "no larger pattern can be among the best"
		if miner.settings.filter:
			why += " and passes the filter"
		return miner.finish(True, why)
	return miner.finish(True, f"it reached max_size {miner.settings.max_size}")
