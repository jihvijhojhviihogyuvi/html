#!/usr/bin/env python3
"""Download publicly served pages/assets from ladaat-bina.org; never accesses private backend code."""
import os, re, time, hashlib, zipfile
from collections import deque
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, urldefrag, unquote
import requests

START = "https://ladaat-bina.org/"
OUT = "ladaat-bina-download"
MAX_PAGES, MAX_ASSETS = 250, 1200
S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (compatible; PublicSiteBackup/1.0)"
host = urlparse(START).netloc.lower()
hosts = {host, host.removeprefix("www."), "www." + host.removeprefix("www.")}
seen_pages, seen_assets, saved = set(), set(), []
queue = deque([START])

def valid(u):
    u, _ = urldefrag(u)
    p = urlparse(u)
    return u if p.scheme in ("http", "https") and p.netloc.lower() in hosts else None

def path_for(u):
    p = urlparse(u)
    path = unquote(p.path or "/")
    if path.endswith("/") or "." not in os.path.basename(path):
        path = path.rstrip("/") + "/index.html"
    path = path.lstrip("/").replace("\\", "_")
    path = "/".join(x for x in path.split("/") if x not in ("", ".", "..")) or "index.html"
    if p.query:
        root, ext = os.path.splitext(path)
        path = root + "__" + hashlib.sha1(p.query.encode()).hexdigest()[:8] + ext
    return path

def save(u, data):
    rel = path_for(u)
    full = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as f: f.write(data)
    saved.append((u, rel))
    return rel

class Parser(HTMLParser):
    def __init__(self): super().__init__(); self.links=[]; self.assets=[]
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag in ("a","area") and a.get("href"): self.links.append(a["href"])
        for k in ("src","poster"):
            if a.get(k) and tag in ("img","script","source","video","audio","iframe","embed"): self.assets.append(a[k])
        if tag=="link" and a.get("href") and any(x in (a.get("rel") or "").lower() for x in ("stylesheet","icon","preload","manifest","modulepreload")): self.assets.append(a["href"])
        if tag=="object" and a.get("data"): self.assets.append(a["data"])

def asset(u):
    u=valid(u)
    if not u or u in seen_assets or len(seen_assets)>=MAX_ASSETS: return
    seen_assets.add(u)
    try:
        r=S.get(u,timeout=25); 
        if not r.ok: print("ASSET",r.status_code,u); return
        ct=r.headers.get("content-type","").lower()
        save(r.url,r.content); print("ASSET OK",r.status_code,u)
        if "css" in ct or urlparse(u).path.lower().endswith(".css"):
            css=r.text
            refs=re.findall(r'url\(\s*[\'"]?([^\'")]+)',css,re.I)
            refs += re.findall(r'@import\s+[\'"]([^\'"]+)',css,re.I)
            for ref in refs:
                if ref and not ref.strip().startswith(("data:","blob:","#")): asset(urljoin(r.url,ref.strip()))
    except Exception as e: print("ASSET ERROR",u,repr(e))

os.makedirs(OUT,exist_ok=True)
print("Starting",START)
while queue and len(seen_pages)<MAX_PAGES:
    u=valid(queue.popleft())
    if not u or u in seen_pages: continue
    seen_pages.add(u)
    try:
        r=S.get(u,timeout=30); print("PAGE",r.status_code,r.url)
        if not r.ok: continue
        ct=r.headers.get("content-type","").lower()
        if "html" not in ct:
            asset(u); continue
        parser=Parser(); parser.feed(r.text)
        for a in parser.assets:
            if not a.startswith(("data:","blob:","javascript:","mailto:","tel:","#")): asset(urljoin(r.url,a))
        save(r.url,r.content)
        for link in parser.links:
            if link.startswith(("javascript:","mailto:","tel:","#")): continue
            target=valid(urljoin(r.url,link))
            if target and target not in seen_pages and len(seen_pages)+len(queue)<MAX_PAGES: queue.append(target)
    except Exception as e: print("PAGE ERROR",u,repr(e))
    time.sleep(.1)

with open(os.path.join(OUT,"DOWNLOAD_REPORT.txt"),"w",encoding="utf-8") as f:
    f.write(f"Start URL: {START}\nPages visited: {len(seen_pages)}\nAssets attempted: {len(seen_assets)}\nFiles saved: {len(saved)}\n\n")
    for u,p in saved: f.write(f"{u}\n  -> {p}\n")
    f.write("\nThis is a copy of publicly served files only; it does not contain private backend source or database contents.\n")
with zipfile.ZipFile("ladaat-bina-download.zip","w",zipfile.ZIP_DEFLATED) as z:
    for root,_,files in os.walk(OUT):
        for name in files:
            full=os.path.join(root,name); z.write(full,os.path.relpath(full,OUT))
print(f"DONE pages={len(seen_pages)} assets_attempted={len(seen_assets)} files_saved={len(saved)}")
print("Created ladaat-bina-download.zip")
