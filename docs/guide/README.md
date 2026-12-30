# Guide

These pages show how to use ITGM. Their examples run from the repository's root folder,
on the [example graphs](../examples/).

[**Command-Line Tools**](command-line.md) is the quickest way to see what ITGM does,
because it needs no programming. It gets a graph's codeword and its length, decodes it
again, scores a pattern by how well it compresses a graph, and converts files. It also
introduces the choices that come back everywhere else, such as the graph type and the
code settings.

[**Using ITGM in Python**](python.md) does the same from your own programs. It builds
graphs from scratch, explains the graph types and the settings more fully, and finds and
chooses the instances of a pattern to compress by.

Both of those start from a pattern that you already have. [**Finding
Patterns**](mining.md) lets ITGM look for the best ones instead. It works through two
versions of a small example, on the command line and in Python, and then turns to larger
graphs: saving and resuming a search, searches that do not try everything, and ranking
or filtering patterns with your own functions.

[**Finding Anomalies**](anomalies.md) is a second step after that. The separate command
`itgad` takes the best pattern of a search as what is normal, and looks for the places that
almost follow it.

By then you will have met several kinds of files. [**File Formats**](file-formats.md)
describes each of them: graphs, label names, instances, and the folders that a search
saves. It is mostly for looking things up, when you write your own graphs or read ITGM's
results with another program. It also covers converting to and from other formats.

[**Using ITGM in C++**](cpp.md) is for programs that need the library without Python. It
shows how to build it and how each part looks in C++, and leaves the ideas to the Python
page. The complete programs are in [`cpp/`](cpp/).

The guide says what the numbers are, but not where they come from. That is in the
[theory](../theory/).
