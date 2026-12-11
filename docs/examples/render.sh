#!/usr/bin/env bash
# Renders each example figure, docs/examples/<name>/<name>.tex, to an SVG beside
# it. Needs latex and dvisvgm (TeX Live). With arguments, renders only those
# .tex files.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
if [ "$#" -gt 0 ]; then
	files=("$@")
else
	files=("$here"/*/*.tex)
fi

build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT

for tex in "${files[@]}"; do
	dir=$(cd "$(dirname "$tex")" && pwd)
	name=$(basename "$tex" .tex)
	echo "Rendering $dir/$name.svg"
	if ! (cd "$dir" && latex -interaction=nonstopmode -halt-on-error \
		-output-directory="$build" "$name.tex" >"$build/$name.out" 2>&1); then
		cat "$build/$name.out"
		exit 1
	fi
	# Text becomes paths, so the SVG needs no fonts.
	dvisvgm --no-fonts --bbox=papersize --verbosity=1 \
		--output="$dir/$name.svg" "$build/$name.dvi"
done
