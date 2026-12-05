#!/usr/bin/env bash
# webkey-recon.sh — recon + attack-surface kit cho site tĩnh (Cloudflare Pages / SPA)
# Dùng: ./webkey-recon.sh https://webkey.pages.dev/
# Kết quả đổ ra ./recon-<host>/
set -uo pipefail

TARGET="${1:-https://webkey.pages.dev/}"
TARGET="${TARGET%/}/"
HOST=$(printf '%s' "$TARGET" | sed -E 's#^https?://##; s#/.*$##')
OUT="recon-${HOST}"
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

mkdir -p "$OUT"/{pages,js,api}
echo "[*] target : $TARGET"
echo "[*] output : $OUT"

have() { command -v "$1" >/dev/null 2>&1; }

# ---------- 1. header / TLS / CDN ----------
echo "[1/8] headers + TLS"
curl -sSIL -A "$UA" --max-time 20 "$TARGET" -o "$OUT/headers.txt" || echo "  ! header fail"
curl -sS -A "$UA" --max-time 25 -D "$OUT/headers_root.txt" -o "$OUT/pages/index.html" "$TARGET" || echo "  ! root fail"
echo | openssl s_client -connect "${HOST}:443" -servername "$HOST" 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName > "$OUT/tls.txt" 2>/dev/null || true

# ---------- 2. HTML -> danh sách asset ----------
echo "[2/8] parse HTML"
sed -E 's/></>\n</g' "$OUT/pages/index.html" 2>/dev/null \
  | grep -oE '(src|href)="[^"]+"' | sed -E 's/^(src|href)="//; s/"$//' \
  | sed -E 's#^(\./)?/#/#' | sort -u > "$OUT/assets.txt" || true
wc -l < "$OUT/assets.txt" | xargs -I{} echo "  assets: {}"

# ---------- 3. tải JS + grep secret ----------
echo "[3/8] download JS bundles"
i=0
while read -r u; do
  case "$u" in
    *.js|*.mjs|*.jsx) ;;
    *) continue ;;
  esac
  [[ "$u" == http* ]] || u="${TARGET%/*}${u}"
  i=$((i+1))
  f="$OUT/js/$(printf '%s' "$u" | md5sum | cut -c1-10).js"
  curl -sS -A "$UA" --max-time 25 "$u" -o "$f" 2>/dev/null && echo "  [$i] $u"
done < "$OUT/assets.txt"

echo "[3b/8] grep secrets trong JS"
PATTERN='(api[_-]?key|apikey|secret|token|password|passwd|Authorization|Bearer [A-Za-z0-9._-]{10,}|sk_live_|pk_live_|AIza[0-9A-Za-z_-]{20,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|supabase|firebase|firebaseio|mongodb\+srv|postgres://|mysql://|redis://|s3\.amazonaws|cloudfront|admin|dashboard|/api/|graphql|internal|staging|dev\.|\.env)'
grep -rhoEI "$PATTERN" "$OUT/js" 2>/dev/null | sort | uniq -c | sort -rn > "$OUT/js_hits.txt" || true
grep -rhoEI "https?://[A-Za-z0-9._~:/?#@!$&*+,;=%-]{6,}" "$OUT/js" 2>/dev/null \
  | sed -E 's/[",);]+$//' | sort -u > "$OUT/endpoints_raw.txt" || true
echo "  js hits: $(wc -l < "$OUT/js_hits.txt" 2>/dev/null || echo 0) | urls: $(wc -l < "$OUT/endpoints_raw.txt" 2>/dev/null || echo 0)"

# ---------- 4. source map ----------
echo "[4/8] source map check"
while read -r u; do
  case "$u" in *.js) ;; *) continue ;; esac
  [[ "$u" == http* ]] || u="${TARGET%/*}${u}"
  code=$(curl -sS -o /dev/null -w '%{http_code}' -A "$UA" --max-time 15 "${u}.map")
  [[ "$code" == "200" ]] && echo "  !! MAP LEAK: ${u}.map"
done < "$OUT/assets.txt" | tee -a "$OUT/sourcemaps.txt"

# ---------- 5. path probe ----------
echo "[5/8] path probe"
PATHS="/robots.txt /sitemap.xml /_headers /_redirects /404.html /manifest.json /.well-known/security.txt
/admin /admin/ /login /dashboard /api /api/ /api/v1 /api/users /api/auth /graphql /graphiql
/.git/HEAD /.env /.env.local /config.json /package.json /backup.zip /.DS_Store /download
/upload /register /user /profile /panel /manage /dev /test /staging /debug /health /status"
for p in $PATHS; do
  r=$(curl -sS -o /dev/null -w '%{http_code} %{size_download}' -A "$UA" --max-time 12 -L "$TARGET$p" 2>/dev/null)
  code=${r%% *}
  case "$code" in
    200|201|204|301|302|401|403|500) printf '  %-3s %-10s %s\n' "$code" "${r##* }B" "/$p" ;;
  esac
done | sort -u | tee "$OUT/paths.txt"

# ---------- 6. subdomain / cert ----------
echo "[6/8] crt.sh subdomain"
curl -sS --max-time 30 "https://crt.sh/?q=%25.${HOST}&output=json" \
  | tr ',' '\n' | grep -oE '[A-Za-z0-9*._-]+\.'"${HOST//./\\.}" | sort -u > "$OUT/subdomains.txt" 2>/dev/null || true
echo "  subs: $(wc -l < "$OUT/subdomains.txt" 2>/dev/null || echo 0)"

# ---------- 7. tool nếu có ----------
echo "[7/8] scanners (nếu đã cài)"
if have nmap; then nmap -T4 -Pn -F "$HOST" -oN "$OUT/nmap.txt" >/dev/null 2>&1 && echo "  nmap -> $OUT/nmap.txt"; fi
if have nuclei; then
  cat "$OUT/endpoints_raw.txt" 2>/dev/null | grep -E "^"${TARGET//\//\\/} | head -40 > "$OUT/nuclei_targets.txt"
  nuclei -l "$OUT/nuclei_targets.txt" -severity low,medium,high,critical \
    -o "$OUT/nuclei.txt" -duc -silent >/dev/null 2>&1 && echo "  nuclei -> $OUT/nuclei.txt"
fi
if have ffuf; then
  WL=""
  for w in /usr/share/wordlists/dirb/common.txt /usr/share/seclists/Discovery/Web-Content/common.txt; do
    [[ -f "$w" ]] && WL="$w" && break
  done
  [[ -n "$WL" ]] && ffuf -u "${TARGET}FUZZ" -w "$WL" -mc 200,204,301,302,401,403 \
    -t 40 -s -o "$OUT/ffuf.json" -of json >/dev/null 2>&1 && echo "  ffuf -> $OUT/ffuf.json"
fi

# ---------- 8. tổng hợp ----------
echo "[8/8] done"
{
  echo "TARGET: $TARGET"
  echo "TIME  : $(date -Is)"
  echo "ASSETS: $(wc -l < "$OUT/assets.txt" 2>/dev/null || echo 0)"
  echo "SECRET HITS: $(wc -l < "$OUT/js_hits.txt" 2>/dev/null || echo 0)"
  echo "ENDPOINTS: $(wc -l < "$OUT/endpoints_raw.txt" 2>/dev/null || echo 0)"
  echo "OPEN PATHS:"; cat "$OUT/paths.txt" 2>/dev/null
} > "$OUT/SUMMARY.txt"
cat "$OUT/SUMMARY.txt"
