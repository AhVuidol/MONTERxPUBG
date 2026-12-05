#!/usr/bin/env bash
# boc.sh — 1 lenh: boc sach 1 web + test luon
#   ./boc.sh https://webkey.pages.dev/
#   ./boc.sh https://webkey.pages.dev/ --active     # them IDOR / RPC / race
set -u
T="${1:-}"
MODE="${2:-safe}"
if [ -z "$T" ]; then
  echo "usage: ./boc.sh <url> [safe|--active]"; exit 1
fi
PY=$(command -v python3 || command -v python)
OUT="out"
mkdir -p "$OUT"

echo "=============================================="
echo " BOC: $T"
echo "=============================================="
"$PY" boc.py "$T" --out "$OUT" --depth 2 || exit 1

echo
echo "=== KHOI PHUC SOURCE TU MAP ==="
if ls "$OUT"/maps/*.map >/dev/null 2>&1; then
  "$PY" unmap.py "$OUT/maps" "$OUT/src"
else
  echo "(khong co .map)"
fi

echo
echo "=== TEST ==="
"$PY" probe.py "$OUT/findings.json" $([ "$MODE" = "--active" ] && echo "--active" || echo "--safe")

echo
echo "=============================================="
echo " XONG. Doc:"
echo "   $OUT/report.md        <- tong hop, mo cai nay truoc"
echo "   $OUT/findings.json    <- data tho cho tool khac"
echo "   $OUT/js_pretty/       <- js da format, de doc"
echo "   $OUT/src/             <- source TypeScript goc (neu co .map)"
echo "   probe_report.txt      <- ket qua test"
echo "=============================================="
