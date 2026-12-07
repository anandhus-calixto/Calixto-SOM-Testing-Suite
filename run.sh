#!/bin/bash
cd "$(dirname "$(readlink -f "$0")")"
# source venv/bin/activate   # uncomment if you use a virtualenv
exec python3 main.py
