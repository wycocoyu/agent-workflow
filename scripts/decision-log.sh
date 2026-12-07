#!/usr/bin/env bash
# Append one decision row to an append-only 6-column TSV trail (adapted from pstack show-me-your-work).
# Columns: ts, phase, decision, why, evidence, result.
# Protects against spreadsheet formula injection (CWE-1236) and network-mount truncate races.
#
# Usage: decision-log.sh <logfile> <phase> <decision> <why> <evidence> <result>
set -euo pipefail

if [ "$#" -ne 6 ]; then
	echo "usage: $0 <logfile> <phase> <decision> <why> <evidence> <result>" >&2
	exit 2
fi

logfile="$1"
shift

mkdir -p "$(dirname "$logfile")"

# Use >> (never >) so transient stat errors on shared/network mounts cannot wipe prior rows.
if [ ! -s "$logfile" ]; then
	printf 'ts\tphase\tdecision\twhy\tevidence\tresult\n' >> "$logfile"
fi

clean() {
	local v
	v=$(printf '%s' "$1" | tr '\t\n\r' '   ' | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
	case "$v" in
	=*|+*|-*|@*) v="'$v" ;;
	esac
	printf '%s' "$v"
}

ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
printf '%s\t%s\t%s\t%s\t%s\t%s\n' \
	"$ts" \
	"$(clean "$1")" \
	"$(clean "$2")" \
	"$(clean "$3")" \
	"$(clean "$4")" \
	"$(clean "$5")" >> "$logfile"
