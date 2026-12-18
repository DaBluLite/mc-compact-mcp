#!/usr/bin/env bash
# Run only on the Linux host that should serve the public connector.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
export MC_UID="$(id -u)" MC_GID="$(id -g)"
if [[ $MC_UID == 0 ]]; then
    echo "Use a non-root account with Docker Compose access." >&2
    exit 1
fi

compose() { docker compose "$@"; }
node() { compose exec -T tailscale tailscale "$@"; }
new_key() {
    python3 -c 'import secrets; print(secrets.token_hex(32))' > .runtime/access/key.new
    mv .runtime/access/key.new .runtime/access/key
}

case "${1:-}" in
    init)
        mkdir -p .runtime/{access,lidl}
        [[ -s .runtime/access/key ]] || new_key
        compose build recipes
        compose up -d tailscale
        echo "Follow the Tailscale sign-in URL in these logs if prompted. Press Ctrl-C when connected."
        compose logs -f --tail=30 tailscale
        ;;
    login)
        compose run --rm --no-deps recipes monsieur-cuisine-cli \
            --lang "${2:-en-US}" --session-file /data/session.json auth login --browser
        ;;
    up)
        node status --json | python3 -c '
import json, sys
status = json.load(sys.stdin)
if status["BackendState"] != "Running":
    sys.exit("Finish Tailscale login first")
print(status["Self"]["DNSName"].rstrip("."))
' > .runtime/access/host.new
        mv .runtime/access/host.new .runtime/access/host
        [[ -s .runtime/lidl/session.json ]] || { echo "Run ./deploy.sh login first"; exit 1; }
        compose up -d --build --wait --wait-timeout 90 recipes
        node funnel --bg --https=443 http://127.0.0.1:8000
        echo "Claude connector URL: https://$(cat .runtime/access/host)/mcp"
        ;;
    check)
        compose exec -T recipes python -m mc_compact.check
        node funnel status
        ;;
    rotate)
        new_key
        compose restart recipes
        echo "Update Claude with the new key in .runtime/access/key."
        ;;
    down)
        compose down
        ;;
    *)
        echo "Usage: ./deploy.sh {init|login [locale]|up|check|rotate|down}" >&2
        exit 2
        ;;
esac
