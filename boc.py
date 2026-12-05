#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
boc.py - static bundle stripper
Lay toan bo JS bundle cua mot site tinh (Cloudflare Pages / Vercel / Netlify),
boc sourcemap, san key lo, endpoint an, route an -> report.md + findings.json

Usage:  python3 boc.py https://webkey.pages.dev/ [--out out] [--depth 2]
Chi dung stdlib, khong can pip install gi.
"""
import sys, os, re, json, time, gzip, io, base64, argparse, urllib.request, urllib.error, urllib.parse

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

# ---------------------------------------------------------------- http
def fetch(url, timeout=20, extra=None):
    hdr = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "vi,en;q=0.8",
           "Accept-Encoding": "gzip, deflate"}
    if extra:
        hdr.update(extra)
    req = urllib.request.Request(url, headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                try: raw = gzip.decompress(raw)
                except Exception: pass
            return r.status, dict(r.headers), raw
    except urllib.error.HTTPError as e:
        try: raw = e.read()
        except Exception: raw = b""
        return e.code, dict(e.headers or {}), raw
    except Exception as e:
        return 0, {"error": str(e)}, b""

def txt(b):
    if isinstance(b, str): return b
    try: return b.decode("utf-8", "replace")
    except Exception: return ""

# ---------------------------------------------------------------- regex bank
RX = {
 "url":        re.compile(r'https?://[^\s"\'`<>\\\)\]\}\,\}]{6,240}'),
 "apipath":    re.compile(r'["\'`](/?(?:api|v\d|functions|graphql|rest|rpc|auth|admin|panel|backend)/[A-Za-z0-9_\-/{}$.~]{1,120})'),
 "jwt":        re.compile(r'eyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{4,}'),
 "supabase":   re.compile(r'https://([a-z0-9]{15,24})\.supabase\.(?:co|in)'),
 "sbkey":      re.compile(r'eyJ[A-Za-z0-9_\-]{20,}\.eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}'),
 "fb_apikey":  re.compile(r'AIza[0-9A-Za-z_\-]{35}'),
 "fb_db":      re.compile(r'https://([a-z0-9\-]+)\.firebaseio\.com'),
 "fb_app":     re.compile(r'([a-z0-9\-]+)\.firebaseapp\.com'),
 "openai":     re.compile(r'sk-[A-Za-z0-9_\-]{24,}'),
 "stripe":     re.compile(r'\b(?:pk|sk|rk)_(?:live|test)_[A-Za-z0-9]{12,}'),
 "aws":        re.compile(r'AKIA[0-9A-Z]{16}'),
 "github":     re.compile(r'gh[pousr]_[A-Za-z0-9]{24,}'),
 "slack":      re.compile(r'xox[baprs]-[A-Za-z0-9\-]{10,}'),
 "workers":    re.compile(r'https://[a-z0-9\-\.]+\.workers\.dev'),
 "tgbot":      re.compile(r'\b\d{8,10}:[A-Za-z0-9_\-]{35}\b'),
 "gcp":        re.compile(r'[0-9]{10,13}-[a-z0-9]{20,}\.apps\.googleusercontent\.com'),
}
KEYWORDS = ["admin", "dashboard", "panel", "license", "licence", "redeem", "hwid",
            "device_id", "owner", "upload", "debug", "internal", "secret", "private",
            "vip", "reseller", "balance", "credit", "giftcode", "sponsor", "bypass"]

def decode_jwt(tok):
    try:
        p = tok.split(".")[1]
        p += "=" * (-len(p) % 4)
        return json.loads(base64.urlsafe_b64decode(p))
    except Exception:
        return {}

def classify_key(s, kind):
    if kind in ("jwt", "sbkey"):
        pl = decode_jwt(s)
        role = pl.get("role") or pl.get("ROLE") or ""
        if role == "service_role":
            return "critical", "**service_role** (bo qua toan bo RLS - doc/ghi ca DB)"
        if role == "anon":
            return "info", "anon key (binh thuong, nhung RLS ma tat la an het)"
        if role == "authenticated":
            return "info", "authenticated key"
        return "warn", "JWT" + ((" role=" + str(role)) if role else "")
    if kind == "openai": return "critical", "OpenAI/LLM API key"
    if kind == "stripe": return "critical", "Stripe key"
    if kind == "aws":    return "critical", "AWS access key id"
    if kind == "github": return "critical", "GitHub token"
    if kind == "slack":  return "critical", "Slack token"
    if kind == "tgbot":  return "critical", "Telegram bot token"
    if kind == "fb_apikey": return "info", "Firebase web API key (kiem tra rules mo hay khong)"
    return "warn", kind

# ---------------------------------------------------------------- beautifier
def beautify(src, indent="  "):
    out, lvl, i, n, q = [], 0, 0, len(src), None
    buf = []
    while i < n:
        c = src[i]
        if q:
            buf.append(c)
            if c == "\\" and i + 1 < n:
                buf.append(src[i+1]); i += 2; continue
            if c == q: q = None
            i += 1; continue
        if c in "\"'`":
            q = c; buf.append(c); i += 1; continue
        if c == "\n":
            i += 1
            if buf and buf[-1] == " ": buf.pop()
            continue
        if c == "{":
            buf.append("{"); out.append(indent*lvl + "".join(buf)); buf = []; lvl += 1; i += 1
            while i < n and src[i] in " \t": i += 1
            continue
        if c == "}":
            if "".join(buf).strip(): out.append(indent*lvl + "".join(buf))
            buf = []; lvl = max(0, lvl-1); out.append(indent*lvl + "}")
            i += 1
            while i < n and src[i] in " \t\r\n": i += 1
            if i < n and src[i] not in ";,)}]":
                out[-1] += ""
            continue
        if c == ";":
            buf.append(";"); out.append(indent*lvl + "".join(buf)); buf = []; i += 1
            while i < n and src[i] in " \t\r\n": i += 1
            continue
        buf.append(c); i += 1
    if "".join(buf).strip(): out.append(indent*lvl + "".join(buf))
    return "\n".join(x for x in out if x.strip() != "")

# ---------------------------------------------------------------- crawl
JS_EXT = re.compile(r'\.(?:js|mjs|cjs)(?:\?|#|$)', re.I)

def collect_assets(base, html):
    host = urllib.parse.urlsplit(base).netloc
    found = set()
    for m in re.finditer(r'(?:src|href|data-src)\s*=\s*["\']([^"\']+)["\']', html, re.I):
        found.add(m.group(1))
    for m in re.finditer(r'["\']([^"\']{1,240}\.(?:js|mjs|json|map|txt|webmanifest))["\']', html):
        found.add(m.group(1))
    for m in re.finditer(r'import\s*\(\s*["\']([^"\']+)["\']', html):
        found.add(m.group(1))
    out = []
    for f in found:
        if f.startswith("data:") or f.startswith("#"):
            continue
        u = urllib.parse.urljoin(base, f)
        sp = urllib.parse.urlsplit(u)
        if sp.scheme not in ("http", "https"):
            continue
        out.append(u)
    return out

def is_js(u):
    return bool(JS_EXT.search(urllib.parse.urlsplit(u).path))

def run(target, outdir, depth, maxfiles):
    os.makedirs(outdir, exist_ok=True)
    jsdir = os.path.join(outdir, "js")
    mapdir = os.path.join(outdir, "maps")
    prettydir = os.path.join(outdir, "js_pretty")
    for d in (jsdir, mapdir, prettydir):
        os.makedirs(d, exist_ok=True)

    print(f"[*] target : {target}")
    st, hd, body = fetch(target)
    html = txt(body)
    print(f"[*] index  : HTTP {st}  {len(html)} bytes")
    if st == 0:
        print(f"[!] khong ket noi duoc: {hd.get('error')}")
        return 1
    open(os.path.join(outdir, "index.html"), "w", encoding="utf-8").write(html)

    # headers / meta config cua Cloudflare Pages & friends
    wellknown = ["_headers", "_redirects", "_worker.js", "_routes.json", "robots.txt",
                 "sitemap.xml", "manifest.json", "asset-manifest.json", ".well-known/security.txt",
                 "service-worker.js", "sw.js", "version.json", "config.json"]
    wkinfo = {}
    for wk in wellknown:
        u = urllib.parse.urljoin(target, "/" + wk)
        s, h, b = fetch(u, timeout=12)
        if s == 200 and b:
            wkinfo[wk] = txt(b)[:6000]
            safe = wk.replace("/", "_")
            open(os.path.join(outdir, "meta_" + safe), "w", encoding="utf-8").write(txt(b))
            print(f"    [+] /{wk}  ({len(b)}b)")
        time.sleep(0.15)

    # framework
    fw = []
    if "/_next/" in html: fw.append("Next.js")
    if "vite" in html or "/assets/" in html: fw.append("Vite")
    if "__NUXT__" in html: fw.append("Nuxt")
    if "static/js/main" in html: fw.append("CRA")
    if "pages.dev" in target: fw.append("Cloudflare Pages")
    if "_worker" in json.dumps(wkinfo) or "_worker.js" in (wkinfo.get("_worker.js") or ""): fw.append("CF Worker")

    # queue asset
    queue, seen, js_saved = [], set(), []
    for u in collect_assets(target, html):
        if u not in seen:
            seen.add(u); queue.append(u)

    all_text = {}   # url -> content
    smap_hits = []
    files_done = 0
    while queue and files_done < maxfiles:
        u = queue.pop(0)
        files_done += 1
        s, h, b = fetch(u)
        t = txt(b)
        all_text[u] = t
        name = (urllib.parse.urlsplit(u).path.rsplit("/", 1)[-1] or "index")[:90]
        name = re.sub(r'[^A-Za-z0-9._\-]', "_", name)
        if is_js(u):
            p = os.path.join(jsdir, name)
            if not p.endswith((".js", ".mjs", ".cjs")): p += ".js"
            open(p, "w", encoding="utf-8").write(t)
            js_saved.append(os.path.basename(p))
            try:
                open(os.path.join(prettydir, os.path.basename(p)), "w", encoding="utf-8").write(beautify(t))
            except Exception as e:
                print(f"    [!] beautify fail {name}: {e}")
            # sourceMappingURL
            for m in re.finditer(r'sourceMappingURL=([^\s*]+)', t):
                mu = urllib.parse.urljoin(u, m.group(1))
                smap_hits.append(mu)
            if depth >= 2:
                for m in re.finditer(r'["\'](\.{0,2}/[A-Za-z0-9_\-./]{2,120}\.(?:js|mjs))["\']', t):
                    cu = urllib.parse.urljoin(u, m.group(1))
                    if cu not in seen and urllib.parse.urlsplit(cu).netloc == urllib.parse.urlsplit(target).netloc:
                        seen.add(cu); queue.append(cu)
            print(f"    [js] {name}  ({len(b)}b)")
        else:
            print(f"    [..] {name}  ({len(b)}b)  HTTP {s}")
        time.sleep(0.12)

    # probe .map
    okmap = []
    for u in list(all_text.keys()):
        if not is_js(u): continue
        for cand in (u + ".map", u.rsplit(".", 1)[0] + ".js.map"):
            if cand in seen: continue
            seen.add(cand)
            s, h, b = fetch(cand, timeout=15)
            if s == 200 and b[:1] in (b"{",) and b"\"sources\"" in b[:4000]:
                nm = re.sub(r'[^A-Za-z0-9._\-]', "_", urllib.parse.urlsplit(cand).path.rsplit("/", 1)[-1]) or "x.js.map"
                open(os.path.join(mapdir, nm), "wb").write(b)
                okmap.append(nm)
                print(f"    [MAP] {nm}  <- {cand}  ({len(b)}b)")
            time.sleep(0.1)
    for mu in smap_hits:
        if mu in seen: continue
        seen.add(mu)
        s, h, b = fetch(mu, timeout=15)
        if s == 200 and b"\"sources\"" in b[:4000]:
            nm = re.sub(r'[^A-Za-z0-9._\-]', "_", urllib.parse.urlsplit(mu).path.rsplit("/", 1)[-1]) or "x.js.map"
            open(os.path.join(mapdir, nm), "wb").write(b)
            okmap.append(nm)
            print(f"    [MAP] {nm}  <- {mu}  ({len(b)}b)")

    # ------------------------------------------------------------ extract
    blob = "\n".join(all_text.values())
    res = {k: set() for k in RX}
    for k, rx in RX.items():
        for m in rx.finditer(blob):
            res[k].add(m.group(1) if rx.groups else m.group(0))
    kw_hits = {}
    for kw in KEYWORDS:
        c = len(re.findall(re.escape(kw), blob, re.I))
        if c: kw_hits[kw] = c

    host = urllib.parse.urlsplit(target).netloc
    urls = sorted(res["url"])
    third = [u for u in urls if urllib.parse.urlsplit(u).netloc and urllib.parse.urlsplit(u).netloc != host
             and not re.search(r'w3\.org|schema\.org|googleapis\.com/css|gstatic|fonts\.|jsdelivr|unpkg|cdnjs', u)]
    apis = sorted(set(p for p in res["apipath"]))

    keys = []
    for k in ("jwt", "openai", "stripe", "aws", "github", "slack", "tgbot", "fb_apikey"):
        for v in res[k]:
            sev, label = classify_key(v, k)
            keys.append({"kind": k, "value": v, "sev": sev, "label": label})
    # dedup keys
    _seen = set(); uniq = []
    for k in keys:
        if k["value"] in _seen: continue
        _seen.add(k["value"]); uniq.append(k)
    keys = uniq

    supa = sorted(res["supabase"])
    supakeys = []
    for v in res["sbkey"]:
        sev, label = classify_key(v, "sbkey")
        if "service_role" in label or "anon" in label:
            supakeys.append({"value": v, "label": label, "sev": sev})

    findings = {
        "target": target, "host": host, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "frameworks": fw, "js_files": js_saved, "sourcemaps": okmap,
        "urls": urls, "thirdparty": third, "api_paths": apis,
        "keys": keys, "supabase_projects": supa, "supabase_keys": supakeys,
        "firebase_db": sorted(res["fb_db"]), "firebase_app": sorted(res["fb_app"]),
        "firebase_apikey": sorted(res["fb_apikey"]), "workers": sorted(res["workers"]),
        "gcp_oauth": sorted(res["gcp"]), "keywords": kw_hits, "wellknown": list(wkinfo.keys()),
    }
    json.dump(findings, open(os.path.join(outdir, "findings.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    for nm, lst in (("urls.txt", urls), ("thirdparty.txt", third),
                    ("endpoints_raw.txt", apis)):
        open(os.path.join(outdir, nm), "w", encoding="utf-8").write("\n".join(lst))

    # ------------------------------------------------------------ report
    L = []
    A = L.append
    A(f"# BOC REPORT — {target}")
    A(f"")
    A(f"- thoi diem: {findings['time']}")
    A(f"- stack doan duoc: {', '.join(fw) or 'khong ro'}")
    A(f"- js files: {len(js_saved)}   sourcemap: {len(okmap)}   endpoint: {len(apis)}   key: {len(keys)}")
    A(f"")
    if keys or supa or findings["firebase_db"]:
        A("## 🔴 SECRET / CONFIG LO")
        for k in sorted(keys, key=lambda x: {"critical":0,"warn":1,"info":2}[x["sev"]]):
            A(f"- `[{k['sev']}]` {k['label']} → `{k['value']}`")
        for p in supa:
            A(f"- `[info]` supabase project → `https://{p}.supabase.co`")
        for d in findings["firebase_db"]:
            A(f"- `[warn]` firebase realtime db → `https://{d}.firebaseio.com`")
        for w in findings["workers"]:
            A(f"- `[warn]` worker → `{w}`")
        A("")
        if supakeys:
            A("### supabase keys")
            for k in supakeys:
                A(f"- {k['label']}: `{k['value'][:40]}...{k['value'][-12:]}`")
            A("")
    A("## 🎯 ENDPOINT / ROUTE AN")
    if apis:
        for p in apis[:200]:
            A(f"- `{p}`")
    else:
        A("- khong thay (bundle co the build qua worker / obfuscate)")
    A("")
    if third:
        A("## 🌐 DOMAIN / API BEN NGOAI")
        for u in third[:120]:
            A(f"- {u}")
        A("")
    A("## 🖼 SOURCEMAP")
    if okmap:
        A("**CO .map public → lay lai duoc full source TypeScript goc:**")
        for m in okmap: A(f"- `maps/{m}`")
        A("")
        A("```\npython3 unmap.py out/maps out/src\n```")
    else:
        A("- khong co .map public")
    A("")
    A("## 🔎 TU KHOA NHAY CAM (dem trong bundle)")
    if kw_hits:
        for k, v in sorted(kw_hits.items(), key=lambda x: -x[1]):
            A(f"- `{k}` × {v}")
    A("")
    A("## 📄 METAFILE")
    for w in wkinfo: A(f"- `meta_{w.replace('/','_')}`")
    A("")
    A("---")
    A("Buoc tiep: `python3 probe.py out/findings.json --safe`")

    open(os.path.join(outdir, "report.md"), "w", encoding="utf-8").write("\n".join(L))
    print("\n" + "\n".join(L[:40]))
    print(f"\n[OK] xong -> {outdir}/report.md")
    return 0

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--out", default="out")
    ap.add_argument("--depth", type=int, default=1)
    ap.add_argument("--maxfiles", type=int, default=120)
    a = ap.parse_args()
    t = a.target if a.target.startswith("http") else "https://" + a.target
    if not t.endswith("/"): t += "/"
    sys.exit(run(t, a.out, a.depth, a.maxfiles))

if __name__ == "__main__":
    main()
