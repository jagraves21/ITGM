"""Bit strings and bit-level reading and writing.

A :class:`Bits` is an immutable string of bits. :class:`BitWriter` builds one
by appending fixed-width unsigned integers, and :class:`BitReader` reads them
back. Bits are written most significant first.
"""

from __future__ import annotations

from itgm.errors import CodeError, DecodeError


def _check_width(value: int, width: int) -> None:
	if isinstance(width, bool) or not isinstance(width, int) or width < 0:
		raise CodeError(f"width must be an int >= 0, got {width!r}")
	if isinstance(value, bool) or not isinstance(value, int) or value < 0:
		raise CodeError(f"value must be an int >= 0, got {value!r}")
	if value >> width:
		raise CodeError(f"value {value} does not fit in {width} bits")


class Bits:
	"""An immutable string of bits, such as a codeword.

	``str(bits)`` gives the bits as ``"0"`` and ``"1"`` characters, and
	``len(bits)`` is the number of bits.
	"""

	__slots__ = ("_s",)

	def __init__(self, text: str = "") -> None:
		if not isinstance(text, str) or text.strip("01"):
			raise CodeError(f"bits must be a string of 0s and 1s, got {text!r}")
		self._s = text

	@classmethod
	def from_str(cls, text: str) -> Bits:
		"""Parse ``"0010 0001"``; spaces and underscores are ignored."""
		return cls(text.replace(" ", "").replace("_", ""))

	@classmethod
	def from_int(cls, value: int, width: int) -> Bits:
		"""``value`` in binary, padded with leading zeros to ``width`` bits."""
		_check_width(value, width)
		return cls(format(value, "b").zfill(width) if width else "")

	@classmethod
	def from_bytes(cls, data: bytes, length: int) -> Bits:
		"""The first ``length`` bits of ``data`` (the inverse of :meth:`to_bytes`)."""
		if length < 0 or length > 8 * len(data):
			raise CodeError(f"cannot take {length} bits from {len(data)} bytes")
		if not data:
			return cls()
		text = format(int.from_bytes(data, "big"), "b").zfill(8 * len(data))
		return cls(text[:length])

	def to_bytes(self) -> bytes:
		"""The bits padded with zeros at the end to a whole number of bytes."""
		if not self._s:
			return b""
		nbytes = (len(self._s) + 7) // 8
		return int(self._s.ljust(8 * nbytes, "0"), 2).to_bytes(nbytes, "big")

	def to_int(self) -> int:
		"""The bits read as one unsigned binary number (0 for no bits)."""
		return int(self._s, 2) if self._s else 0

	def __str__(self) -> str:
		return self._s

	def __repr__(self) -> str:
		return f"Bits({self._s!r})"

	def __len__(self) -> int:
		return len(self._s)

	def __eq__(self, other: object) -> bool:
		if not isinstance(other, Bits):
			return NotImplemented
		return self._s == other._s

	def __hash__(self) -> int:
		return hash(self._s)

	def __add__(self, other: Bits) -> Bits:
		if not isinstance(other, Bits):
			return NotImplemented
		return Bits(self._s + other._s)


class BitWriter:
	"""Appends bits; :meth:`bits` returns everything written so far."""

	__slots__ = ("_chunks", "_length")

	def __init__(self) -> None:
		self._chunks: list[str] = []
		self._length = 0

	def write(self, value: int, width: int) -> None:
		"""Append ``value`` as an unsigned ``width``-bit number."""
		_check_width(value, width)
		if width:
			self._chunks.append(format(value, "b").zfill(width))
			self._length += width

	def write_bit(self, bit: int) -> None:
		"""Append a single bit (0 or 1)."""
		if bit not in (0, 1):
			raise CodeError(f"a bit must be 0 or 1, got {bit!r}")
		self._chunks.append("1" if bit else "0")
		self._length += 1

	def write_bits(self, bits: Bits) -> None:
		"""Append a :class:`Bits`."""
		self._chunks.append(str(bits))
		self._length += len(bits)

	def __len__(self) -> int:
		return self._length

	def bits(self) -> Bits:
		"""Everything written so far."""
		text = "".join(self._chunks)
		self._chunks = [text]
		return Bits(text)


class BitReader:
	"""Reads bits from a :class:`Bits`, from the front.

	Reading past the end raises :class:`~itgm.errors.DecodeError`.
	"""

	__slots__ = ("_s", "_pos")

	def __init__(self, bits: Bits | str) -> None:
		self._s = str(bits) if isinstance(bits, Bits) else str(Bits(bits))
		self._pos = 0

	@property
	def position(self) -> int:
		"""The number of bits read so far."""
		return self._pos

	def remaining(self) -> int:
		"""The number of bits not read yet."""
		return len(self._s) - self._pos

	def at_end(self) -> bool:
		return self._pos == len(self._s)

	def read(self, width: int) -> int:
		"""Read ``width`` bits as an unsigned number (0 when ``width`` is 0)."""
		if width < 0:
			raise CodeError(f"width must be >= 0, got {width}")
		if width == 0:
			return 0
		end = self._pos + width
		if end > len(self._s):
			raise DecodeError(
				f"codeword ends after {len(self._s)} bits; needed {end - len(self._s)} "
				"more"
			)
		value = int(self._s[self._pos : end], 2)
		self._pos = end
		return value

	def read_bit(self) -> int:
		"""Read one bit."""
		return self.read(1)

	def count_zeros(self) -> int:
		"""Read 0 bits up to and including the next 1; return how many 0s there were."""
		i = self._s.find("1", self._pos)
		if i < 0:
			raise DecodeError("codeword ends inside a run of zeros")
		zeros = i - self._pos
		self._pos = i + 1
		return zeros
