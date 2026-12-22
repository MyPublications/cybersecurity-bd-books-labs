#!/usr/bin/env bash
set -euo pipefail

# Passive external domain hygiene check (SPF, DMARC, TLS, HTTP security headers)
# Run ONLY against domains you own, operate, or have written authorization to assess.

DOMAIN="${1:-example.com}"

for cmd in dig openssl curl; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: required command '$cmd' not found. Install dnsutils, openssl, and curl." >&2
    exit 1
  fi
done

echo "=== Passive Hygiene Audit for: $DOMAIN ==="

echo "[1] SPF Record:"
dig +short TXT "$DOMAIN" | grep -i "v=spf1" || echo "MISSING SPF"

echo "[2] DMARC Policy:"
DMARC_RECORD="$(dig +short TXT "_dmarc.$DOMAIN" | grep -i "v=DMARC1" || true)"
if [ -n "$DMARC_RECORD" ]; then
  echo "$DMARC_RECORD"
else
  echo "MISSING DMARC"
fi

echo "[3] TLS Certificate Expiry:"
echo | openssl s_client -servername "$DOMAIN" -connect "$DOMAIN:443" 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates 2>/dev/null || echo "NO HTTPS/TLS ON 443"

echo "[4] Security Headers (HSTS / CSP / X-Frame-Options / X-Content-Type-Options):"
curl -sSI --max-time 10 "https://$DOMAIN" \
  | tr -d '\r' \
  | grep -iE "^(strict-transport-security|content-security-policy|x-frame-options|x-content-type-options):" \
  || echo "NO KEY SECURITY HEADERS DETECTED"
