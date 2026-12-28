#!/bin/sh
# Make shellcheck available, installing it only when it is missing.
#
# The package is installed with sudo on a hosted Linux runner, without sudo as root in a job
# container, and with Homebrew on macOS; this script picks the one that fits where it runs. POSIX
# sh, because it also runs in job containers that have no bash; CI runs it under dash.
#
# Usage: install.sh
# Options: --help  print this header

set -eu

if [ "${1:-}" = "--help" ]; then
    sed -n '2,/^$/s/^# \{0,1\}//p' "$0"
    exit 0
fi

fail() {
    echo "::error::$1" >&2
    exit 1
}

if command -v shellcheck >/dev/null 2>&1; then
    echo "shellcheck is already installed"
    exit 0
fi

if command -v brew >/dev/null 2>&1; then
    echo "Installing shellcheck with Homebrew"
    brew install shellcheck
elif command -v apt-get >/dev/null 2>&1; then
    if [ "$(id -u)" -eq 0 ]; then
        echo "Installing shellcheck with apt-get"
        apt-get update -q
        apt-get install -y -q shellcheck
    elif command -v sudo >/dev/null 2>&1; then
        echo "Installing shellcheck with sudo apt-get"
        sudo apt-get update -q
        sudo apt-get install -y -q shellcheck
    else
        fail "shellcheck is missing and this job is neither root nor able to use sudo"
    fi
else
    fail "shellcheck is missing and neither Homebrew nor apt-get is available to install it"
fi
