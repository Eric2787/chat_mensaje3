#!/usr/bin/env bash
set -euo pipefail
pkill -f "GUI_CLIENT_P1/run.py" || true
echo "GUI_CLIENT_P1 detenido."
