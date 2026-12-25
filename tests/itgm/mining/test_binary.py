"""Tests for src/itgm/mining/binary.py."""

from array import array

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from itgm import DirectedEdge, Graph, UndirectedEdge
from itgm.errors import FormatError
from itgm.mining import binary
from itgm.mining.binary import (
	CHILDREN,
	INSTANCES,
	PARENTS,
	InstanceFile,
	InstanceWriter,
	RecordFile,
	RowPacker,
	number_width,
	write_records,
)
from itgm.mining.extend import Extender, Parent
from itgm.mining.places import canonical_generators
from tests.itgm.mining.helpers import ANY, cycle, mining_graphs, multi_label_graphs


def write_lists(path, lists, width=2, order=binary.MACHINE, run=5):
	out = InstanceWriter(path, run, width, order)
	for number, per_instance, numbers in lists:
		out.add(number, per_instance, array("i", numbers))
	out.close()


LISTS = [(3, 3, [3, 8, 12, 3, 8, 15, 3, 9, 20]), (7, 1, [65535]), (9, 2, [])]


def test_the_layout(tmp_path):
	"""Every byte of a small file, in the layout the design gives."""
	path = tmp_path / "x"
	write_lists(path, LISTS[:1], order="<")
	assert path.read_bytes() == bytes.fromhex(
		"4954474d494e5354"  # ITGMINST
		"04030201 0100 0200"  # byte-order mark, version 1, 2-byte numbers
		"0100000000000000"  # 1 record,
		"4000000000000000"  # at position 64
		"0500000000000000"  # run number
		"0300 0800 0c00 0300 0800 0f00 0300 0900 1400 000000000000"
		"0300000000000000 0300000000000000 2800000000000000"
		"03000000 947620bc"
	)


@pytest.mark.parametrize("order", ["<", ">"])
@pytest.mark.parametrize("width", [2, 4])
def test_lists_read_back_in_either_byte_order(tmp_path, order, width):
	path = tmp_path / "x"
	write_lists(path, LISTS, width, order)
	with InstanceFile(path, 5) as f:
		assert (f.order, f.width, f.run, len(f)) == (order, width, 5, 3)
		for number, per_instance, numbers in LISTS:
			record = f.record(number)
			assert record.position % 8 == 0
			assert record.per_instance == per_instance
			assert record.count * per_instance == len(numbers)
			assert list(f.numbers(record)) == numbers
		assert f.record(4) is None
		assert f.record(10) is None
		assert list(f.check()) == []


def test_a_list_can_be_loaded_while_the_file_grows(tmp_path):
	out = InstanceWriter(tmp_path / "x", 1, 2)
	for number, per_instance, numbers in LISTS:
		out.add(number, per_instance, array("i", numbers))
		for i, k, xs in LISTS:
			if i <= number:
				assert out.load(i) == (k, array("i", xs))
	out.close()


@pytest.mark.parametrize("order", ["<", ">"])
def test_searching_records(tmp_path, order):
	pairs = [(0, 1), (0, 5), (2, 3), (2, 4), (2, 5), (1 << 40, 7)]
	path = tmp_path / "x"
	with open(path, "wb") as f:
		write_records(f, CHILDREN, 1, pairs, order)
	with RecordFile(path, CHILDREN, 1) as f:
		assert list(f) == pairs
		assert f[1] == (0, 5)
		assert list(f.starting_with(2)) == pairs[2:5]
		assert list(f.starting_with(1 << 40)) == pairs[5:]
		assert list(f.starting_with(1)) == []
		with pytest.raises(IndexError):
			f[6]
	assert path.stat().st_size == 40 + 16 * len(pairs)


def damage(path, at, new):
	data = bytearray(path.read_bytes())
	data[at : at + len(new)] = new
	path.write_bytes(data)


@pytest.mark.parametrize(
	"at, new, message",
	[
		(0, b"X", "is not an ITGM file"),
		(8, b"\0\0", "byte-order mark is wrong"),
		(12, b"\x02\0" if binary.MACHINE == "<" else b"\0\x02", "has format version 2"),
		(14, b"\3\3", "instance numbers"),
		(20, b"\1", "ends before its last record"),
		(32, b"\7", "belongs to another run"),
	],
)
def test_a_damaged_header(tmp_path, at, new, message):
	path = tmp_path / "x"
	write_lists(path, LISTS)
	damage(path, at, new)
	with pytest.raises(FormatError, match=message):
		InstanceFile(path, 5)


def test_damaged_lists(tmp_path):
	path = tmp_path / "x"
	write_lists(path, LISTS)
	whole = path.read_bytes()
	damage(path, 42, b"\xff")
	with InstanceFile(path) as f:
		with pytest.raises(FormatError, match="pattern 3 do not match their checksum"):
			f.numbers(f.record(3))
		assert list(f.numbers(f.record(7))) == [65535]
		with pytest.raises(FormatError, match="is too long"):
			f.numbers(f.record(3)._replace(count=1000))
	for length in (0, 20, 39):
		path.write_bytes(whole[:length])
		with pytest.raises(FormatError, match="ends inside its header"):
			InstanceFile(path)
	path.write_bytes(whole[:-1])
	with pytest.raises(FormatError, match="ends before its last record"):
		InstanceFile(path)


def test_a_file_of_another_kind_or_out_of_order(tmp_path):
	path = tmp_path / "x"
	with open(path, "wb") as f:
		write_records(f, PARENTS, 1, [(2, 1), (1, 0)])
	with pytest.raises(FormatError, match="not an ITGM file of the kind ITGMCHLD"):
		RecordFile(path, CHILDREN)
	with RecordFile(path, PARENTS) as f:
		assert ["not sorted" in x for x in f.check()] == [True]
	assert INSTANCES != PARENTS


def test_number_width():
	assert number_width(Graph(1 << 16)) == 2
	assert number_width(Graph((1 << 16) + 1)) == 4


@settings(max_examples=150)
@given(
	st.one_of(
		mining_graphs(max_vertices=6, max_edges=8, labelings=ANY),
		multi_label_graphs(5, 5),
	)
)
def test_edges_are_filled_in_again(data):
	x, packer = Extender(data), RowPacker(data)
	level = [*x.single_vertices(), *x.single_edges()]
	for _ in range(2):
		new = []
		for g, found in level:
			per_instance, numbers = packer.pack(g, found)
			again = packer.unpack(g, per_instance, numbers)
			assert list(again) == list(found)
			if not data.minimal_type().multi:
				assert per_instance == g.num_vertices
			parent = Parent(x, g, found, canonical_generators(g))
			new += [(e.graph, e.collect()) for e in x.extensions(parent)]
		level = new[:20]


def test_edges_are_kept_only_for_a_choice():
	"""Parallel edges with different labels are told apart by the pattern."""
	ends = [UndirectedEdge([0, 1], x) for x in (0, 1)]
	for edges, expected in (
		(ends, 2),
		([ends[0], ends[0]], 3),
		([DirectedEdge(0, 1), DirectedEdge(1, 0)], 2),
	):
		data = Graph(2, edges)
		for g, found in Extender(data).single_edges():
			assert RowPacker(data).pack(g, found)[0] == expected


def test_instances_that_cannot_be():
	packer, triangle = RowPacker(cycle(4)), cycle(3)
	with pytest.raises(FormatError, match="an edge that the data lacks"):
		packer.unpack(triangle, 3, array("i", [0, 1, 2]))
	with pytest.raises(FormatError, match="cannot have 4 numbers"):
		packer.unpack(triangle, 4, array("i", [0, 1, 2, 3]))


def test_a_failed_write_closes_the_file(tmp_path):
	"""Windows cannot remove a file that is still open."""
	files, room = [], [1]

	def write(f, data):
		files.append(f)
		if not room:
			raise OSError("full")
		room.pop()
		f.write(data)

	out = InstanceWriter(tmp_path / "x", 1, 2, write=write)
	out.records[3] = binary.ListRecord(3, 0, 40, 1, 0)
	with pytest.raises(OSError, match="full"):
		out.close()
	with pytest.raises(OSError, match="full"):
		InstanceWriter(tmp_path / "y", 1, 2, write=write)
	assert len(files) == 3
	assert all(f.closed for f in files)
