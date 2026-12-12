// Helpers for the file format tests: the cases in tests/vectors/io/cases.json.
#pragma once

#include <sstream>
#include <string>

#include "itgm/errors.hpp"
#include "itgm/io/formats.hpp"
#include "itgm/io/label_maps.hpp"
#include "itgm/io/native.hpp"

#include "support.hpp"

namespace itgm_test {

// Reads the file of a "reads" case with its reader and options.
inline itgm::Dataset read_case(const json& c) {
	const std::string reader = c.at("reader");
	const std::string path = repo_path(c.at("path"));
	const json& o = c.at("options");
	if (reader == "itgm") {
		std::optional<std::string> labels;
		if (o.contains("labels")) {
			labels = repo_path(o.at("labels"));
		}
		return itgm::io::read_dataset(path, labels);
	}
	if (reader == "subdue") {
		return itgm::io::read_subdue(path, o.value("e_directed", true),
		                             o.value("negative", false));
	}
	if (reader == "gspan") {
		return itgm::io::read_gspan(path);
	}
	if (reader == "edgelist") {
		return itgm::io::read_edgelist(path, o.value("directed", false));
	}
	REQUIRE(reader == "tu");
	return itgm::io::read_tudataset(path);
}

// Writes d with a writer named in the "writes" of a case.
inline std::string write_with(const std::string& writer, const itgm::Dataset& d) {
	if (writer == "itgm") {
		return itgm::io::format_dataset(d);
	}
	if (writer == "labels") {
		return itgm::io::format_label_maps(d.label_maps());
	}
	if (writer == "subdue") {
		return itgm::io::format_subdue(d);
	}
	if (writer == "gspan") {
		return itgm::io::format_gspan(d);
	}
	REQUIRE(writer == "edgelist");
	return itgm::io::format_edgelist(d);
}

// Reads text with a reader named in an "errors" case; returns the error message,
// or "no error".
inline std::string read_error(const std::string& reader, const std::string& text) {
	std::istringstream in(text);
	try {
		if (reader == "itgm") {
			itgm::io::read_dataset(in);
		} else if (reader == "labels") {
			itgm::io::read_label_maps(in);
		} else if (reader == "subdue") {
			itgm::io::read_subdue(in);
		} else if (reader == "gspan") {
			itgm::io::read_gspan(in);
		} else {
			REQUIRE(reader == "edgelist");
			itgm::io::read_edgelist(in);
		}
	} catch (const itgm::GraphError& e) {
		return e.what();
	}
	return "no error";
}

// Checks every case of cases.json that a reader handles: what it reads, what each
// writer makes of it, and the errors bad input raises.
inline void check_reader(const std::string& reader) {
	const json data = load_vectors("io/cases.json");
	int reads = 0;
	for (const json& c : data.at("reads")) {
		if (c.at("reader") != reader) {
			continue;
		}
		++reads;
		CAPTURE(c.at("path").get<std::string>());
		CAPTURE(c.at("options").dump());
		const itgm::Dataset d = read_case(c);
		CHECK(d == dataset_of(c.at("dataset")));
		for (const auto& item : c.at("writes").items()) {
			// CAPTURE cannot capture structured bindings in C++17.
			const std::string writer = item.key();
			const auto& expected = item.value();
			CAPTURE(writer);
			if (expected.contains("text")) {
				CHECK(write_with(writer, d) == expected.at("text").get<std::string>());
			} else {
				std::string message = "no error";
				try {
					write_with(writer, d);
				} catch (const itgm::GraphError& e) {
					message = e.what();
				}
				CHECK(message == expected.at("error").get<std::string>());
			}
		}
	}
	for (const json& c : data.at("errors")) {
		if (c.at("reader") == reader) {
			++reads;
			CAPTURE(c.at("text").get<std::string>());
			CHECK(read_error(reader, c.at("text")) == c.at("error").get<std::string>());
		}
	}
	CHECK(reads > 0);
}

} // namespace itgm_test
