#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
unmap.py - khoi phuc source goc tu .map
Usage: python3 unmap.py out/maps out/src
Neu map khong co sourcesContent -> chi in danh sach ten file goc (van biet duoc cau truc project).
"""
import sys, os, json, glob, re

def safe(p):
    p = p.replace("\\", "/").lstrip("/")
    p = re.sub(r'^\.{1,2}/', "", p)
    p = re.sub(r'^[a-zA-Z]:/', "", p)
    p = re.sub(r'[<>:"|?*]', "_", p)
    return p

def main():
    if len(sys.argv) < 3:
        print(__doc__); return 1
    src_dir, dst = sys.argv[1], sys.argv[2]
    maps = []
    for pat in ("*.map", "**/*.map"):
        maps += glob.glob(os.path.join(src_dir, pat), recursive=True)
    maps = sorted(set(maps))
    if not maps:
        print(f"[!] khong co .map nao trong {src_dir}"); return 1
    total = 0
    for mp in maps:
        try:
            d = json.load(open(mp, encoding="utf-8"))
        except Exception as e:
            print(f"[!] {mp}: {e}"); continue
        sources = d.get("sources") or []
        content = d.get("sourcesContent") or []
        tag = os.path.basename(mp).replace(".map", "")
        print(f"[*] {os.path.basename(mp)}  sources={len(sources)}  hasContent={len(content)}")
        for i, s in enumerate(sources):
            rel = safe(s)
            out = os.path.join(dst, tag, rel)
            os.makedirs(os.path.dirname(out) or dst, exist_ok=True)
            if i < len(content) and content[i]:
                open(out, "w", encoding="utf-8").write(content[i]); total += 1
            else:
                open(out + ".NAME_ONLY", "w").write("source content khong co trong map\n")
        if d.get("sourcesContent"):
            print(f"    -> ghi {len(content)} file vao {os.path.join(dst, tag)}")
    print(f"\n[OK] {total} file source da khoi phuc -> {dst}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
