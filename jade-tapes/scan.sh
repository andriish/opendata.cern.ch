#!/bin/bash
# usage: scan.sh <tapes dir> <fpdate exe> <result dir> <jobs>
T=$1; export FP=$2; export R=$3; J=$4
one() {
  rel=$1; out="$R/${rel//\//_}"
  [ -s "$out.done" ] && return 0
  GFORTRAN_CONVERT_UNIT=native "$FP" "$T/$rel" < /dev/null 2>&1 | grep -E '^RUNTAB +[0-9]|events with bank HEAD|number of runs|mean CM|FAIL|ERROR' > "$out.tmp"
  echo "rc=${PIPESTATUS[0]}" >> "$out.tmp"; mv "$out.tmp" "$out.done"
}
export -f one; export T
cd "$T" && find . -type f -name 'file*' -size +0 -printf '%P\n' | sort | xargs -P "$J" -I{} bash -c 'one "$@"' _ {}
echo finished $(ls "$R"/*.done | wc -l)
