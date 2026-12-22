#!/usr/bin/env bash
# Common head of all bash scripts in `bs/`: project root guard + shared helpers (`common.sh`).
# Failures are handled explicitly at call sites; see README.md (#error-handling).
if [[ ! . -ef "$(dirname -- "${BASH_SOURCE[0]}")/../.." ]]; then
	echo "You should run this script from the root of the project"
	exit 1
fi
. "$(dirname -- "${BASH_SOURCE[0]}")/"common.sh
