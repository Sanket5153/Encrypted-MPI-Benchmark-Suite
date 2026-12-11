#!/usr/bin/env bash
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [[ $# -eq 0 && -t 0 ]]; then
    exec python3 "$HERE/scripts/menu.py"
fi
case "${1:-}" in
    menu) shift; exec python3 "$HERE/scripts/menu.py" "$@" ;;
    --install|install) shift; exec python3 "$HERE/scripts/installer.py" "$@" ;;
    --install-status) shift; exec python3 "$HERE/scripts/installer.py" --status "$@" ;;
    --compilation-report) shift; exec python3 "$HERE/scripts/installer.py" --report "$@" ;;
    --install-resume) shift; exec python3 "$HERE/scripts/installer.py" "$@" ;;
esac
exec python3 "$HERE/scripts/embs.py" "$@"
