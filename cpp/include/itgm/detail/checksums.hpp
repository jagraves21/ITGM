// itgm/detail/checksums.hpp -- the checksums of results folders (not public API).
#pragma once

#include <cstdint>
#include <string_view>

namespace itgm::detail {

// Both as zlib computes them.
std::uint32_t crc32(std::string_view data);
std::uint32_t adler32(std::string_view data);

} // namespace itgm::detail
