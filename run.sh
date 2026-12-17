#!/bin/sh
set -eu
umask 077
root="$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)"
exec "${PYTHON:-python3}" -B "$root/app.py" "$@"
