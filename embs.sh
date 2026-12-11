#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
case "${1:-}" in
    --install|install) shift; exec python3 "$HERE/scripts/installer.py" "$@" ;;
    --install-status) shift; exec python3 "$HERE/scripts/installer.py" --status "$@" ;;
    --compilation-report) shift; exec python3 "$HERE/scripts/installer.py" --report "$@" ;;
    --install-resume) shift; exec python3 "$HERE/scripts/installer.py" "$@" ;;
esac
exec python3 "$HERE/scripts/embs.py" "$@"
