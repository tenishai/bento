#!/usr/bin/env bash
# The service versions in env.sh, suite/Dockerfile and docs/building.md must agree.
cd "$(dirname "$0")/.." || exit 1
. ./env.sh
rc=0
for s in CABAL LIMINAL TECHNE DAEDALUS GOJIRA ERGON SERO BAB KOBO; do
  t=${s}_TAG; v=${!t}; n=${s,,}
  grep -q "$n $v" docs/building.md || { echo "docs/building.md does not say $n $v"; rc=1; }
  case $s in SERO|BAB|KOBO) continue ;; esac   # built from source, not from PyPI
  grep -qE "^ARG .*\b$s=${v#v}( |$)" suite/Dockerfile || { echo "suite/Dockerfile does not pin $s=${v#v}"; rc=1; }
done
[ $rc = 0 ] && echo "versions agree"
exit $rc
