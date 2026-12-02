#!/usr/bin/env python3
"""PMN+ editorial renderer — generates the static /stories + /digital-magazine site
from the Supabase content tables (posts, issues, authors, categories).

Run from _source/content/:
    python3 build.py                 # production: fetch published rows from Supabase REST
    python3 build.py --data f.json   # test: read a local {issues,authors,categories,posts} snapshot

Output (committed, served by Vercel):
    /stories/index.html                      all stories, newest first
    /stories/<slug>/index.html               a story (canonical unit)
    /stories/<category>/index.html           category hub
    /stories/author/<slug>/index.html        author page
    /stories/tag/<tag>/index.html            tag page
    /stories/feed.xml                        RSS (latest 50)
    /digital-magazine/index.html             all issues
    /digital-magazine/<slug>/index.html      issue reader (read mode) + contents
    /sitemap-stories.xml                     stories/magazine sitemap (add to robots.txt)
    /assets/content/story.css, shop-this-story.{css,js}   copied
Build to the SEO contract (claude/pmn-content-seo-contract.md). Never hand-edit the output.
"""
import os, sys, json, html, re, shutil, urllib.request, urllib.parse
import tempfile
import hashlib
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SITE = "https://www.polynesianmusicnetwork.com"
SB_URL = os.environ.get("SUPABASE_URL", "https://zacfssfjlmixnqhjuoed.supabase.co")
SB_KEY = os.environ.get("SUPABASE_ANON_KEY", "sb_publishable__o1QyHHm3--jPJ2iz61m8A_ssXrOmWk")
ORG_ID = SITE + "/#org"
FONTS = ("https://fonts.googleapis.com/css2?family=Bebas+Neue&"
         "family=Instrument+Sans:ital,wght@0,400;0,500;0,600;1,400&display=swap")

sys.path.insert(0, os.path.join(HERE, "..", "nav"))
import nav_build  # shared site header

def esc(s): return html.escape("" if s is None else str(s), quote=True)
def slugify(s): return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", (s or "").lower())).strip("-")

# ---------- Shop This Story: auto product matching ----------
# Picks up to 4 products for a story from the shop catalogue (shop/search.json):
# match by nation (Toa Samoa / Mate Ma'a Tonga) via the story's tags+title+keywords,
# else the site best-sellers. IDs are the search.json "id" field that shop-this-story.js
# hydrates. Rankings seeded from Shopify 90-day net sales — safe to re-order.
_SHOP = None
def _shop():
    global _SHOP
    if _SHOP is None:
        try:
            _SHOP = json.load(open(os.path.join(ROOT, "shop", "search.json"), encoding="utf-8"))
        except Exception:
            _SHOP = []
    return _SHOP

TOA_RANK = ["toa-oversized", "toa-player-black", "toa-rlwc26-black", "toa-hp-snapback",
            "toa-silver-blackout", "toa-685-black", "toa-trucker"]
MMT_RANK = ["mmt-oversized", "mmt-rlwc26-black", "mmt-player-red", "mmt-hp-snapback",
            "mmt-silver-blackout", "mmt-676-black", "mmt-trucker"]
BESTSELLERS = ["toa-oversized", "toa-player-black", "toa-rlwc26-black", "mmt-oversized",
               "toa-hp-snapback", "toa-silver-blackout", "mmt-rlwc26-black"]

def pick_products(post, n=7):
    items = {p["id"]: p for p in _shop()}
    def instock(ids): return [i for i in ids if i in items and not items[i].get("so")]
    hay = " ".join([post.get("title") or "",
                    " ".join(post.get("tags") or []),
                    " ".join(post.get("keywords") or [])]).lower()
    samoa = sum(t in hay for t in ("toa samoa", "manu samoa", "siva samoa", "samoan", "samoa"))
    tonga = sum(t in hay for t in ("mate ma'a tonga", "mate maa tonga", "tongan", "tonga", "mmt"))
    if samoa and samoa >= tonga:
        ids = instock(TOA_RANK)
    elif tonga:
        ids = instock(MMT_RANK)
    else:
        ids = instock(BESTSELLERS) or instock(TOA_RANK)
    for i in instock(BESTSELLERS):      # pad if a team ran short
        if len(ids) >= n: break
        if i not in ids: ids.append(i)
    return ids[:n]

def shop_section(post):
    """White-panel 'Shop this story' block; empty string if nothing in stock."""
    ids = pick_products(post)
    if not ids:
        return ""
    return (f'<section class="ed-shop"><div class="shop-this-story sts-grid" '
            f'data-products="{esc(",".join(ids))}"></div></section>')

def story_teams(post):
    """Which national team(s) a story belongs to, from its tags/title/keywords.
    Used by the shop team pages to pull a 'Read' carousel of relevant articles."""
    hay = " ".join([post.get("title") or "",
                    " ".join(post.get("tags") or []),
                    " ".join(post.get("keywords") or [])]).lower()
    teams = []
    if any(t in hay for t in ("toa samoa", "manu samoa", "siva samoa", "samoan", "samoa")):
        teams.append("samoa")
    if any(t in hay for t in ("mate ma'a tonga", "mate maa tonga", "tongan", "tonga", "mmt")):
        teams.append("tonga")
    return teams
# Story photos live in Supabase Storage at full size (often 2000px+ JPEGs, the main reason story
# pages were slow on phones). Vercel's image optimizer serves them resized and as AVIF/WebP;
# allowed widths and the Supabase host are listed under "images" in vercel.json (keep in sync).
# Studio (pmn-studio-live) uploads live in a second Supabase project; both hosts are optimized.
_SB_MEDIA = (SB_URL + "/storage/v1/object/public/",
             "https://yftkewrumhfugcuvxmpl.supabase.co/storage/v1/object/public/")
def img_src(u, w):
    if not u or not u.startswith(_SB_MEDIA):
        return u
    return "/_vercel/image?url=" + urllib.parse.quote(u, safe="") + f"&w={w}&q=72"
def img_set(u, widths):
    if not u or not u.startswith(_SB_MEDIA):
        return ""
    return ", ".join(f"{img_src(u, w)} {w}w" for w in widths)

def trim(s, n): s = s or ""; return s if len(s) <= n else s[:n-1].rsplit(" ", 1)[0] + "…"

# ---------- data ----------
def fetch(path):
    req = urllib.request.Request(SB_URL + "/rest/v1/" + path,
                                 headers={"apikey": SB_KEY, "Authorization": "Bearer " + SB_KEY})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def load_data(argv):
    if "--data" in argv:
        return json.load(open(argv[argv.index("--data") + 1]))
    return {
        "issues": fetch("issues?status=eq.published&select=*&order=created_at"),
        "authors": fetch("authors?select=*"),
        "categories": fetch("categories?select=*&order=position"),
        "posts": fetch("posts?status=eq.published&select=*&order=order_in_issue"),
    }

# ---------- shared chrome ----------
def footer_parts():
    """The homepage footer, markup *and* CSS. The footer's styles live inside each page's own
    <style> block (see CLAUDE.md), so copying only the markup leaves it unstyled.
    Same approach as _source/account/build.py."""
    try:
        h = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        i = h.index('<footer class="foot">')
        foot = h[i:h.index("</footer>", i) + 9]
        css = "\n".join(l for l in h.split("\n")
                        if re.match(r'(\.foot|@media \(min-width:900px\)\{\.foot)', l))
        return foot, css
    except Exception:
        return ('<footer class="ed-foot ed-wrap"><span>PMN+ · Community. Culture. Connection.</span>'
                '<span>&copy; Polynesian Music Network Plus</span></footer>', "")

FOOTER_HTML, FOOTER_CSS = footer_parts()
# the homepage footer prints the year from a script
YEAR_JS = ('<script>document.getElementById("yr").textContent=new Date().getFullYear()</script>'
           if 'id="yr"' in FOOTER_HTML else "")

# Cache-busting stamps. These three files change on most deploys and vercel.json caches them
# for an hour with stale-while-revalidate=86400, so without a stamp a returning visitor can get
# a day-old stylesheet. The hash changes only when the file does, so caching stays aggressive.
def _hash(path):
    try:
        import hashlib
        return hashlib.sha1(open(path, "rb").read()).hexdigest()[:8]
    except Exception:
        return "0"

NAVV = nav_build.asset_hash("pmn-nav.css")
NAVJV = nav_build.asset_hash("pmn-nav.js")
EDV = _hash(os.path.join(HERE, "story.css"))

HEADER = '<header class="nav pn-bar" id="nav">' + nav_build.header(bag="link") + '</header>'

def page(title, desc, canonical, *, body, og_image=None, og_video=None, og_type="website",
         robots="index,follow", ld=None, head_extra=""):
    og_image = og_image or (SITE + "/assets/pmn-plus-og-music-culture-tradition-sports.jpg")
    og_vid_tags = ""
    if og_video:
        og_vid_tags = (f'\n<meta property="og:video" content="{esc(og_video)}">'
                       f'\n<meta property="og:video:secure_url" content="{esc(og_video)}">'
                       f'\n<meta property="og:video:type" content="video/mp4">'
                       f'\n<meta property="og:video:width" content="1200">'
                       f'\n<meta property="og:video:height" content="630">')
    ld_block = ""
    if ld:
        ld_block = '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False) + "</script>"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{esc(canonical)}">
<meta name="theme-color" content="#000000">
<script>/* AdSense: load on the reader's first scroll, tap or key press (its ad cookies are third-party, so Google's page tests mark them under Best Practices). In-article ads sit below the fold and queue until it arrives. */(()=>{{let on=false;const ev=["pointerdown","keydown","scroll","touchstart","pointermove"];const go=()=>{{if(on)return;on=true;ev.forEach(e=>removeEventListener(e,go,{{passive:true,capture:true}}));const s=document.createElement("script");s.async=true;s.crossOrigin="anonymous";s.src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-3037842844679541";document.head.append(s)}};ev.forEach(e=>addEventListener(e,go,{{passive:true,capture:true}}))}})()</script>
<link rel="icon" type="image/png" href="/assets/favicon.png">
<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png">
<meta property="og:site_name" content="PMN+">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{esc(canonical)}">
<meta property="og:image" content="{esc(og_image)}">{og_vid_tags}
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{esc(title)}">
<meta name="twitter:description" content="{esc(desc)}">
<meta name="twitter:image" content="{esc(og_image)}">
<link rel="alternate" type="application/rss+xml" title="PMN+ Stories" href="/stories/feed.xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="preconnect" href="https://zacfssfjlmixnqhjuoed.supabase.co">
<link rel="preload" as="style" href="{FONTS}" onload="this.onload=null;this.rel='stylesheet'"><noscript><link rel="stylesheet" href="{FONTS}"></noscript>
<link rel="stylesheet" href="/assets/pmn-nav.css?v={NAVV}">
<link rel="stylesheet" href="/assets/content/story.css?v={EDV}">
<link rel="stylesheet" href="/assets/content/shop-this-story.css">
{head_extra}
{ld_block}
<style>html{{-webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale}}*{{margin:0;padding:0;box-sizing:border-box}}body{{background:#000;color:#fff;min-height:100svh;display:flex;flex-direction:column}}main{{flex:1}}[hidden]{{display:none!important}}
{FOOTER_CSS}</style>
</head>
<body>
<script src="/assets/pmn-config.js"></script>
{HEADER}
<main class="ed">
{body}
</main>
{FOOTER_HTML}
<script src="/assets/pmn-nav.js?v={NAVJV}"></script>
<script src="/assets/content/shop-this-story.js" defer></script>
{YEAR_JS}
</body>
</html>"""

# ---------- cards ----------
# Black Friday 2026 sidebar banner (top of "More Stories"). After Mon Nov 30 set BF_BANNER_HTML = "" and rebuild.
# Desktop: half page 300x600. Tablet: leaderboard 970x90. Phone: 320x100. All WebP in assets/banners/.
BF_BANNER_HTML = (
    '<a class="ed-bf" href="/shop/?utm_source=stories&amp;utm_medium=sidebar&amp;utm_campaign=bf2026" aria-label="Black Friday: 30% off everything at the PMN+ Shop">'
    '<picture>'
    '<source media="(max-width:560px)" srcset="/assets/promo/bf26-slim.webp" width="320" height="100">'
    '<source media="(max-width:900px)" srcset="/assets/promo/bf26-bar.webp" width="970" height="90">'
    '<img src="/assets/promo/bf26-side.webp" width="300" height="600" alt="Black Friday at the PMN+ Shop: up to 30% off. Get all products." loading="lazy" decoding="async">'
    '</picture></a>'
)

# Wide Black Friday banner for listing pages (/stories, categories, tags, authors, /digital-magazine). Remove with BF_SLIDE_HTML = "".
BF_SLIDE_HTML = (
    '<a class="ed-bfs" href="/shop/?utm_source=stories&amp;utm_medium=listing&amp;utm_campaign=bf2026" aria-label="Black Friday: 30% off everything at the PMN+ Shop">'
    '<picture><source media="(max-width:700px)" srcset="/assets/promo/bf26-wide-sm.webp" width="750" height="250">'
    '<img src="/assets/promo/bf26-wide.webp" width="1500" height="500" alt="Black Friday at the PMN+ Shop: up to 30% off. Get all products. For the culture." loading="lazy" decoding="async">'
    '</picture></a>'
)

def rail_card(p, idx):
    cat = idx["cat"].get(p.get("category_id"), {})
    au = idx["au"].get(p.get("author_id"), {})
    thumb = p.get("hero_image_url") or ""
    img = f'<img class="thumb" loading="lazy" decoding="async" src="{esc(img_src(thumb, 320))}" alt="{esc(p.get("hero_alt") or p["title"])}">' if thumb else '<div class="thumb"></div>'
    return (f'<a class="ed-scard" href="/stories/{esc(p["slug"])}">{img}'
            f'<div class="meta"><span class="cat">{esc((cat.get("name") or "").upper())}</span>'
            f'<span class="t">{esc(p["title"])}</span>'
            f'<span class="by">{esc(au.get("name") or "PMN+")}</span></div></a>')

def big_card(p, idx):
    cat = idx["cat"].get(p.get("category_id"), {})
    au = idx["au"].get(p.get("author_id"), {})
    thumb = p.get("hero_image_url") or ""
    img = f'<img class="ph" loading="lazy" decoding="async" src="{esc(img_src(thumb, 640))}" srcset="{esc(img_set(thumb, (320, 640)))}" sizes="(max-width:600px) 100vw, 380px" alt="{esc(p.get("hero_alt") or p["title"])}">' if thumb else '<div class="ph"></div>'
    return (f'<a class="ed-card" href="/stories/{esc(p["slug"])}">{img}<div class="b">'
            f'<span class="cat">{esc((cat.get("name") or "").upper())}</span>'
            f'<span class="t">{esc(p["title"])}</span>'
            f'<span class="d">{esc(p.get("dek") or "")}</span>'
            f'<span class="by">{esc(au.get("name") or "PMN+")}</span></div></a>')

# ---------- related ----------
def related(post, idx, n=6):
    others = [q for q in idx["posts"] if q["id"] != post["id"]]
    tagset = set(t.lower() for t in (post.get("tags") or []))
    def score(q):
        s = len(tagset & set(t.lower() for t in (q.get("tags") or []))) * 2
        if q.get("category_id") == post.get("category_id"): s += 1
        if q.get("issue_id") == post.get("issue_id"): s += 1
        return s
    ranked = sorted(others, key=lambda q: (-score(q), q.get("published_at") or ""), reverse=False)
    return ranked[:n]

# ---------- quick answers ----------
# answers.json: a short, sourced "Quick facts" box at the top of stories that rank just off page one
# for a question ("when did X die", "what was the Mau"). Its FAQ is shown on the page and mirrored
# in FAQPage schema, so the schema always matches visible content.
_ANS_PATH = os.path.join(HERE, "answers.json")
ANSWERS = {k: v for k, v in json.load(open(_ANS_PATH)).items() if not k.startswith("_")} if os.path.exists(_ANS_PATH) else {}

# Lyrics / song stories: an answers.json entry can carry "song": {name, by: [artist names], released,
# language, listen: [[label, url], ...]}. It renders a "Song facts" box (artists link to their /artists hub)
# and MusicRecording schema. The lyrics themselves stay in the story body, and only run with the
# artist's permission.
def _artist_link(name):
    k = next((k for k, v in ARTISTS.items() if v["name"].lower() == name.lower()), None)
    return f'<a href="/artists/{k}">{esc(name)}</a>' if k else esc(name)

def song_block(slug):
    sg = (ANSWERS.get(slug) or {}).get("song")
    if not sg:
        return ""
    rows = [("Song", esc(sg["name"])), ("By", ", ".join(_artist_link(n) for n in sg.get("by", [])))]
    if sg.get("released"): rows.append(("Released", esc(sg["released"])))
    if sg.get("language"): rows.append(("Language", esc(sg["language"])))
    if sg.get("listen"):
        rows.append(("Listen", " · ".join(f'<a href="{esc(u)}" rel="noopener" target="_blank">{esc(l)}</a>' for l, u in sg["listen"])))
    dl = "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
    return f'<aside class="ed-answer ed-song" aria-label="Song facts"><div class="ey">SONG FACTS</div><dl>{dl}</dl></aside>'

def song_ld(slug):
    sg = (ANSWERS.get(slug) or {}).get("song")
    if not sg:
        return None
    by = []
    for n in sg.get("by", []):
        k = next((k for k, v in ARTISTS.items() if v["name"].lower() == n.lower()), None)
        by.append({"@type": ARTISTS[k].get("type", "Person") if k else "Person", "name": n,
                   **({"url": SITE + "/artists/" + k} if k else {})})
    node = {"@type": "MusicRecording", "@id": SITE + "/stories/" + slug + "#song", "name": sg["name"], "byArtist": by}
    if sg.get("released_iso"): node["datePublished"] = sg["released_iso"]
    if sg.get("language_code"): node["inLanguage"] = sg["language_code"]
    if sg.get("listen"): node["sameAs"] = [u for _, u in sg["listen"]]
    return node

def answer_block(slug):
    a = ANSWERS.get(slug)
    if not a:
        return ""
    if not a.get("summary"):
        return song_block(slug)
    facts = "".join(f"<dt>{esc(k)}</dt><dd>{esc(v)}</dd>" for k, v in a.get("facts", []))
    return ('<aside class="ed-answer" aria-label="Quick facts"><div class="ey">QUICK FACTS</div>'
            f'<p class="ed-answer-sum">{esc(a["summary"])}</p>'
            + (f'<dl>{facts}</dl>' if facts else "") + '</aside>' + song_block(slug))

def answer_faq_html(slug):
    a = ANSWERS.get(slug)
    if not a or not a.get("faq"):
        return ""
    faq = "".join(f"<h3>{esc(q)}</h3><p>{esc(ans)}</p>" for q, ans in a["faq"])
    return f'<section class="ed-faq"><h2>Questions people ask</h2>{faq}</section>'

def answer_faq_ld(slug):
    a = ANSWERS.get(slug)
    if not a or not a.get("faq"):
        return None
    return {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": ans}} for q, ans in a["faq"]]}

# ---------- JSON-LD ----------
def faq_ld(body_html):
    """Return an FAQPage node built from a story's own visible Q&A, or None.
    Only fires on genuine interview Q&A markup (<li>/<p> with a <strong>question?</strong>),
    so the schema always matches content shown on the page (Google policy)."""
    if not body_html:
        return None
    pairs = re.findall(r"<li>\s*<strong>(.*?)</strong>(.*?)</li>", body_html, re.S)
    if len(pairs) < 2:
        pairs = re.findall(r"<p>\s*<strong>(.*?)</strong>(.*?)</p>", body_html, re.S)
    def _clean(s):
        s = re.sub(r"<[^>]+>", " ", s)
        return re.sub(r"\s+", " ", html.unescape(s)).strip()
    qa = []
    for q, a in pairs:
        qt, at = _clean(q), _clean(a)
        if qt.endswith("?") and at:
            qa.append((qt, at))
    if len(qa) < 2:
        return None
    return {"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": qt,
         "acceptedAnswer": {"@type": "Answer", "text": at}} for qt, at in qa]}


def post_ld(post, idx):
    cat = idx["cat"].get(post.get("category_id"), {})
    au = idx["au"].get(post.get("author_id"), {})
    iss = idx["iss"].get(post.get("issue_id"))
    url = post.get("canonical_url") or (SITE + "/stories/" + post["slug"])
    imgs = [post["hero_image_url"]] if post.get("hero_image_url") else []
    org = {"@type": "Organization", "@id": ORG_ID, "name": "PMN+",
           "alternateName": "Polynesian Music Network Plus", "url": SITE,
           "logo": SITE + "/shop/brand/pmn-plus-logo-black.png"}
    article = {
        "@type": post.get("schema_type") or "Article",
        "@id": url + "#article",
        "headline": trim(post["title"], 110),
        "description": post.get("seo_description") or trim(post.get("dek") or "", 155),
        "image": imgs,
        "datePublished": post.get("published_at"),
        "dateModified": post.get("updated_at") or post.get("published_at"),
        "author": {"@type": "Person", "name": au.get("name") or "PMN+",
                   "url": SITE + "/stories/author/" + (au.get("slug") or "pmn")},
        "publisher": {"@id": ORG_ID},
        "mainEntityOfPage": url,
        "articleSection": cat.get("name"),
        "keywords": ", ".join(post.get("keywords") or []),
    }
    crumbs = [("Home", SITE + "/"), ("Stories", SITE + "/stories")]
    if cat: crumbs.append((cat.get("name"), SITE + "/stories/" + cat.get("slug")))
    crumbs.append((post["title"], url))
    breadcrumb = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": n, "item": u} for i, (n, u) in enumerate(crumbs)]}
    graph = [article, breadcrumb, org]
    _tags = post.get("tags") or []
    if _tags:
        article["about"] = [{"@type": "Thing", "name": t} for t in _tags[:8]]
    _song = song_ld(post["slug"])
    if _song:
        graph.append(_song)
        article["about"] = (article.get("about") or []) + [{"@id": _song["@id"]}]
    faq = answer_faq_ld(post["slug"]) or faq_ld(post.get("body_html"))
    if faq:
        faq["@id"] = url + "#faq"
        graph.append(faq)
    if iss:
        article["isPartOf"] = {"@type": "CollectionPage", "@id": SITE + "/digital-magazine/" + iss["slug"] + "#issue",
                               "name": "PMN+ Magazine — " + iss["title"]}
    return {"@context": "https://schema.org", "@graph": graph}

# ---------- pages ----------
AD_CLIENT = "ca-pub-3037842844679541"
AD_SLOT = "6402021036"
def inject_ad(body_html):
    """Place one in-article ad after the 3rd paragraph. Skips short posts (<4 paragraphs)."""
    if not body_html:
        return body_html
    parts = re.split(r"(</p>)", body_html)
    closes = [i for i, x in enumerate(parts) if x == "</p>"]
    if len(closes) < 4:
        return body_html
    ad = ('<div class="ed-ad"><span class="ed-ad-label">Advertisement</span>'
          '<ins class="adsbygoogle" style="display:block;text-align:center" '
          'data-ad-layout="in-article" data-ad-format="fluid" '
          'data-ad-client="' + AD_CLIENT + '" data-ad-slot="' + AD_SLOT + '"></ins>'
          '<script>(adsbygoogle=window.adsbygoogle||[]).push({});</script></div>')
    parts.insert(closes[2] + 1, ad)
    return "".join(parts)

def post_page(post, idx):
    cat = idx["cat"].get(post.get("category_id"), {})
    au = idx["au"].get(post.get("author_id"), {})
    iss = idx["iss"].get(post.get("issue_id"))
    url = post.get("canonical_url") or (SITE + "/stories/" + post["slug"])
    title = post.get("seo_title") or (post["title"] + " | PMN+")
    desc = post.get("seo_description") or trim(post.get("dek") or "", 155)
    kicker = (cat.get("name") or "").upper() + (" · COVER STORY" if post.get("is_cover_story") else "")
    hero = ""
    if post.get("hero_image_url"):
        hero = (f'<div class="ed-hero"><img fetchpriority="high" src="{esc(img_src(post["hero_image_url"], 1080))}" srcset="{esc(img_set(post["hero_image_url"], (640, 1080, 1600)))}" sizes="(max-width:1100px) 100vw, 1060px" alt="{esc(post.get("hero_alt") or post["title"])}">'
                f'<div class="grad"></div><div class="copy"><span class="ed-chip">{esc(kicker)}</span>'
                f'<h1>{esc(post["title"])}</h1><p class="ed-dek">{esc(post.get("dek") or "")}</p>'
                f'{byline(post, au)}</div></div>')
    else:
        hero = (f'<div class="ed-head"><span class="ey">{esc(kicker)}</span><h1>{esc(post["title"])}</h1>'
                f'<p>{esc(post.get("dek") or "")}</p>{byline(post, au)}</div>')
    crumb = (f'<div class="ed-crumb"><a href="/stories">Stories</a><span class="sep">/</span>'
             f'<a href="/stories/{esc(cat.get("slug"))}">{esc(cat.get("name"))}</a>'
             f'<span class="sep">/</span><span>{esc(trim(post["title"],40))}</span></div>')
    tags = "".join(f'<a class="ed-tag" href="{esc(tag_href(t))}">{esc(t)}</a>' for t in (post.get("tags") or []))
    _th = [h for h in TEAM_HUBS if h["team"] in story_teams(post)]
    hub_block = ('<div class="ed-tags">More: ' + " \u00b7 ".join('<a class="ed-tag" href="/' + h["slug"] + '">' + esc(h["team_name"]) + '</a>' for h in _th) + '</div>') if _th else ""
    mag_line = ""
    if iss:
        mag_line = (f' Originally published in <a href="/digital-magazine/{esc(iss["slug"])}">'
                    f'PMN+ Magazine, {esc(iss["title"])} ({esc(iss.get("period_label") or "")})</a>.')
    rel = related(post, idx)
    rail = "".join(rail_card(q, idx) for q in rel[:5])
    strip = ""
    issue_mates = [q for q in idx["by_issue"].get(post.get("issue_id"), []) if q["id"] != post["id"]][:3]
    if issue_mates and iss:
        strip = (f'<div class="ed-strip"><div class="ey">FROM THIS ISSUE</div>'
                 f'<h2>{esc(iss["title"])} · Digital Magazine</h2>'
                 f'<div class="grid3">{"".join(big_card(q, idx) for q in issue_mates)}</div></div>')
    # every story gets a matched Shop This Story block, unless the body already hand-placed one
    shop = "" if 'shop-this-story' in (post.get('body_html') or '') else shop_section(post)
    body = f"""<div class="ed-wrap" data-post-slug="{esc(post['slug'])}" data-content-ref="{esc(post['slug'])}">
{crumb}
{hero}
<div class="ed-grid">
<article class="ed-article">
{answer_block(post['slug'])}{inject_ad(post.get('body_html') or '')}
{answer_faq_html(post['slug'])}{shop}
{hub_block}<div class="ed-tags">{tags}</div>
<p class="ed-rights">{esc(post.get('rights_note') or '')}{mag_line}</p>
{strip}
</article>
<aside class="ed-aside">
{BF_BANNER_HTML}<h2 class="ed-rail-h">More Stories</h2>
<div class="ed-cards">{rail}</div>
<a class="ed-btn" href="/stories">Browse all stories &rarr;</a>
</aside>
</div>
</div>"""
    return page(title, desc, url, body=body, og_image=post.get("og_image_url") or post.get("hero_image_url"),
                og_type="article", ld=post_ld(post, idx),
                head_extra=f'<meta property="article:published_time" content="{esc(post.get("published_at"))}">'
                           f'<meta property="article:author" content="{esc(au.get("name") or "PMN+")}">'
                           f'<meta property="article:section" content="{esc(cat.get("name"))}">')

def byline(post, au):
    bits = [f'<span class="who">{esc(au.get("name") or "PMN+")}</span>']
    if post.get("published_at"):
        bits.append(f'<span class="dot"></span><span>{fmt_date(post["published_at"])}</span>')
    if post.get("reading_minutes"):
        bits.append(f'<span class="dot"></span><span>{int(post["reading_minutes"])} min read</span>')
    return '<div class="ed-byline">' + "".join(bits) + "</div>"

def fmt_date(iso):
    try:
        return datetime.fromisoformat(iso.replace("Z", "+00:00")).strftime("%B %-d, %Y")
    except Exception:
        return iso or ""

def index_page(title, desc, canonical, heading, eyebrow, posts, idx, *, cats_nav=None, intro="", on=None, og=None, bg_video=None, og_video=None, robots="index,follow"):
    # A hub with its own share card uses it. Tag hubs have none and lead with their newest story,
    # which is genuinely what that page is about.
    og = og or next((p.get("hero_image_url") for p in posts if p.get("hero_image_url")), None)
    cards = "".join(big_card(p, idx) for p in posts) or '<p style="color:var(--dim)">No stories yet.</p>'
    cat_links = ""
    if cats_nav:
        cat_links = '<nav class="ed-cats"><a href="/stories"' + (' class="on"' if on is None else "") + ">All</a>" + "".join(
            f'<a href="/stories/{esc(c["slug"])}"' + (' class="on"' if on == c["slug"] else "") + f'>{esc(c["name"])}</a>'
            for c in cats_nav) + "</nav>"
    head = (f'<div class="ed-head"><span class="ey">{esc(eyebrow)}</span>'
            f'<h1>{esc(heading)}</h1>{("<p>"+esc(intro)+"</p>") if intro else ""}{cat_links}</div>')
    grid = BF_SLIDE_HTML + f'<div class="ed-grid-cards">{cards}</div>'
    if bg_video:
        vid = ("<script>(function(){var v=document.querySelector('.ed-maghero .bgv video[data-lazy]');"
               "if(!v)return;var c=navigator.connection;"
               "if((c&&c.saveData)||matchMedia('(prefers-reduced-motion:reduce)').matches||!('IntersectionObserver' in window))return;"
               "var loaded=false;new IntersectionObserver(function(es){es.forEach(function(e){"
               "if(e.isIntersecting){if(!loaded){v.querySelectorAll('source').forEach(function(s){s.src=s.dataset.src});v.load();loaded=true}"
               "v.play().catch(function(){})}else if(loaded)v.pause()})},{rootMargin:'300px 0px'}).observe(v.parentElement)})();</script>")
        body = (f'<section class="ed-maghero"><div class="bgv" aria-hidden="true">'
                f'<video muted loop playsinline preload="none" data-lazy>'
                f'<source data-src="{esc(bg_video)}" type="video/mp4"></video></div>'
                f'<div class="ed-wrap">{head}</div></section>'
                f'<div class="ed-wrap">{grid}</div>' + vid)
    else:
        body = f'<div class="ed-wrap">{head}{grid}</div>'
    return page(title, desc, canonical, body=body, og_image=og, og_video=og_video, robots=robots)

def magazine_page(iss, idx):
    posts = idx["by_issue"].get(iss["id"], [])
    url = SITE + "/digital-magazine/" + iss["slug"]
    title = iss.get("seo_title") or ("PMN+ Digital Magazine — " + iss["title"])
    desc = iss.get("seo_description") or trim(iss.get("intro") or "", 155)
    cover = iss.get("cover_image_url")
    # The cover is the point of a magazine — show it whole, never cropped behind text.
    n = len(posts)
    cov = (f'<div class="ed-issue-hero">'
           + (f'<div class="ed-issue-cover"><img src="{esc(cover)}" '
              f'alt="PMN+ {esc(iss["title"])} cover"></div>' if cover else "")
           + f'<div class="ed-issue-meta"><span class="ed-chip">DIGITAL MAGAZINE</span>'
             f'<h1>{esc(iss["title"])}</h1>'
             f'<p class="ed-dek">{esc(iss.get("intro") or "")}</p>'
             f'<div class="ed-byline"><span>{esc(iss.get("period_label") or "")}</span>'
             f'<span class="dot"></span><span>{n} {"story" if n == 1 else "stories"}</span></div>'
             f'</div></div>')
    toc = "".join(big_card(p, idx) for p in posts)
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "CollectionPage", "@id": url + "#issue", "name": title, "url": url,
         "description": desc, "isPartOf": {"@id": ORG_ID},
         "hasPart": [SITE + "/stories/" + p["slug"] for p in posts]},
        {"@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "url": SITE + "/stories/" + p["slug"], "name": p["title"]}
            for i, p in enumerate(posts)]},
        {"@type": "Organization", "@id": ORG_ID, "name": "PMN+", "url": SITE,
         "logo": SITE + "/shop/brand/pmn-plus-logo-black.png"}]}
    body = (f'<div class="ed-wrap"><div class="ed-crumb"><a href="/digital-magazine">Digital Magazine</a>'
            f'<span class="sep">/</span><span>{esc(iss["title"])}</span></div>{cov}'
            f'<div class="ed-strip"><div class="ey">IN THIS ISSUE</div>'
            f'<h2>{len(posts)} stories</h2><div class="grid3">{toc}</div></div></div>')
    return page(title, desc, url, body=body, og_image=cover, og_type="website", ld=ld)

# ---------- feeds ----------
def rss(posts, idx):
    items = []
    for p in sorted(posts, key=lambda q: q.get("published_at") or "", reverse=True)[:50]:
        url = SITE + "/stories/" + p["slug"]
        pub = p.get("published_at") or ""
        try:
            pub = datetime.fromisoformat(pub.replace("Z", "+00:00")).strftime("%a, %d %b %Y %H:%M:%S +0000")
        except Exception:
            pass
        items.append(f"""<item><title>{esc(p['title'])}</title><link>{esc(url)}</link>
<guid isPermaLink="true">{esc(url)}</guid><pubDate>{esc(pub)}</pubDate>
<description>{esc(p.get('seo_description') or p.get('dek') or '')}</description>
{('<enclosure url="'+esc(p['hero_image_url'])+'" type="image/jpeg"/>') if p.get('hero_image_url') else ''}</item>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
<title>PMN+ Stories</title><link>{SITE}/stories</link>
<description>Pacific music, sport and culture from PMN+.</description><language>en-us</language>
{''.join(items)}
</channel></rss>"""

def body_text_len(p):
    """Visible characters in a post body — used to keep photo-only pages out of the sitemap."""
    return len(re.sub(r"<[^>]+>", "", p.get("body_html") or ""))


# Two pages in the archive are photographs with a caption and nothing else — a full-page
# in-memoriam portrait (53 chars) and a Through the Lens spread (184). They belong in their
# issue and stay linked from it, but submitting them invites Google to index pages with
# nothing to rank. The threshold sits deliberately below the shortest real news hit
# (a 260-char coupon page, a 399-char single-paragraph story), so it excludes photo pages
# and nothing else. Raise it only with the same check: query the real bodies first.
THIN_CHARS = 200

# Tag pages. 510 tags, and ~440 of them hold one or two stories: near-empty lists that filled
# Google's "Discovered - currently not indexed" queue and slowed crawling of real stories and hubs.
# A tag page with fewer than MIN_TAG_STORIES stories is still built and linked (readers can use it)
# but is noindex,follow and left out of the sitemap. Tags that repeat a category name (music,
# sports, culture, community, entertainment) aren't built at all: their chips link to the category
# page and vercel.json 301s the old /stories/tag/<category> URLs there.
MIN_TAG_STORIES = 3
CAT_SLUGS = set()  # filled in main() from the live categories

# Artist hubs (artists.json): /artists/<slug>. An artist's tag links to the hub instead of a tag page.
_ART_PATH = os.path.join(HERE, "artists.json")
ARTISTS = {k: v for k, v in json.load(open(_ART_PATH)).items() if not k.startswith("_")} if os.path.exists(_ART_PATH) else {}
ARTIST_TAGS = {v["tag"]: k for k, v in ARTISTS.items()}

def tag_href(t):
    ts = slugify(t)
    if ts in ARTIST_TAGS:
        return "/artists/" + ARTIST_TAGS[ts]
    return "/stories/" + ts if ts in CAT_SLUGS else "/stories/tag/" + ts

def artist_posts(slug, posts):
    """(tagged, mentioned): stories tagged with the artist, then other stories whose text names them."""
    a = ARTISTS[slug]
    tagged = [p for p in posts if a["tag"] in {slugify(t) for t in (p.get("tags") or [])}]
    names = [a["name"]] + a.get("aliases", [])
    rx = re.compile(r"(?<![\w])(" + "|".join(re.escape(n) for n in names) + r")(?![\w])", re.I)
    seen = {p["slug"] for p in tagged}
    mentioned = [p for p in posts if p["slug"] not in seen and rx.search(re.sub(r"<[^>]+>", " ", p.get("body_html") or ""))]
    return tagged, mentioned

def artist_page(slug, tagged, mentioned, idx):
    a = ARTISTS[slug]
    url = SITE + "/artists/" + slug
    head = (f'<div class="ed-head"><span class="ey">Artist</span><h1>{esc(a["name"])}</h1>'
            f'<p>{esc(a["intro"])}</p></div>')
    grid = lambda ps: '<div class="ed-grid-cards">' + "".join(big_card(p, idx) for p in ps) + '</div>'
    body = ('<div class="ed-wrap">'
            f'<div class="ed-crumb"><a href="/artists">Artist Hub</a><span class="sep">/</span><span>{esc(a["name"])}</span></div>'
            + head
            + (f'<h2 class="ed-sec-h">Stories</h2>{grid(tagged)}' if tagged else "")
            + (f'<h2 class="ed-sec-h">Also featured in</h2>{grid(mentioned[:24])}' if mentioned else "")
            + '<p class="ed-more"><a href="/artists">Artist Hub</a> · <a href="/polynesian-music">Polynesian music guide</a> · <a href="/stories/music">Music stories</a></p>'
            + '</div>')
    items = tagged + mentioned[:24]
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "ProfilePage", "@id": url + "#page", "url": url, "name": a["name"] + " | PMN+",
         "mainEntity": {"@type": a.get("type", "Person"), "@id": url + "#artist", "name": a["name"],
                        "description": a["intro"], **({"sameAs": a["sameAs"]} if a.get("sameAs") else {})},
         "publisher": {"@id": ORG_ID}},
        {"@type": "ItemList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "url": SITE + "/stories/" + p["slug"]} for i, p in enumerate(items)]},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Artist Hub", "item": SITE + "/artists"},
            {"@type": "ListItem", "position": 2, "name": a["name"], "item": url}]},
    ]}
    og = next((p.get("hero_image_url") for p in items if p.get("hero_image_url")), None)
    return page(f'{a["name"]}: Stories, Interviews & Music | PMN+',
                trim(f'{a["name"]} on PMN+: ' + a["intro"], 155), url, body=body, ld=ld, og_image=og)

def artists_index(counts, idx):
    rows = "".join(f'<li><a href="/artists/{esc(k)}"><b>{esc(ARTISTS[k]["name"])}</b><span>{n} {"story" if n == 1 else "stories"}</span></a></li>'
                   for k, n in sorted(counts.items(), key=lambda kv: ARTISTS[kv[0]]["name"].lower()))
    # Hero: the homepage background video (a 960px, muted copy of /assets/bg.mp4) behind the heading,
    # lazy-loaded with the same loader as the /stories hero.
    vid = ("<script>(function(){var v=document.querySelector('.ed-maghero .bgv video[data-lazy]');"
           "if(!v)return;var c=navigator.connection;"
           "if((c&&c.saveData)||matchMedia('(prefers-reduced-motion:reduce)').matches||!('IntersectionObserver' in window))return;"
           "var loaded=false;new IntersectionObserver(function(es){es.forEach(function(e){"
           "if(e.isIntersecting){if(!loaded){v.querySelectorAll('source').forEach(function(s){s.src=s.dataset.src});v.load();loaded=true}"
           "v.play().catch(function(){})}else if(loaded)v.pause()})},{rootMargin:'300px 0px'}).observe(v.parentElement)})();</script>")
    body = ('<section class="ed-maghero"><div class="bgv" aria-hidden="true">'
            '<video muted loop playsinline preload="none" data-lazy><source data-src="/assets/home/home-hero-bg-960.mp4" type="video/mp4"></video></div>'
            '<div class="ed-wrap"><div class="ed-head"><span class="ey">PMN+ Music</span><h1>Artist Hub</h1>'
            '<p>The Pacific artists PMN+ covers most: every interview, feature and playlist they appear in.</p></div></div></section>'
            '<div class="ed-wrap">'
            f'<ul class="ed-artists">{rows}</ul>'
            '<p class="ed-more"><a href="/polynesian-music">Polynesian music guide</a> · <a href="/stories/music">Music stories</a></p></div>' + vid)
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "url": SITE + "/artists", "name": "Artist Hub | PMN+",
          "publisher": {"@id": ORG_ID}}
    return page("Artist Hub: Pacific & Pasifika Artists | PMN+", "Stories, interviews and playlists for the Pacific and Pasifika artists PMN+ covers, from Josh Tatofi and Aaradhna to Common Kings.",
                SITE + "/artists", body=body, ld=ld)


def sitemap(posts, issues, cats, authors, idx):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = [(SITE + "/stories", now), (SITE + "/digital-magazine", now)]
    urls += [(SITE + "/" + h["slug"], now) for h in TEAM_HUBS]
    # a hub with no published stories renders an empty page; don't submit one
    for c in cats:
        if any(p.get("category_id") == c["id"] for p in posts):
            urls.append((SITE + "/stories/" + c["slug"], now))
    for a in authors:
        if any(p.get("author_id") == a["id"] for p in posts):
            urls.append((SITE + "/stories/author/" + a["slug"], now))
    for p in posts:
        if body_text_len(p) < THIN_CHARS:
            continue
        lm = (p.get("updated_at") or p.get("published_at") or now)[:10]
        urls.append((SITE + "/stories/" + p["slug"], lm))
    for i in issues:
        lm = (i.get("updated_at") or i.get("published_at") or now)[:10]
        urls.append((SITE + "/digital-magazine/" + i["slug"], lm))
    tag_count = {}
    for p in posts:
        for ts in {slugify(t) for t in (p.get("tags") or [])}:
            if ts:
                tag_count[ts] = tag_count.get(ts, 0) + 1
    for ts, n in tag_count.items():
        if n >= MIN_TAG_STORIES and ts not in CAT_SLUGS and ts not in ARTIST_TAGS:
            urls.append((SITE + "/stories/tag/" + ts, now))
    if ARTISTS:
        urls.append((SITE + "/artists", now))
        urls += [(SITE + "/artists/" + k, now) for k in ARTISTS]
    body = "".join(f"<url><loc>{esc(u)}</loc><lastmod>{lm}</lastmod></url>" for u, lm in urls)
    return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + body + "</urlset>"

# ---------- write helpers ----------
def write(relpath, content):
    path = os.path.join(ROOT, relpath)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(content)
    return relpath

# ---------- main ----------
_IMG_CACHE = {}


def grab(url):
    """Download an image once per run into a temp file. Returns a path, or None if it can't."""
    if not url:
        return None
    if url in _IMG_CACHE:
        return _IMG_CACHE[url]
    try:
        d = os.path.join(tempfile.gettempdir(), "pmn-og")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, hashlib.sha1(url.encode()).hexdigest() + ".img")
        if not os.path.exists(p):
            with urllib.request.urlopen(url, timeout=25) as r, open(p, "wb") as f:
                f.write(r.read())
        _IMG_CACHE[url] = p
    except Exception as e:
        print(f"  og image unavailable ({e}): {url}")
        _IMG_CACHE[url] = None
    return _IMG_CACHE[url]


def make_cards(cats, authors, issues, newest, idx):
    """Render the hub share cards into assets/og/ and return {name: absolute URL}.

    Stories and issues keep their own photography — a story's hero, an issue's cover. Only the hubs
    get a card, because no single photo represents them. /digital-magazine gets the covers on a
    shelf, so no one issue stands for the magazine; the rest get a collage of their own stories under
    a black gradient. Tag hubs are left out on purpose: a tag page really does lead with its newest
    story, and a real photograph beats a built card when shared.

    Black and white only — per the brand guide PMN+ carries no accent colour. If Pillow, the font or
    the images are missing the cards still render as type on black, and if the module itself won't
    import every caller falls back to the site-wide OG.
    """
    try:
        import og_cards
    except Exception as e:
        print(f"  og cards skipped ({e}); hubs fall back to the site OG")
        return {}
    logo = os.path.join(ROOT, "assets", "pmn-logo.png")
    heroes = lambda ps: [g for g in (grab(p.get("hero_image_url")) for p in ps[:3]) if g]
    covers = [g for g in (grab(i.get("cover_image_url")) for i in
                          sorted(issues, key=lambda x: x.get("published_at") or "", reverse=True)[:3]) if g]

    # /digital-magazine and /stories carry their own committed branded video share cards
    # (assets/og/<name>.mp4 as og:video + a matching .jpg poster), so they are not generated here.
    # The category and author hubs still get a collage card.
    want = []
    for c in cats:
        want.append(("category-" + c["slug"], c["name"], "PMN+ Stories",
                     heroes([p for p in newest if p.get("category_id") == c["id"]]), "bleed"))
    for a in authors:
        want.append(("author-" + a["slug"], a["name"], "PMN+ " + (a.get("role") or "Writer"),
                     heroes([p for p in newest if p.get("author_id") == a["id"]]), "bleed"))

    made, withimg = {}, 0
    for name, headline, eyebrow, imgs, layout in want:
        try:
            og_cards.card(os.path.join(ROOT, "assets", "og", name + ".jpg"),
                          headline, eyebrow, images=imgs, layout=layout, logo=logo)
            made[name] = SITE + "/assets/og/" + name + ".jpg"
            withimg += 1 if imgs else 0
        except Exception as e:
            print(f"  og card {name} failed ({e})")
    print(f"  {len(made)} share cards -> assets/og/ ({withimg} with photography)")
    return made


def magazine_index(issues, idx, og=None):
    """/digital-magazine. The newest issue leads with its cover whole and its cover story named;
    older issues follow as cards. One issue in a bare auto-fill grid left most of the page empty,
    which is the wrong first impression for the magazine."""
    order = sorted(issues, key=lambda x: x.get("published_at") or "", reverse=True)
    lead, rest = order[0], order[1:]

    def count(i):
        n = len(idx["by_issue"].get(i["id"], []))
        return f'{n} {"story" if n == 1 else "stories"}'

    def feature(i):
        ps = idx["by_issue"].get(i["id"], [])
        cs = next((p for p in ps if p.get("is_cover_story")), None)
        cover = i.get("cover_image_url")
        return (
            '<div class="ed-issue-hero ed-issue-lead">'
            + (f'<a class="ed-issue-cover" href="/digital-magazine/{esc(i["slug"])}">'
               f'<img src="{esc(cover)}" alt="PMN+ {esc(i["title"])} cover"></a>' if cover else "")
            + '<div class="ed-issue-meta"><span class="ed-chip">LATEST ISSUE</span>'
              f'<h1>{esc(i["title"])}</h1>'
              f'<p class="ed-dek">{esc(i.get("intro") or "")}</p>'
            + (f'<p class="ed-lead-cs">Cover story: <a href="/stories/{esc(cs["slug"])}">'
               f'{esc(cs["title"])}</a></p>' if cs else "")
            + f'<div class="ed-byline"><span>{esc(i.get("period_label") or "")}</span>'
              f'<span class="dot"></span><span>{count(i)}</span></div>'
              f'<a class="ed-btn ed-btn-lead" href="/digital-magazine/{esc(i["slug"])}">'
              f'Read the issue &rarr;</a></div></div>')

    def card(i):
        cover = i.get("cover_image_url")
        return (f'<a class="ed-card issue" href="/digital-magazine/{esc(i["slug"])}">'
                + (f'<img class="ph" loading="lazy" src="{esc(cover)}" '
                   f'alt="PMN+ {esc(i["title"])} cover">' if cover else '<div class="ph"></div>')
                + f'<div class="b"><span class="cat">{esc(i.get("period_label") or "ISSUE")}</span>'
                  f'<span class="t">{esc(i["title"])}</span>'
                  f'<span class="d">{esc(i.get("intro") or "")}</span>'
                  f'<span class="by">{count(i)}</span></div></a>')

    archive = (f'<div class="ed-strip"><span class="ey">THE ARCHIVE</span>'
               f'<h2>Past issues</h2><div class="ed-grid-cards">'
               + "".join(card(i) for i in rest) + '</div></div>') if rest else ""

    maghero = (
        '<section class="ed-maghero">'
        '<div class="bgv" aria-hidden="true"><video muted loop playsinline preload="none" data-lazy>'
        '<source data-src="/assets/home/mag-bg.mp4" type="video/mp4"></video></div>'
        '<div class="ed-wrap"><div class="ed-head"><span class="ey">PMN+</span>'
        '<h1>Digital Magazine</h1>'
        '<p>Every issue, read online, story by story.</p></div>'
        + feature(lead) +
        '</div></section>')
    vidjs = ("<script>(function(){var v=document.querySelector('.ed-maghero .bgv video[data-lazy]');"
             "if(!v)return;var c=navigator.connection;"
             "if((c&&c.saveData)||matchMedia('(prefers-reduced-motion:reduce)').matches||!('IntersectionObserver' in window))return;"
             "var loaded=false;new IntersectionObserver(function(es){es.forEach(function(e){"
             "if(e.isIntersecting){if(!loaded){v.querySelectorAll('source').forEach(function(s){s.src=s.dataset.src});v.load();loaded=true}"
             "v.play().catch(function(){})}else if(loaded)v.pause()})},{rootMargin:'300px 0px'}).observe(v.parentElement)})();</script>")
    return page("Digital Magazine | PMN+", "Every issue of the PMN+ digital magazine.",
                SITE + "/digital-magazine",
                og_image=SITE + "/assets/og/digital-magazine.jpg",
                og_video=SITE + "/assets/og/digital-magazine.mp4",
                body=maghero + ('<div class="ed-wrap">' + BF_SLIDE_HTML + archive + '</div>' if archive else '') + vidjs)


# ---------- team hubs ----------
TEAM_HUBS = [
  {
    "slug": "toa-samoa", "team": "samoa", "team_name": "Toa Samoa",
    "title": "Toa Samoa: News, Jerseys & Merch | PMN+",
    "desc": "Everything Toa Samoa - news on Samoa's rugby league team, game coverage, the culture behind the crest, and Toa Samoa jerseys, hats and tees.",
    "eyebrow": "RUGBY LEAGUE", "h1": "Toa Samoa",
    "hero_image": "https://zacfssfjlmixnqhjuoed.supabase.co/storage/v1/object/public/media/stories/november-2025/toa-samoa-fan-day-western-sydney-hero.jpg",
    "intro": "The warriors of Samoa - the stories, the culture, and the gear to rep the blue.",
    "about": [
      "Toa Samoa - the warriors of Samoa - are the national rugby league team of Samoa. Long cast as underdogs of the international game, they stunned the world by reaching the final of the 2022 Rugby League World Cup, and have since become one of the proudest movements in Pacific sport.",
      "Backed by a sea of blue, Toa Samoa carry more than a jersey. They carry siva, faith, family and the fa'a Samoa onto the world stage. This is your home for the team: the latest stories and game coverage, the culture behind the crest, and the gear to rep the blue.",
    ],
    "shop_h": "Shop Toa Samoa", "shop_p": "Jerseys, snapbacks and tees to rep the blue.",
    "shop_url": "/shop/toa-samoa", "shop_label": "Shop the collection",
    "stories_h": "Latest Toa Samoa stories", "faq_h": "Toa Samoa FAQ",
    "faqs": [
      ("What is Toa Samoa?", "Toa Samoa - the Samoan warriors - is the national rugby league team of Samoa, who reached the 2022 Rugby League World Cup final and anchor the Pacific Championships."),
      ("What does Toa Samoa mean?", "Toa means warrior in Samoan, so Toa Samoa means the warriors of Samoa."),
      ("Where can I get a Toa Samoa jersey?", 'Browse jerseys, hats and tees in the <a href="/shop/toa-samoa">PMN+ Toa Samoa collection</a>.'),
    ],
  },
  {
    "slug": "mate-maa-tonga", "team": "tonga", "team_name": "Mate Ma'a Tonga",
    "title": "Mate Ma'a Tonga: News, Jerseys & Merch | PMN+",
    "desc": "Everything Mate Ma'a Tonga - news on Tonga's rugby league team, game coverage, the culture, and MMT jerseys, 676 tees and merch.",
    "eyebrow": "RUGBY LEAGUE", "h1": "Mate Ma'a Tonga",
    "hero_image": "https://zacfssfjlmixnqhjuoed.supabase.co/storage/v1/object/public/media/stories/november-2025/josh-tatofi-tonga-anthem-eden-park-hero.jpg",
    "intro": "Die for Tonga - the stories, the culture, and the gear to rep the red.",
    "about": [
      "Mate Ma'a Tonga - 'die for Tonga' - are the national rugby league team of Tonga, and one of the great stories of modern rugby league. Powered by a red army of fans, they have toppled some of the game's biggest nations and turned every match into a celebration of Tongan pride.",
      "The 676 worn across their chest is Tonga's international dialing code, carried as a badge of nation and belonging. This is your home for Mate Ma'a Tonga: the latest coverage, the culture, and the gear to rep the red.",
    ],
    "shop_h": "Shop Mate Ma'a Tonga", "shop_p": "Jerseys, 676 tees and more to rep Tonga.",
    "shop_url": "/shop/mate-maa-tonga", "shop_label": "Shop the collection",
    "stories_h": "Latest Tonga stories", "faq_h": "Mate Ma'a Tonga FAQ",
    "faqs": [
      ("What does Mate Ma'a Tonga mean?", "It translates roughly as die for Tonga - the rallying identity of Tonga's national rugby league team."),
      ("What does the 676 mean?", "676 is Tonga's international dialing code, worn as a badge of national pride on Mate Ma'a Tonga gear."),
      ("Where can I get Mate Ma'a Tonga merch?", 'Browse jerseys, 676 tees and more in the <a href="/shop/mate-maa-tonga">PMN+ Mate Ma\'a Tonga collection</a>.'),
    ],
  },
]

def team_hub_page(cfg, idx):
    stories = [p for p in idx["posts"] if cfg["team"] in story_teams(p)]
    stories = sorted(stories, key=lambda q: q.get("published_at") or "", reverse=True)
    url = SITE + "/" + cfg["slug"]
    hero_img = cfg.get("hero_image") or next((p.get("hero_image_url") for p in stories if p.get("hero_image_url")), "")
    if hero_img:
        hero = ('<div class="ed-hero"><img fetchpriority="high" src="' + esc(hero_img) + '" alt="' + esc(cfg["h1"]) + '">'
                '<div class="grad"></div><div class="copy"><span class="ed-chip">' + esc(cfg["eyebrow"]) + '</span>'
                '<h1>' + esc(cfg["h1"]) + '</h1><p class="ed-dek">' + esc(cfg["intro"]) + '</p></div></div>')
    else:
        hero = ('<div class="ed-head"><span class="ey">' + esc(cfg["eyebrow"]) + '</span><h1>'
                + esc(cfg["h1"]) + '</h1><p>' + esc(cfg["intro"]) + '</p></div>')
    about = "".join('<p>' + esc(par) + '</p>' for par in cfg.get("about", []))
    about_sec = ('<article class="ed-article">' + about + '</article>') if about else ""
    cards = "".join(big_card(p, idx) for p in stories[:12]) or '<p style="color:var(--dim)">Stories coming soon.</p>'
    faqs = cfg["faqs"]
    faq_html = "".join('<details class="ed-faq"><summary>' + esc(q) + '</summary><div>' + a + '</div></details>' for q, a in faqs)
    shop_cta = ('<div class="ed-strip"><span class="ey">SHOP</span><h2>' + esc(cfg["shop_h"]) + '</h2><p>'
                + esc(cfg["shop_p"]) + '</p><a class="ed-btn" href="' + esc(cfg["shop_url"]) + '">'
                + esc(cfg["shop_label"]) + ' &rarr;</a></div>')
    grid = ('<div class="ed-strip"><span class="ey">LATEST</span><h2>' + esc(cfg["stories_h"])
            + '</h2><div class="ed-grid-cards">' + cards + '</div></div>')
    faq_sec = '<section class="ed-faqs"><h2>' + esc(cfg["faq_h"]) + '</h2>' + faq_html + '</section>'
    body = '<div class="ed-wrap">' + hero + about_sec + shop_cta + grid + faq_sec + '</div>'
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "SportsTeam", "name": cfg["team_name"], "sport": "Rugby league", "url": url},
        {"@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q,
             "acceptedAnswer": {"@type": "Answer", "text": re.sub(r"<[^>]+>", " ", a).strip()}}
            for q, a in faqs]},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
            {"@type": "ListItem", "position": 2, "name": cfg["team_name"], "item": url}]},
    ]}
    return page(cfg["title"], cfg["desc"], url, body=body, ld=ld, og_image=hero_img or None, og_type="website")


def main():
    data = load_data(sys.argv)
    posts = [p for p in data["posts"] if p.get("status") == "published"]
    issues = [i for i in data["issues"] if i.get("status") == "published"]
    cats = data["categories"]; authors = data["authors"]
    idx = {
        "posts": posts,
        "cat": {c["id"]: c for c in cats},
        "au": {a["id"]: a for a in authors},
        "iss": {i["id"]: i for i in issues},
        "by_issue": {},
    }
    for p in posts:
        idx["by_issue"].setdefault(p.get("issue_id"), []).append(p)
    for k in idx["by_issue"]:
        idx["by_issue"][k].sort(key=lambda q: q.get("order_in_issue") or 0)
    newest = sorted(posts, key=lambda q: q.get("published_at") or "", reverse=True)
    CAT_SLUGS.update(c["slug"] for c in cats if any(p.get("category_id") == c["id"] for p in posts))

    out = []
    # copy assets
    os.makedirs(os.path.join(ROOT, "assets", "content"), exist_ok=True)
    for f in ("story.css", "shop-this-story.css", "shop-this-story.js"):
        src = os.path.join(HERE, f)
        if os.path.exists(src):
            shutil.copy(src, os.path.join(ROOT, "assets", "content", f))
    # posts
    for p in posts:
        out.append(write(f"stories/{p['slug']}/index.html", post_page(p, idx)))
    # stories.json — team-tagged stories for the shop team pages' "Read" carousel
    newest_posts = sorted(posts, key=lambda q: q.get("published_at") or "", reverse=True)
    stories_feed = []
    for p in newest_posts:
        teams = story_teams(p)
        if not teams:
            continue
        cat = idx["cat"].get(p.get("category_id"), {})
        stories_feed.append({
            "s": p["slug"], "t": p["title"], "h": p.get("hero_image_url") or "",
            "d": p.get("published_at") or "", "c": cat.get("name") or "", "team": teams,
        })
    out.append(write("assets/content/stories.json",
                     json.dumps(stories_feed, ensure_ascii=False, separators=(",", ":"))))
    # latest.json — newest stories of every category for the homepage "Top Stories" and
    # "Latest stories" sections, so anything published in Studio shows there on the next build.
    # (stories.json above is team-tagged only and stays for the shop team pages.)
    latest_feed = []
    for p in newest_posts:
        if not p.get("hero_image_url"):
            continue
        cat = idx["cat"].get(p.get("category_id"), {})
        latest_feed.append({
            "s": p["slug"], "t": p["title"], "h": p["hero_image_url"],
            "d": p.get("published_at") or "", "c": cat.get("name") or "",
        })
        if len(latest_feed) >= 40:
            break
    out.append(write("assets/content/latest.json",
                     json.dumps(latest_feed, ensure_ascii=False, separators=(",", ":"))))
    # nav-menu.json — full content feed (all sections, with tags) for the header dropdown image cards
    nav_feed = []
    for p in newest_posts:
        if not p.get("hero_image_url"):
            continue
        cat = idx["cat"].get(p.get("category_id"), {})
        nav_feed.append({
            "s": p["slug"], "t": p["title"], "h": p["hero_image_url"],
            "c": cat.get("name") or "", "tg": [t.lower() for t in (p.get("tags") or [])],
        })
    out.append(write("assets/content/nav-menu.json",
                     json.dumps(nav_feed, ensure_ascii=False, separators=(",", ":"))))
    # Share cards for the hubs. /digital-magazine is about every issue and /stories about every
    # story, so neither can honestly borrow one story's photograph.
    # an empty hub is a dead end: keep it out of the filter row, the cards and the sitemap
    live_cats = [c for c in cats if any(p.get("category_id") == c["id"] for p in newest)]
    live_authors = [a for a in authors if any(p.get("author_id") == a["id"] for p in newest)]
    cards = make_cards(live_cats, live_authors, issues, newest, idx)
    # One header for the whole /stories world: the video, title and copy stay put across the
    # category filters — only the grid and the highlighted pill change — so switching a category
    # never swaps the header out.
    S_HEAD = "No one tells our stories better than us"
    S_EYE = "Pasifika Stories"
    S_INTRO = "Pacific music, sport, entertainment and culture — reported, filmed and told by us."
    S_VID = "/assets/home/stories-bg.mp4"
    # Sports hub uses the RLWC Toa Samoa vs Mate Ma'a Tonga clip instead of the shared stories bg
    SPORTS_VID = "/assets/playlists/pmn-plus-toa-samoa-vs-tonga-rlwc-2026-1280.mp4"
    # stories index
    out.append(write("stories/index.html", index_page(
        "Pasifika Stories | PMN+",
        "Pasifika stories — Pacific music, sport, entertainment and culture, from the people who live it. PMN+.",
        SITE + "/stories", S_HEAD, S_EYE, newest, idx, cats_nav=live_cats,
        intro=S_INTRO, og=SITE + "/assets/og/stories.jpg", bg_video=S_VID,
        og_video=SITE + "/assets/og/stories.mp4")))
    # category hubs — identical header, only the grid and the active pill change
    for c in cats:
        cp = [p for p in newest if p.get("category_id") == c["id"]]
        if not cp:
            print(f"  skipped empty category hub: {c['slug']}")
            continue
        out.append(write(f"stories/{c['slug']}/index.html", index_page(
            f"{c['name']} | PMN+ Stories", f"PMN+ {c['name'].lower()} stories.",
            SITE + "/stories/" + c["slug"], S_HEAD, S_EYE, cp, idx, cats_nav=live_cats, on=c["slug"],
            intro=S_INTRO, bg_video=(SPORTS_VID if c["slug"] == "sports" else S_VID),
            og=cards.get("category-" + c["slug"]))))
    # author pages
    for a in authors:
        ap = [p for p in newest if p.get("author_id") == a["id"]]
        if not ap:
            print(f"  skipped empty author hub: {a['slug']}")
            continue
        out.append(write(f"stories/author/{a['slug']}/index.html", index_page(
            f"{a['name']} | PMN+", f"Stories by {a['name']}, {a.get('role') or 'PMN+'}.",
            SITE + "/stories/author/" + a["slug"], a["name"], a.get("role") or "Writer", ap, idx,
            og=cards.get("author-" + a["slug"]))))
    # tag pages
    tags = {}
    for p in newest:
        for t in (p.get("tags") or []):
            bucket = tags.setdefault(slugify(t), {"label": t, "posts": []})["posts"]
            if p not in bucket:
                bucket.append(p)
    for tslug, t in tags.items():
        if tslug in CAT_SLUGS or tslug in ARTIST_TAGS:
            continue
        thin = len(t["posts"]) < MIN_TAG_STORIES
        out.append(write(f"stories/tag/{tslug}/index.html", index_page(
            f"{t['label']} Stories | PMN+", f"PMN+ stories about {t['label']}: Pasifika music, sport and culture.",
            SITE + "/stories/tag/" + tslug, t["label"], "Tagged", t["posts"], idx,
            robots="noindex,follow" if thin else "index,follow")))
    # magazine
    for i in issues:
        out.append(write(f"digital-magazine/{i['slug']}/index.html", magazine_page(i, idx)))
    out.append(write("digital-magazine/index.html", index_page(
        "Digital Magazine | PMN+", "Every issue of the PMN+ digital magazine.",
        SITE + "/digital-magazine", "Digital Magazine", "PMN+", [], idx,
        og=cards.get("digital-magazine")) if not issues else
        magazine_index(issues, idx, cards.get("digital-magazine"))))
    # feeds
    out.append(write("stories/feed.xml", rss(posts, idx)))
    # team hubs
    for _h in TEAM_HUBS:
        out.append(write(_h["slug"] + "/index.html", team_hub_page(_h, idx)))
    # artist hubs
    counts = {}
    for k in ARTISTS:
        tagged, mentioned = artist_posts(k, newest)
        counts[k] = len(tagged) + len(mentioned)
        out.append(write(f"artists/{k}/index.html", artist_page(k, tagged, mentioned, idx)))
    if ARTISTS:
        out.append(write("artists/index.html", artists_index(counts, idx)))
    out.append(write("sitemap-stories.xml", sitemap(posts, issues, live_cats, live_authors, idx)))

    print(f"generated {len(out)} files:")
    for r in out: print("  " + r)
    print("\nNOTE: add  Sitemap: %s/sitemap-stories.xml  to robots.txt (once)." % SITE)

if __name__ == "__main__":
    main()
