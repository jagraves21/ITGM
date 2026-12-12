// itgm/codes/config.hpp -- settings that the sender and receiver of a graph code
// agree on in advance.
#pragma once

#include "itgm/codes/canonical.hpp"
#include "itgm/codes/integers.hpp"
#include "itgm/codes/matrix.hpp"

namespace itgm::codes {

// Choices inside the graph codes that can be swapped without other changes.
//
// count_code picks the integer sent for the number of 1s in each incidence
// matrix. integer_code writes every integer a graph code sends: delta (default),
// gamma (the thesis) or omega. canonical_form picks the vertex and edge order the
// encoder uses; the decoder reads either, and lengths do not depend on it.
struct CodeConfig {
	CountCode count_code = CountCode::k_minus_n_plus_1;
	CanonicalForm canonical_form = CanonicalForm::refined;
	IntegerCode integer_code = IntegerCode::delta;

	friend bool operator==(const CodeConfig& a, const CodeConfig& b) {
		return a.count_code == b.count_code && a.canonical_form == b.canonical_form &&
		       a.integer_code == b.integer_code;
	}
	friend bool operator!=(const CodeConfig& a, const CodeConfig& b) {
		return !(a == b);
	}
};

} // namespace itgm::codes
