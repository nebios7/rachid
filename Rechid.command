#!/bin/bash
# Fallback launcher: start Rechid and open its web chat UI.
set -euo pipefail
DIR="$(cd "$(dirname "$0")" && pwd)"
exec "$DIR/rechid" chat