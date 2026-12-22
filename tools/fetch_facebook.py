#!/usr/bin/env python3
"""Update the Facebook feed shown on the News page.

Writes data/facebook.json and downloads the post images to static/feed/
(Facebook image URLs expire after a few days, so the site serves its own copies).
Images no longer used by any post are deleted.

Modes
  (default)          Facebook Graph API. Needs a Page access token in FB_PAGE_TOKEN.
                     Optional: FB_PAGE_ID (default "me" = the page the token belongs to),
                     FB_POST_LIMIT (default 6), FB_GRAPH_VERSION (default v23.0).
                     Without a token it changes nothing and exits 0, so the committed
                     feed stays online.
  --from-wordpress   Parse the feed that the WordPress plugin "Feed Them Social" renders on
                     https://www.aalbachtaler-musikverein.de/ (used once to seed the repo;
                     that HTML only has relative times such as "2 Monate zuvor").
"""
import hashlib
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "facebook.json")
IMGDIR = os.path.join(ROOT, "static", "feed")
UA = {"User-Agent": "Mozilla/5.0 (site feed updater)"}
WP_URL = "https://www.aalbachtaler-musikverein.de/"


def http(url, binary=False):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    return data if binary else data.decode("utf-8")


def store_image(url, keep):
    """Download url once into static/feed/, keyed by its path (the query part changes on every call)."""
    if not url:
        return ""
    parts = urllib.parse.urlsplit(url)
    ext = os.path.splitext(parts.path)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
        ext = ".jpg"
    if "dst-jpg" in parts.query or "dst-jpegr" in parts.query:
        ext = ".jpg"
    name = hashlib.sha1((parts.netloc.split(".")[-2] + parts.path).encode()).hexdigest()[:16] + ext
    path = os.path.join(IMGDIR, name)
    if not os.path.exists(path):
        os.makedirs(IMGDIR, exist_ok=True)
        data = http(url, binary=True)
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)
    keep.add(name)
    return "feed/" + name


def html_to_text(fragment):
    fragment = re.sub(r"<br\s*/?>\s*", "\n", fragment)
    fragment = re.sub(r'<div class="fts-clear"></div>', "", fragment)
    fragment = re.sub(r"<[^>]+>", "", fragment)
    return html.unescape(fragment).strip()


# --------------------------------------------------------------------------- WordPress seed

def from_wordpress(keep):
    doc = http(WP_URL)
    feed = doc[doc.index("fts-jal-fb-group-display"):doc.index('<div id="fb-root">')]
    chunks = re.split(r"<div class=['\"](?:fts-fb-photo-post-wrap )?fts-jal-single-fb-post['\"]\s*>", feed)[1:]
    page = {}
    posts = []
    for c in chunks:
        m = re.search(r'fts-jal-fb-user-thumb"><a href="([^"]+)"[^>]*><img[^>]*alt="([^"]*)" src="([^"]+)"', c)
        if m and not page:
            page = {"link": m.group(1), "name": html.unescape(m.group(2)),
                    "picture": store_image(html.unescape(m.group(3)), keep)}
        msg = re.search(r'<div class="fts-jal-fb-message">(.*?)<div class="fts-clear"></div></div>', c, re.S)
        desc = re.search(r'<div class="fts-jal-fb-description">(.*?)</div>', c, re.S)
        name = re.search(r'<a href="([^"]+)"[^>]*class="fts-jal-fb-name">(.*?)</a>', c, re.S)
        images = []
        for href, src in re.findall(r'<a href="([^"]+)"[^>]*class="fts-jal-fb-picture"><img[^>]*src="([^"]+)"', c):
            images.append({"link": html.unescape(href), "src": store_image(html.unescape(src), keep)})
        for href, src in re.findall(r'<a href="([^"]+)"[^>]*style="background:url\(([^)]+)\);"', c):
            images.append({"link": html.unescape(href), "src": store_image(html.unescape(src), keep)})
        see_more = re.search(r'<a href="([^"]+)"[^>]*class="fts-jal-fb-see-more"', c)

        def count(cls):
            m = re.search(r'<span class="fts-count-wrap ' + cls + r'">(?:<span[^>]*>)?<i[^>]*></i>(\d+)', c)
            return int(m.group(1)) if m else 0

        posts.append({
            "id": "",
            "permalink": html.unescape(see_more.group(1)) if see_more else "",
            "created_time": None,
            "time_text": re.search(r'fts-jal-fb-post-time">([^<]*)<', c).group(1),
            "message": html_to_text(msg.group(1)) if msg else "",
            "description": html_to_text(desc.group(1)) if desc else "",
            "name_link": {"text": html_to_text(name.group(2)), "url": html.unescape(name.group(1))} if name else None,
            "images": images,
            "likes": count("fts-likes-wrap"),
            "comments": count("fts-comments-wrap"),
            "shares": count("fts-shares-wrap"),
        })
    return {"source": "wordpress", "page": page, "posts": posts}


# --------------------------------------------------------------------------- Graph API

FIELDS = ("id,created_time,message,permalink_url,"
          "attachments{media_type,type,url,title,description,media,target,"
          "subattachments.limit(4){media,url,target,type}},"
          "reactions.summary(total_count).limit(0),comments.summary(total_count).limit(0),shares")


def graph(path, token, version, **params):
    params["access_token"] = token
    url = f"https://graph.facebook.com/{version}/{path}?{urllib.parse.urlencode(params)}"
    try:
        return json.loads(http(url))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise SystemExit(f"Graph API error {e.code} for /{path}: {body}")


def from_graph(token, keep):
    page_id = os.environ.get("FB_PAGE_ID") or "me"
    version = os.environ.get("FB_GRAPH_VERSION") or "v23.0"
    limit = int(os.environ.get("FB_POST_LIMIT") or 6)
    info = graph(page_id, token, version, fields="id,name,link,picture.type(square){url}")
    page = {
        "link": f"https://www.facebook.com/{info['id']}",
        "name": info.get("name", ""),
        "picture": store_image(info.get("picture", {}).get("data", {}).get("url"), keep),
    }
    data = graph(f"{info['id']}/posts", token, version, fields=FIELDS, limit=limit)
    posts = []
    for p in data.get("data", []):
        message = p.get("message", "")
        att = (p.get("attachments") or {}).get("data") or [{}]
        att = att[0]
        images, description, name_link = [], "", None
        subs = (att.get("subattachments") or {}).get("data") or []
        if subs:
            for s in subs:
                src = (s.get("media") or {}).get("image", {}).get("src")
                if src:
                    images.append({"src": store_image(src, keep), "link": s.get("url") or p.get("permalink_url", "")})
            name_link = {"text": f"Fotos von {page['name']}s Beitrag", "url": p.get("permalink_url", "")}
        else:
            src = (att.get("media") or {}).get("image", {}).get("src")
            if src:
                images.append({"src": store_image(src, keep), "link": att.get("url") or p.get("permalink_url", "")})
            if att.get("type") == "share" and att.get("title"):
                name_link = {"text": att["title"], "url": att.get("url", "")}
            description = att.get("description", "") if att.get("description") != message else ""
        posts.append({
            "id": p["id"],
            "permalink": p.get("permalink_url", ""),
            "created_time": p.get("created_time"),
            "time_text": None,
            "message": message,
            "description": description,
            "name_link": name_link,
            "images": images,
            "video": att.get("media_type") == "video",
            "likes": (p.get("reactions") or {}).get("summary", {}).get("total_count", 0),
            "comments": (p.get("comments") or {}).get("summary", {}).get("total_count", 0),
            "shares": (p.get("shares") or {}).get("count", 0),
        })
    return {"source": "graph", "page": page, "posts": posts}


def main():
    keep = set()
    if "--from-wordpress" in sys.argv:
        feed = from_wordpress(keep)
    else:
        token = os.environ.get("FB_PAGE_TOKEN")
        if not token:
            print("FB_PAGE_TOKEN is not set: the feed stays as committed.")
            return 0
        feed = from_graph(token, keep)

    old = {}
    if os.path.exists(DATA):
        with open(DATA, encoding="utf-8") as f:
            old = json.load(f)
    feed["updated"] = old.get("updated")
    if {k: v for k, v in old.items() if k != "updated"} != {k: v for k, v in feed.items() if k != "updated"}:
        feed["updated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        os.makedirs(os.path.dirname(DATA), exist_ok=True)
        with open(DATA, "w", encoding="utf-8") as f:
            json.dump(feed, f, ensure_ascii=False, indent=2)
            f.write("\n")
        print(f"Feed updated: {len(feed['posts'])} posts.")
    else:
        print("Feed unchanged.")

    for name in os.listdir(IMGDIR) if os.path.isdir(IMGDIR) else []:
        if name not in keep:
            os.remove(os.path.join(IMGDIR, name))
            print("removed", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
