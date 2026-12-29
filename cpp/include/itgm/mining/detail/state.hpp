// itgm/mining/detail/state.hpp -- search.txt, which holds a SearchState (not public
// API).
#pragma once

#include <functional>
#include <string>
#include <utility>
#include <vector>

#include "itgm/graphs/dataset.hpp"
#include "itgm/mining/detail/folder.hpp"
#include "itgm/mining/detail/values.hpp"
#include "itgm/mining/state.hpp"

namespace itgm::mining::detail {

// The lines after the run number. lists are the names of the files with instances.
Lines state_lines(const SearchState& state, const std::vector<std::string>& lists,
                  bool theoretical, bool collection);

// The state that state_lines wrote, without the patterns and links, and the names of
// the files with instances. read_graphs gives those of search.itgm, which has none if
// it is not called.
std::pair<SearchState, std::vector<std::string>>
parse_state(const Values& values, const Lines& lines,
            const std::function<Dataset()>& read_graphs, const Progress& progress,
            bool collection);

} // namespace itgm::mining::detail
