#!/bin/sh
# macOS and Linux installer: makes sure Python 3.10+ is there, then runs install.py. Options are passed on, see --help.
set -eu
here=$(cd "$(dirname "$0")" && pwd)

find_python() {
    for name in python3 python3.14 python3.13 python3.12 python3.11 python3.10 python; do
        if "$name" -c 'import sys, venv, ensurepip; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
            command -v "$name"
            return 0
        fi
    done
    return 1
}

if ! python=$(find_python); then
    echo "== Installing Python"
    sudo=""
    [ "$(id -u)" = 0 ] || sudo="sudo"
    if command -v brew >/dev/null 2>&1; then brew install python
    elif command -v apt-get >/dev/null 2>&1; then $sudo apt-get update && $sudo apt-get install -y python3 python3-venv
    elif command -v dnf >/dev/null 2>&1; then $sudo dnf install -y python3
    elif command -v pacman >/dev/null 2>&1; then $sudo pacman -S --noconfirm python
    else
        echo "Python 3.10+ is missing. Install it from https://www.python.org and run this again."
        exit 1
    fi
    if ! python=$(find_python); then
        echo "No Python 3.10+ found after installing. Install a newer version by hand and run this again."
        exit 1
    fi
fi
exec "$python" "$here/install.py" "$@"
