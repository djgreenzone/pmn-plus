# One header for the whole site (homepage + every shop view). Run by make_shop.py.
# - writes the header markup into each shop view and into the homepage (between the <header id="nav"> tags)
# - copies pmn-nav.css / pmn-nav.js to /assets
import os, re, shutil, hashlib
NAVDIR=os.path.dirname(os.path.abspath(__file__))

# Cache busting. vercel.json caches pmn-nav.css/js for an hour with stale-while-revalidate=86400,
# so after a deploy a returning visitor can be served yesterday's CSS for a full day — which is
# what made the Cover Stories menu look broken until a hard refresh. The filenames can't change
# (they're referenced from hand-edited pages too), so we stamp a content hash on the query string:
# the browser treats ?v=<hash> as a different URL, while vercel.json still matches on the path.
def asset_hash(name):
    try:
        return hashlib.sha1(open(os.path.join(NAVDIR,name),'rb').read()).hexdigest()[:8]
    except Exception:
        return ""

def stamp(html):
    """Point every nav-asset reference at the current content hash, replacing any older stamp."""
    for name in ('pmn-nav.css','pmn-nav.js'):
        h=asset_hash(name)
        if not h: continue
        html=re.sub(r'/assets/'+re.escape(name)+r'(\?v=[0-9a-f]+)?',
                    '/assets/'+name+'?v='+h, html)
    return html
SV=lambda d:f'<svg viewBox="0 0 24 24" aria-hidden="true">{d}</svg>'
I_MENU=SV('<path d="M4 7h16M4 12h16M4 17h16"/>')
I_SEARCH=SV('<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>')
I_USER=SV('<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>')
I_BAG=SV('<path d="M5 8h14l-1 12H6L5 8z"/><path d="M9 8V6a3 3 0 0 1 6 0v2"/>')
I_BACK='<svg viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg>'
YOUTUBE="https://www.youtube.com/@polynesianmusicnetwork"
_DDCX='<svg class="pn-dd-cx" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>'
_BKCX='<svg class="pn-bk-cx" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>'
# Content mega-menus (same mechanism as Cover Stories). All targets are live pages (categories + tag hubs).
CONTENT_DD=[
  ("Music","/stories/music","View all music",[("Artists","/stories/tag/pasifika-artists"),("Island Reggae","/stories/tag/island-reggae"),("Hip-Hop","/stories/tag/hip-hop"),("R&amp;B","/stories/tag/r-b"),("Samoan Music","/stories/tag/samoan-music"),("Tongan Music","/stories/tag/tongan-music"),("Playlists","/stories/tag/playlist")]),
  ("Sports","/stories/sports","View all sports",[("Toa Samoa","/toa-samoa"),("Mate Ma'a Tonga","/mate-maa-tonga"),("NFL","/stories/tag/nfl"),("College Football","/stories/tag/college-football"),("Boxing","/stories/tag/boxing"),("All Athletes","/stories/tag/pasifika-athletes")]),
  ("Culture","/stories/culture","View all culture",[("Moana 2","/stories/tag/moana-2"),("Samoan Culture","/stories/tag/samoan-culture"),("Language","/stories/tag/samoan-language"),("Faith","/stories/tag/faith"),("Community","/stories/community")]),
  ("Events","/stories/tag/holo-holo","View all events",[("Holo Holo","/stories/tag/holo-holo"),("Pacific Championships","/stories/tag/pacific-championships"),("NRL Vegas","/stories/tag/las-vegas")]),
]
SHOP_CATS=[("PMN+","/"),("Shop All","/shop"),("Mens","/shop/mens"),("Womens","/shop/womens"),("Toa Samoa","/shop/toa-samoa"),("Mate Ma'a Tonga","/shop/mate-maa-tonga"),("PMN+ Apparel","/shop/pmn-plus")]
def _content_dd(label,all_href,all_label,items):
    return ('<div class="pn-dd" data-pn-mag>'
            f'<a class="pn-dd-t" href="{all_href}">{label}{_DDCX}</a>'
            '<div class="pn-dd-menu"><div class="pn-dd-scrim"></div>'
            '<div class="pn-dd-inner pn-dd-cinner" role="menu">'
            f'<a class="pn-dd-all" href="{all_href}" role="menuitem">{all_label} →</a>'
            +('<a class="pn-dd-all" href="/polynesian-music" role="menuitem">Polynesian music guide →</a><a class="pn-dd-all" href="/island-reggae" role="menuitem">Island reggae guide →</a><a class="pn-dd-all" href="/tongan-music" role="menuitem">Tongan music guide →</a><a class="pn-dd-all" href="/artists" role="menuitem">Artist Hub →</a>' if label=="Music" else '')
            +('<a class="pn-dd-all" href="/rugby-league" role="menuitem">Pasifika rugby league guide →</a>' if label=="Sports" else '')
            +f'<div class="pn-dd-tiles" data-dd="{label.lower()}"></div></div></div></div>')
CHARTS_TILES=[("People’s Choice Awards 2026","Vote now","/awards","/assets/nav/charts-awards-2026.jpg","PMN+ People’s Choice Awards 2026: nominate and vote for Song and Music Video of the Year"),
              ("Top 10 Pasifika Songs This Week","Weekly chart","/charts","/assets/nav/charts-top10-music.jpg","PMN+ Hot 10: the week\u2019s top 10 Pasifika songs"),
              ("Top 10 Pasifika Music Videos","Music videos","/top-10-music-videos","/assets/nav/charts-top10-videos.jpg","PMN+ Top 10 Music Videos")]
def _charts_dd():
    """Charts dropdown: two static graphic tiles (same tile markup/CSS as the Music/Sports/Culture/Events dropdowns)."""
    tiles=''.join(f'<a href="{h}" role="menuitem"><img loading="lazy" src="{img}" alt="{alt}"><b>{t}</b><small>{sm}</small></a>' for t,sm,h,img,alt in CHARTS_TILES)
    return ('<div class="pn-dd" data-pn-mag>'
            f'<a class="pn-dd-t" href="/charts">Charts{_DDCX}</a>'
            '<div class="pn-dd-menu"><div class="pn-dd-scrim"></div>'
            '<div class="pn-dd-inner pn-dd-cinner" role="menu">'
            '<a class="pn-dd-all" href="/charts" role="menuitem">View all charts \u2192</a>'
            f'<div class="pn-dd-tiles" data-dd="charts">{tiles}</div></div></div></div>')
def header(back_id=None,back_label="Back",bag="button",extra="",shop=False):
    back=f'<button type="button" class="pn-ic icon-btn" id="{back_id}" aria-label="{back_label}">{I_BACK}</button>' if back_id else ''
    bagel=(f'<button type="button" class="pn-ic icon-btn bag" aria-label="Bag">{I_BAG}<span class="bag-count" hidden></span></button>' if bag=="button"
           else f'<a class="pn-ic bag" href="/shop#bag" aria-label="Bag">{I_BAG}<span class="bag-count" id="bagN" hidden></span></a>')
    logo=(f'<a class="pn-logo pn-logo-shop" href="/shop" aria-label="PMN+ Shop home"><img class="logo" src="/shop/brand/pmn-plus-shop-logo-white.svg" alt="PMN+ Shop" width="84" height="52"></a>' if shop else
       f'<a class="pn-logo" href="/" aria-label="PMN+ home"><img class="logo" src="/shop/brand/pmn-plus-logo-white.svg" alt="PMN+ Polynesian Music Network Plus" width="48" height="52"></a>')
    mag=('<div class="pn-dd" data-pn-mag>'
         '<a class="pn-dd-t" href="/digital-magazine">Cover Stories'
         '<svg class="pn-dd-cx" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg></a>'
         '<div class="pn-dd-menu"><div class="pn-dd-scrim"></div>'
         '<div class="pn-dd-inner" role="menu">'
         '<a class="pn-dd-all" href="/digital-magazine" role="menuitem">View all cover stories →</a>'
         '<div class="pn-dd-covers"></div></div></div></div>')
    # Two-menu nav: content bar (editorial) <-> shop bar (merch), switched by the Shop / back controls.
    content_cats=('<button type="button" class="pn-shopmode-on">Shop</button>'
          '<a href="/stories">Stories</a>'+_charts_dd()+mag
          +''.join(_content_dd(*d) for d in CONTENT_DD)
          +f'<a href="{YOUTUBE}" target="_blank" rel="noopener">Watch</a>')
    shop_cats=(''.join(f'<a href="{h}">{t}</a>' for t,h in SHOP_CATS))
# Offer bar is in the HTML so it takes its space before any script runs (it used to be added by pmn-nav.js and pushed
    # the whole page down ~45px: the shop's biggest layout shift). pmn-nav.js fills in config text and click tracking.
    OFFER='<a class="pn-offer" href="/shop#tee" title="Free shipping to the contiguous US, no minimum (excludes HI, AK, territories and APO). Buy 3 tees, get 1 free: the free tee is any black, red or royal blue standard tee in L–2XL (not oversized), max 2 free per order. Can&#39;t be combined with discount codes."><b>Free US shipping<i class="pn-tx2"> · Buy 3 tees, get 1 free</i></b><span aria-hidden="true">·</span><em class="pn-ap">Pay in 4 with <img class="pn-ap-logo" src="/shop/brand/afterpay-badge-light.svg" alt="Afterpay" width="98" height="24"></em><span class="pn-ap-dot" aria-hidden="true">·</span><u>Shop tees</u></a>'
    return (f'<div class="pn">{OFFER}<div class="pn-row">'
      f'<div class="pn-l">{back}<button type="button" class="pn-ic pn-menu" aria-label="Open menu" aria-expanded="false" aria-controls="pnDrawer">{I_MENU}</button></div>'
      f'{logo}'
      f'<div class="pn-r"><form class="pn-search" role="search" action="/shop"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>'
      f'<input type="search" name="q" placeholder="Search tees, hats, teams…" aria-label="Search the shop" autocomplete="off" role="combobox" aria-expanded="false" aria-autocomplete="list"><div class="pn-res" role="listbox" hidden></div></form>'
      f'<button type="button" class="pn-ic pn-sbtn" aria-label="Search">{I_SEARCH}</button>'
      f'<a class="pn-ic pn-acct" href="/account" aria-label="Your PMN+ account" hidden>{I_USER}</a>{bagel}</div></div>'  # shown when PMN_CONFIG.accountsLive
      f'<nav class="pn-cats" aria-label="Sections"><span class="pn-cg pn-cg-content">{content_cats}</span><span class="pn-cg pn-cg-shop">{shop_cats}</span></nav>{extra}</div>')

def build_shop(s):
    """replace the four shop view headers"""
    views=[(None,"Back",'<button type="button" id="heroShop" hidden>Shop</button>'),("pdpBack","Back to the drop",""),("collBack","Back to the drop",""),("pageBack","Back","")]
    out=[];pos=0;n=0
    for m in re.finditer(r'<header class="bar( reveal)?">(.*?)</header>',s,re.S):
        inner=m.group(2)
        bid=re.search(r'id="(pdpBack|collBack|pageBack)"',inner)
        v=next(v for v in views if v[0]==(bid.group(1) if bid else None))
        out.append(s[pos:m.start()]+f'<header class="bar pn-bar{m.group(1) or ""}">'+header(v[0],v[1],"button",v[2],shop=True)+'</header>');pos=m.end();n+=1
    assert n==4,n
    s=''.join(out)+s[pos:]
    i=s.index('<style>');s=s[:i]+'<link rel="stylesheet" href="/assets/pmn-nav.css">\n'+s[i:]
    a='<script>\n/* ---------- Product data';assert s.count(a)==1
    s=s.replace(a,'<script src="/assets/pmn-config.js"></script>\n<script src="/assets/pmn-nav.js"></script>\n'+a)
    # Do NOT stamp the shop views. make_shop.py's seo_routes step matches the bare
    # "/assets/pmn-nav.js" script tag by exact string to add defer and build the router; a ?v= hash
    # here makes that assert fail and leaves the shop SPA unoptimised (app inlined, no router).
    # The shop keeps its existing cache behaviour; home, static and story pages still get stamped.
    return s

def build_home(path):
    h=open(path).read()
    i=h.index('<header class="nav');j=h.index('</header>',i)+9
    h=h[:i]+'<header class="nav pn-bar" id="nav">'+header(bag="link")+'</header>'+h[j:]
    if '/assets/pmn-nav.css' not in h: h=h.replace('</head>','<link rel="stylesheet" href="/assets/pmn-nav.css">\n</head>',1)
    if '/assets/pmn-nav.js' not in h: h=h.replace('</body>','<script src="/assets/pmn-nav.js"></script>\n</body>',1)
    if '/assets/pmn-config.js' not in h: h=h.replace('<script src="/assets/pmn-nav.js"></script>','<script src="/assets/pmn-config.js"></script>\n<script src="/assets/pmn-nav.js"></script>',1)
    # old homepage header styles (superseded by pmn-nav.css)
    h=re.sub(r'\n(?:\.nav \.mark|\.nav nav|\.nav \.bag|@media \(min-width:900px\)\{\.nav nav)[^\n]*','',h)
    h=h.replace('.nav{position:fixed;inset:0 0 auto;z-index:20;display:flex;align-items:center;justify-content:space-between;padding:.85rem clamp(1rem,5vw,2.5rem);background:linear-gradient(180deg,rgba(0,0,0,.75),rgba(0,0,0,0));transition:background .25s}','.nav{position:fixed;inset:0 0 auto;z-index:20}')
    h=h.replace('<section class="ig" id="reels" aria-labelledby="igH">','<section class="ig" aria-labelledby="igH">')
    open(path,'w').write(stamp(h))

# Every hand-edited page that carries the shared header. These were drifting: only rlwc-playlists
# was listed, so /about, /contact, the legal pages and 404 still had the pre-October nav — no Stories,
# no Cover Stories, no Watch. They all use the same <header class="nav"> and already link the assets.
# sms-terms is deliberately absent: it has no shared header at all.
STATIC_PAGES=('rlwc-playlists/index.html','polynesian-music/index.html','about/index.html','shipping/index.html','returns/index.html',
              'contact/index.html','terms/index.html','privacy-policy/index.html','404.html','charts/index.html','top-10-music-videos/index.html',
              'awards/terms/index.html','island-reggae/index.html','rugby-league/index.html','tongan-music/index.html')
def build_static(path):
    """standalone hand-edited pages that carry the shared header: replace their <header id="nav"> with the current one"""
    h=open(path,encoding='utf-8').read()
    i=h.index('<header class="nav');j=h.index('</header>',i)+9
    h=h[:i]+'<header class="nav pn-bar" id="nav">'+header(bag="link")+'</header>'+h[j:]
    open(path,'w',encoding='utf-8').write(stamp(h))

def copy_assets(root):
    os.makedirs(os.path.join(root,'assets'),exist_ok=True)
    for f in ('pmn-nav.css','pmn-nav.js'): shutil.copyfile(os.path.join(NAVDIR,f),os.path.join(root,'assets',f))
    # Content/editorial assets (shop-this-story module for /stories posts)
    cdir=os.path.join(os.path.dirname(NAVDIR),'content')
    if os.path.isdir(cdir):
        os.makedirs(os.path.join(root,'assets','content'),exist_ok=True)
        for f in ('shop-this-story.js','shop-this-story.css'):
            sp=os.path.join(cdir,f)
            if os.path.exists(sp): shutil.copyfile(sp,os.path.join(root,'assets','content',f))
