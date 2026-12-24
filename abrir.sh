#!/bin/bash
# Abre el editor en Linux. La primera vez instala lo necesario.
cd "$(dirname "$(readlink -f "$0")")" || exit 1
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt || { rm -rf .venv; exit 1; }
fi
exec .venv/bin/python main.py "$@"
