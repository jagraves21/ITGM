#include "itgm/compression/header.hpp"

#include <vector>

namespace itgm::compression {

namespace {

enum class Question { loops, hyper, vertex, undirected, directed, all_directed };

// The questions sent, in order.
std::vector<Question> questions(const GraphType& t, bool ports) {
	std::vector<Question> out;
	if (t.loops) {
		out.push_back(Question::loops);
	}
	if (t.hyper) {
		out.push_back(Question::hyper);
	}
	if (t.vertex_labeling == Labeling::multi) {
		out.push_back(Question::vertex);
	}
	if (t.undirected_labeling == Labeling::multi) {
		out.push_back(Question::undirected);
	}
	if (t.directed_labeling == Labeling::multi) {
		out.push_back(Question::directed);
	}
	if (ports && t.directedness == Directedness::mixed &&
	    t.vertex_labeling == Labeling::multi) {
		out.push_back(Question::all_directed);
	}
	return out;
}

bool answer(const GraphType& content, Question q) {
	switch (q) {
	case Question::loops:
		return content.loops;
	case Question::hyper:
		return content.hyper;
	case Question::vertex:
		return content.vertex_labeling == Labeling::multi;
	case Question::undirected:
		return content.undirected_labeling == Labeling::multi;
	case Question::directed:
		return content.directed_labeling == Labeling::multi;
	case Question::all_directed:
		return content.directedness == Directedness::directed;
	}
	return false;
}

void set_answer(GraphType& content, Question q, bool yes) {
	const Labeling labeling = yes ? Labeling::multi : Labeling::single;
	switch (q) {
	case Question::loops:
		content.loops = yes;
		break;
	case Question::hyper:
		content.hyper = yes;
		break;
	case Question::vertex:
		content.vertex_labeling = labeling;
		break;
	case Question::undirected:
		content.undirected_labeling = labeling;
		break;
	case Question::directed:
		content.directed_labeling = labeling;
		break;
	case Question::all_directed:
		content.directedness = yes ? Directedness::directed : Directedness::mixed;
		break;
	}
}

} // namespace

GraphType content_type(const Graph& data, const GraphType& data_type) {
	const GraphType& m = data.minimal_type();
	GraphType out = data_type;
	out.loops = data_type.loops && m.loops;
	out.hyper = data_type.hyper && m.hyper;
	for (Part part : parts) {
		if (data_type.labeling(part) == Labeling::multi &&
		    m.labeling(part) != Labeling::multi) {
			out.set_labeling(part, Labeling::single);
		}
	}
	if (data_type.directedness == Directedness::mixed &&
	    m.directedness == Directedness::directed) {
		out.directedness = Directedness::directed;
	}
	return out;
}

std::uint64_t header_length(const GraphType& data_type, bool ports) {
	return questions(data_type, ports).size();
}

void encode_header(codes::BitWriter& writer, const GraphType& data_type,
                   const GraphType& content, bool ports) {
	for (Question q : questions(data_type, ports)) {
		writer.write_bit(answer(content, q) ? 1 : 0);
	}
}

GraphType decode_header(codes::BitReader& reader, const GraphType& data_type,
                        bool ports) {
	GraphType out = data_type;
	for (Question q : questions(data_type, ports)) {
		set_answer(out, q, reader.read_bit() == 1);
	}
	return out;
}

} // namespace itgm::compression
