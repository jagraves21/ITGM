#include "cli/formats.hpp"

#include <algorithm>
#include <cctype>
#include <filesystem>

#include "itgm/detail/text.hpp"
#include "itgm/errors.hpp"
#include "itgm/io/formats.hpp"
#include "itgm/io/native.hpp"

namespace itgm::cli {

namespace fs = std::filesystem;
using detail::py_repr;

namespace {

const std::vector<Format>& formats() {
	static const std::vector<Format> all = {
	    {"itgm", {".itgm"}},
	    {"subdue", {".g"}},
	    {"gspan", {".gspan"}},
	    {"edgelist", {".edges", ".tsv", ".csv"}},
	    {"tu", {}, false, true},
	    {"graphml", {".graphml"}, true, false, true},
	    {"gml", {".gml"}, true, false, true},
	};
	return all;
}

const Format& format_named(const std::string& name) {
	for (const auto& f : formats()) {
		if (f.name == name) {
			return f;
		}
	}
	throw GraphError("unknown format " + py_repr(name));
}

std::string suffix(const std::string& path) {
	std::string ext = fs::path(path).extension().string();
	if (ext == ".") {
		ext.clear();
	}
	std::transform(ext.begin(), ext.end(), ext.begin(),
	               [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
	return ext;
}

std::string with_suffix(const std::string& path, const std::string& ext) {
	fs::path p(path);
	p.replace_extension(ext);
	return p.string();
}

std::optional<std::string> label_file(const std::string& path,
                                      const std::optional<std::string>& given) {
	if (given) {
		return given;
	}
	if (path == stdio) {
		return std::nullopt;
	}
	const std::string sibling = with_suffix(path, ".labels");
	if (fs::is_regular_file(sibling)) {
		return sibling;
	}
	return std::nullopt;
}

} // namespace

std::vector<std::string> format_names(bool writable_only) {
	std::vector<std::string> out;
	for (const auto& f : formats()) {
		if (!writable_only || f.writable) {
			out.push_back(f.name);
		}
	}
	return out;
}

Format detect(const std::string& path, const std::optional<std::string>& given,
              bool writing) {
	const Format* fmt = nullptr;
	if (given) {
		fmt = &format_named(*given);
	} else if (path == stdio) {
		fmt = &format_named("itgm");
	} else if (!writing && fs::is_directory(path)) {
		fmt = &format_named("tu");
	} else {
		const std::string ext = suffix(path);
		for (const auto& f : formats()) {
			if (std::find(f.extensions.begin(), f.extensions.end(), ext) !=
			    f.extensions.end()) {
				fmt = &f;
				break;
			}
		}
		if (!fmt) {
			throw GraphError(
			    "cannot tell the format of " + py_repr(path) +
			    " from its extension; use " + (writing ? "--to" : "--from") +
			    " with one of: " + detail::join(format_names(false), ", "));
		}
	}
	if (writing && !fmt->writable) {
		throw GraphError("the " + fmt->name + " format can only be read");
	}
	if (fmt->folder && path == stdio) {
		throw GraphError("the " + fmt->name + " format reads a folder, not stdin");
	}
	return *fmt;
}

[[noreturn]] void no_networkx() {
	throw GraphError("GraphML and GML need networkx, so only the Python tools read and "
	                 "write them: pip install \"itgm[networkx] @ "
	                 "git+https://github.com/jagraves21/ITGM.git\"");
}

void add_input_options(Parser& p, const std::string& metavar, const std::string& what,
                       bool optional) {
	p.add(Positional{"input", metavar, what, false, optional});
	Option from = opt({"--from"}, "from_format");
	from.choices = format_names(false);
	from.help = "input format (default: from the extension; itgm for stdin)";
	from.group = "input";
	p.add(from);
	Option labels = opt({"--labels"}, "labels");
	labels.metavar = "FILE";
	labels.help = "label names for an itgm input (default: the .labels file beside it)";
	labels.group = "input";
	p.add(labels);
	add_reading_options(p, "input");
	Option negative = opt({"--negative"}, "negative", true);
	negative.help =
	    "read a SUBDUE file's negative examples instead of the positive ones";
	negative.group = "input";
	p.add(negative);
}

void add_reading_options(Parser& p, const std::string& group) {
	Option directed = opt({"--edgelist-directed"}, "edgelist_directed", true);
	directed.help = "read an edge list's edges as directed";
	directed.group = group;
	p.add(directed);
	for (const char* which : {"vertex", "edge"}) {
		Option o =
		    opt({std::string("--") + which + "-label"}, std::string(which) + "_label");
		o.metavar = "KEY";
		o.default_value = "label";
		o.help = std::string("GraphML or GML ") + which +
		         " attribute holding labels (Python tools only)";
		o.group = group;
		p.add(o);
	}
}

Dataset read_input(const Args& args, Streams& s) {
	return read_file(*args.get("input"), args.get("from_format"), args.get("labels"),
	                 args, s, args.flag("negative"));
}

Dataset read_file(const std::string& path, const std::optional<std::string>& format,
                  const std::optional<std::string>& labels, const Args& args,
                  Streams& s, bool negative) {
	const Format fmt = detect(path, format);
	const bool from_stdin = path == stdio;
	const std::string name = from_stdin ? "<stdin>" : path;
	if (fmt.name == "itgm") {
		const auto lf = label_file(path, labels);
		return from_stdin ? io::read_dataset(s.in, name, lf)
		                  : io::read_dataset(path, lf);
	}
	if (labels) {
		throw GraphError("--labels applies only to an itgm input");
	}
	if (fmt.name == "subdue") {
		return from_stdin ? io::read_subdue(s.in, name, true, negative)
		                  : io::read_subdue(path, true, negative);
	}
	if (fmt.name == "gspan") {
		return from_stdin ? io::read_gspan(s.in, name) : io::read_gspan(path);
	}
	if (fmt.name == "edgelist") {
		const bool d = args.flag("edgelist_directed");
		return from_stdin ? io::read_edgelist(s.in, name, d)
		                  : io::read_edgelist(path, d);
	}
	if (fmt.name == "tu") {
		return io::read_tudataset(path);
	}
	no_networkx();
}

void write_output(const Dataset& data, const std::string& path, const Format& fmt,
                  std::optional<std::string> labels, Streams& s) {
	const bool to_stdout = path == stdio;
	if (fmt.name == "itgm") {
		if (!labels && !to_stdout && data.label_maps().any()) {
			labels = with_suffix(path, ".labels");
		}
		if (to_stdout) {
			io::write_dataset(data, s.out, labels);
		} else {
			io::write_dataset(data, path, labels);
		}
		return;
	}
	if (labels) {
		throw GraphError("--out-labels applies only to an itgm output");
	}
	if (fmt.name == "subdue") {
		to_stdout ? io::write_subdue(data, s.out) : io::write_subdue(data, path);
	} else if (fmt.name == "gspan") {
		to_stdout ? io::write_gspan(data, s.out) : io::write_gspan(data, path);
	} else if (fmt.name == "edgelist") {
		to_stdout ? io::write_edgelist(data, s.out) : io::write_edgelist(data, path);
	} else {
		no_networkx();
	}
}

} // namespace itgm::cli
