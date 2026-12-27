// itgm/codes/permutations.hpp -- permutations of the vertices of a graph, such as its
// automorphisms.
#pragma once

#include <vector>

namespace itgm::codes {

// a[x] is where vertex x goes.
using Permutation = std::vector<int>;

// The permutation of 0 .. n-1 that moves nothing.
Permutation identity(int n);
// First b, then a.
Permutation compose(const Permutation& a, const Permutation& b);
Permutation inverse(const Permutation& a);
// At most n (n - 1) / 2 permutations of 0 .. n-1 that generate the same group as
// generators (Sims' filter).
std::vector<Permutation> reduced(const std::vector<Permutation>& generators, int n);

} // namespace itgm::codes
