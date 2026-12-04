#!/usr/bin/env bash
#
# Test the production nginx config on your own machine before touching the
# Droplet. Runs the same image as docker-compose.prod.yml with every template
# switched on (Django, EB site), using throwaway self-signed certificates.
#
#   ./ops/test-nginx-local.sh            # nginx -t + a few redirect checks
#   ./ops/test-nginx-local.sh /some/path # also show where /some/path goes
#
# Needs Docker and openssl (on Windows: run it inside WSL, e.g.
#   wsl -d Ubuntu -e bash /mnt/c/<path to repo>/ops/test-nginx-local.sh ).
# Upstreams (web, eb_frontend, eb_wp_nginx) do not exist here, so proxied pages
# answer 502. That is expected: only nginx -t, redirects and 404s are tested.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
IMAGE="$(awk '/^  nginx:/{f=1} f&&/image:/{print $2; exit}' "$REPO/docker-compose.prod.yml")"
NAME=gclp_nginx_localtest
PORT=18443
T="$(mktemp -d)"
cleanup() { docker rm -f "$NAME" >/dev/null 2>&1 || true; rm -rf "$T"; }
trap cleanup EXIT

mkdir -p "$T/templates" "$T/le/live"
cp "$REPO"/nginx/templates/*.template "$T/templates/"
cp "$REPO/nginx/eb-site.conf.template.example" "$T/templates/eb-site.conf.template"
for d in gclp.test eb.test admin.eb.test; do
  mkdir -p "$T/le/live/$d"
  openssl req -x509 -nodes -newkey rsa:2048 -days 1 -subj "/CN=$d" \
    -keyout "$T/le/live/$d/privkey.pem" -out "$T/le/live/$d/fullchain.pem" 2>/dev/null
  # default.conf.template staples OCSP and needs chain.pem as well.
  cp "$T/le/live/$d/fullchain.pem" "$T/le/live/$d/chain.pem"
done

docker rm -f "$NAME" >/dev/null 2>&1 || true
docker run -d --name "$NAME" --add-host web:127.0.0.1 \
  -e DOMAIN=gclp.test -e WWW_DOMAIN=www.gclp.test -e HSTS_MAX_AGE=0 -e ADMIN_PATH_RE=admin \
  -e EB_FRONTEND_DOMAIN=eb.test -e EB_WP_DOMAIN=admin.eb.test \
  -e UMAMI_DOMAIN=umami-disabled.invalid \
  -v "$T/templates:/etc/nginx/templates:ro" -v "$REPO/nginx/snippets:/etc/nginx/snippets:ro" \
  -v "$T/le:/etc/letsencrypt:ro" -p "127.0.0.1:$PORT:443" "$IMAGE" >/dev/null
sleep 3

if [ "$(docker inspect -f '{{.State.Status}}' "$NAME")" != running ]; then
  echo "FAIL: nginx did not start:"; docker logs "$NAME" 2>&1 | grep -E "emerg|error" | tail -5
  exit 1
fi
echo "== nginx -t"
docker exec "$NAME" nginx -t 2>&1 | grep -v ssl_stapling

check() {  # host path
  printf '%-14s %-70s -> ' "$1" "$2"
  curl -sk -o /dev/null -w '%{http_code} %{redirect_url}\n' \
    --resolve "$1:$PORT:127.0.0.1" "https://$1:$PORT$2"
}
echo "== EB site (eb.test = everywhereborder.org, admin.eb.test = admin.)"
check eb.test /wp-content/uploads/2025/06/GT-contracts.xlsx
check eb.test "/wp-content/uploads/x.pdf?download=1"
check eb.test /wp-content/uploads/.env
check eb.test /biometrics-mx-ca/
check eb.test /border-externalization-in-americas
check eb.test /resources
check eb.test /.git/config
for p in "$@"; do check eb.test "$p"; done
echo "== Django site (502 = proxied to the app, fine here)"
check gclp.test /
check gclp.test /.env
