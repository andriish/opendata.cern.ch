#!/bin/bash
# Build fpdate (fpinfo with per-run date ranges) against an existing JADE build.
# usage: build_fpdate.sh [JADE source dir] [JADE build dir]
set -e
JADE=${1:-$HOME/Projects/JADE}
BUILD=${2:-$JADE/buildGNU64}
HERE=$(cd "$(dirname "$0")" && pwd)
DIR=$BUILD/test/CMakeFiles/fpinfo.dir
FLAGS=$(sed -n 's/^Fortran_FLAGS = //p' "$DIR/flags.make")
gfortran $FLAGS -c "$HERE/fpdate.f" -o "$HERE/fpdate.o"
# reuse the fpinfo link line, swapping in fpdate.o and the output name
LINK=$(sed -e "s#CMakeFiles/fpinfo.dir/src/fpinfo.f.o#$HERE/fpdate.o#" \
           -e "s#-o fpinfo #-o $HERE/fpdate #" \
           -e 's#-Wl,--dependency-file=[^ ]*##' "$DIR/link.txt")
(cd "$BUILD/test" && eval "$LINK")
echo "built $HERE/fpdate"
