#!/usr/bin/env bash
# Shared helpers for bash scripts in `bs/`.
# Safe to source repeatedly (e.g. via `bash-head.sh` and `backend/config`).

[[ ${_BS_COMMON_LOADED:-} == true ]] && return 0
readonly _BS_COMMON_LOADED=true
# The script layout is documented in README.md (#script-conventions).

# depends on: files & folders
declare -r readme='bs/README.md'

# die <message…>: prints the message to stderr and exits with 1
die() {
	echo "$*" >&2
	exit 1
}

# isHelp "$@": succeeds when `-h`/`--help` is among the arguments
isHelp() {
	local arg
	for arg in "$@"; do
		[[ $arg == '-h' || $arg == '--help' ]] && return 0
	done
	return 1
}

# echoReadmeInfo [usage [option…]]
# Prints the section of $readme describing the running script (heading matched by name,
# e.g. `bs/lint` finds `bs/lint [--fix]`), followed by usage and options ("--name: description").
echoReadmeInfo() {
	local -r script="bs/${0##*bs/}"
	local -r usage=${1:-}
	[[ $# -gt 0 ]] && shift
	awk -v script="$script" '
		/^```/ { fence = !fence }
		!fence && found && /^#+ / { exit }
		found {
			if (NF) { printf "%s", pending; pending = ""; print; started = 1 }
			else if (started) pending = pending "\n"
		}
		!fence && /^#+ / {
			heading = $0; sub(/^#+ /, "", heading)
			if (index(heading, script) == 1 && substr(heading, length(script) + 1) ~ /^([ .]|$)/) found = 1
		}
	' "$readme"

	printf '\nUsage: %s%s [options]\n\n' "$script" "${usage:+ $usage}"
	printf 'Options:\n'
	local option
	for option in "$@"; do
		printf '%s\n' "$option"
	done
	printf '%s\n' '-h, --help: Show this help'
}

# run_step <label> <verbose:true|false> <cmd> [args…]
# Prints `… label`, then `✓ label`/`✗ label` (on a TTY and when not verbose).
# Without a TTY (CI), prints only the final `✓`/`✗` label.
# Output of the command is shown only on failure; returns the exit code of the command.
run_step() {
	local -r label=$1 verbose=$2
	shift 2
	local output='' code=0 live=false
	[[ $verbose == false && -t 1 ]] && live=true
	[[ $live == true ]] && printf '… %s' "$label"
	if [[ $verbose == true ]]; then
		"$@" || code=$?
	else
		output=$("$@" 2>&1) || code=$?
	fi
	if [[ $code -eq 0 ]]; then
		if [[ $live == true ]]; then
			printf '\r\033[K✓ %s\n' "$label"
		else
			printf '✓ %s\n' "$label"
		fi
		return 0
	fi
	if [[ $live == true ]]; then
		printf '\r\033[K✗ %s\n' "$label"
	else
		printf '✗ %s\n' "$label"
	fi
	[[ -n $output ]] && echo "$output" >&2
	return "$code"
}
