#!/data/data/com.termux/files/usr/bin/env bash
# Convenience launcher: `bash run.sh EURUSD --loop --interval 300`
set -e
cd "$(dirname "$0")"
exec python -m fx_oracle "$@"
