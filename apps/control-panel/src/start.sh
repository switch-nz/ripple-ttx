#!/usr/bin/env bash
# Starts the panel on a RIPPLE server. HOST, PORT and DATA_DIR come from the
# ripple-control-panel service. Settings and state live in DATA_DIR.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
exec python3 ripple_panel.py --config "$DATA_DIR/config.json" --host "$HOST" --port "$PORT"
