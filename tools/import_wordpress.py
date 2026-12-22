#!/usr/bin/env python3
"""One-time importer: mirror the WordPress site www.aalbachtaler-musikverein.de into this Hugo repo.

It writes
  content/**.html                     page bodies (WordPress "entry-content"), with front matter
  static/wp-content/...               theme, plugin and upload files at their original paths
  static/wp-includes/...              jQuery as used by the theme
  static/css/wp-inline.css            the inline <style> blocks WordPress printed
  layouts/_partials/svg-icons.html     the Twenty Seventeen SVG sprite
  layouts/_partials/wp-js-extra.html   the inline script data global.js needs

Run it again only to re-import from WordPress; it overwrites those files.
The Facebook feed is imported separately: tools/fetch_facebook.py --from-wordpress
"""
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

SITE = "https://www.aalbachtaler-musikverein.de"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "Mozilla/5.0 (site mirror)"}

# Files too large for a git repository (GitHub refuses files over 100 MB).
# They stay linked at this URL; move them elsewhere (e.g. a GitHub release asset)
# and change the URL here before the old server goes away.
EXTERNAL = {
    "/wp-content/uploads/2019/10/FestschriftAMV2019.pdf":
        SITE + "/wp-content/uploads/2019/10/FestschriftAMV2019.pdf",
}

HOST_RE = r"(?:https?:)?//(?:www\.)?aalbachtaler-musikverein\.de"
OLDHOST_RE = r"(?:https?:)?//(?:www\.)?aalbachtal-express\.de/aalbachtaler-musikverein"


def get(url, binary=False):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    return data if binary else data.decode("utf-8")


def save(path, data):
    full = os.path.join(ROOT, path.lstrip("/"))
    os.makedirs(os.path.dirname(full), exist_ok=True)
    mode = "wb" if isinstance(data, bytes) else "w"
    with open(full, mode, **({} if mode == "wb" else {"encoding": "utf-8"})) as f:
        f.write(data)


def mirror(path, seen):
    """Download SITE+path to static/path. Follows url() references in CSS."""
    path = path.split("?")[0].split("#")[0]
    if path in seen or path in EXTERNAL or "*" in path or "/js/dist/" in path:
        return
    seen.add(path)
    print("  mirror", path)
    try:
        data = get(SITE + urllib.parse.quote(path), binary=True)
    except urllib.error.HTTPError as e:
        print(f"  WARNING: {path}: {e} (referenced, but missing on the server too)")
        return
    save("static" + path, data)
    if path.endswith(".css"):
        css = data.decode("utf-8", "replace")
        for ref in re.findall(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", css):
            if ref.startswith(("data:", "http:", "https:", "//", "#")):
                continue
            mirror(urllib.parse.urljoin(path, ref), seen)


def normalize(text, page_paths):
    """Make site URLs root-relative; map ?page_id=N to the page path."""
    text = re.sub(OLDHOST_RE + r"/wp-content/uploads/sites/3/", "/wp-content/uploads/", text)
    text = re.sub(r"(" + HOST_RE + r")?/\?page_id=(\d+)",
                  lambda m: page_paths.get(int(m.group(2)), m.group(0)), text)
    text = re.sub(HOST_RE + r"(?=[/\"'\s<])", "", text)
    text = re.sub(r"(href=[\"'])(?=[\"'])", r"\1/", text)  # bare host -> "/"
    for local, url in EXTERNAL.items():
        text = text.replace('"' + local + '"', '"' + url + '"')
    return text


def main():
    pages = json.loads(get(SITE + "/wp-json/wp/v2/pages?per_page=100"))
    paths = {p["id"]: urllib.parse.urlparse(p["link"]).path for p in pages}
    seen = set()
    styles = {}
    uploads = set()

    for p in pages:
        path = paths[p["id"]]
        print("page", path)
        doc = get(p["link"])
        for sid, css in re.findall(r'<style id="([^"]+)"[^>]*>(.*?)</style>', doc, re.S):
            if sid != "twentyseventeen-custom-header-styles":
                styles.setdefault(sid, set()).add(css.strip())
        body = doc[doc.index('<div class="entry-content">') + len('<div class="entry-content">'):
                   doc.index("<!-- .entry-content -->")]
        body = body.rsplit("</div>", 1)[0].strip()
        body = normalize(body, paths)
        uploads.update(re.findall(r"(/wp-content/uploads/[^\"'\s,)?#]+)", normalize(doc, paths)))

        is_front = path == "/"
        if is_front:
            body = ""  # the Facebook feed is rendered by layouts/_partials/facebook-feed.html
        segs = [s for s in path.split("/") if s]
        children = [q for q in pages if q["parent"] == p["id"]]
        if not segs:
            target = "content/_index.html"
        elif children:
            target = "content/" + "/".join(segs) + "/_index.html"
        else:
            target = "content/" + "/".join(segs) + ".html"
        fm = {
            "title": html.unescape(p["title"]["rendered"]),
            "wp_id": p["id"],
            "weight": p.get("menu_order", 0),
        }
        front = "---\n" + "".join(f"{k}: {json.dumps(v, ensure_ascii=False)}\n" for k, v in fm.items()) + "---\n"
        save(target, front + body + "\n")

    # The front page carries the sprite, the inline script data and every global asset.
    front_doc = get(SITE + "/")
    sprite = re.search(r'(<svg style="position: absolute; width: 0; height: 0; overflow: hidden;".*?</svg>)',
                       front_doc, re.S).group(1)
    save("layouts/_partials/svg-icons.html", sprite + "\n")
    extra = re.search(r'<script id="twentyseventeen-global-js-extra">(.*?)</script>', front_doc, re.S).group(1)
    save("layouts/_partials/wp-js-extra.html", "<script id=\"twentyseventeen-global-js-extra\">\n" + extra.strip() + "\n</script>\n")

    for doc_path in ["/", "/kontakt/"]:
        doc = normalize(get(SITE + doc_path), paths)
        for ref in re.findall(r'(?:src|href)=["\'](/wp-(?:content|includes)/(?:themes|plugins|js)/[^"\']+)', doc):
            mirror(ref, seen)
    # global.js and navigation.js are loaded in the footer and found above; scrollTo too.

    css = "/* Inline styles printed by WordPress, collected by tools/import_wordpress.py */\n"
    for sid in sorted(styles):
        for block in sorted(styles[sid]):
            css += f"\n/* {sid} */\n{block}\n"
    save("static/css/wp-inline.css", css)

    for u in sorted(uploads):
        mirror(urllib.parse.unquote(u), seen)
    print("done:", len(pages), "pages,", len(seen), "files")


if __name__ == "__main__":
    sys.exit(main())
