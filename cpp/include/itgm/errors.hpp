// itgm/errors.hpp -- exceptions thrown by itgm, mirroring itgm.errors in Python.
#pragma once

#include <stdexcept>
#include <string>

namespace itgm {

// The base of every itgm exception.
class Error : public std::runtime_error {
public:
	using std::runtime_error::runtime_error;
};

// A graph, label alphabet or dataset is malformed.
class GraphError : public Error {
public:
	using Error::Error;
};

// A graph breaks a required GraphType.
class GraphTypeError : public GraphError {
public:
	using GraphError::GraphError;
};

// A file or other input in a graph or label-map format is malformed.
class FormatError : public GraphError {
public:
	using GraphError::GraphError;
};

// A value cannot be encoded, or a code is used outside its domain.
class CodeError : public Error {
public:
	using Error::Error;
};

// A bit string is not a valid codeword (truncated, out of range, or invalid).
class DecodeError : public CodeError {
public:
	using CodeError::CodeError;
};

// Instances, a pattern or a compressed graph do not fit the compression.
class CompressionError : public Error {
public:
	using Error::Error;
};

// A mining option is invalid, or a search cannot be finished.
class MiningError : public Error {
public:
	using Error::Error;
};

// A search reached its disk limit, or could not write to its folder.
class DiskError : public MiningError {
public:
	using MiningError::MiningError;
};

// A file cannot be opened or read (Python's OSError). what() is the reason, such
// as "No such file or directory"; filename() is the file.
class FileError : public Error {
public:
	FileError(std::string filename, const std::string& reason)
	    : Error(reason), filename_(std::move(filename)) {}

	const std::string& filename() const {
		return filename_;
	}

private:
	std::string filename_;
};

} // namespace itgm
