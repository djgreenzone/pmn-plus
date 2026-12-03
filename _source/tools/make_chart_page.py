"""Sync /charts SEO from assets/content/music-chart.json (run after every weekly chart edit):
   - JSON-LD (CollectionPage + ItemList of MusicRecording + BreadcrumbList) between <!--chart-ld--> markers
   - prerendered Music stories rail + 3 'More from PMN+' cards (real internal links without JS)
   - plain-HTML copy of the chart inside #cpOne / #cpList so crawlers that skip JS still see the songs
   (the page script replaces both with the interactive version on load)
Usage (repo root or _source):  python3 tools/make_chart_page.py"""
import json, os, re, html, datetime, urllib.parse
R=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..'))
D="https://www.polynesianmusicnetwork.com"
d=json.load(open(R+'/assets/content/music-chart.json',encoding='utf-8'))
T=d['tracks']
try: mod=datetime.datetime.strptime(d.get('week',''),'%B %d, %Y').strftime('%Y-%m-%d')
except Exception: mod=datetime.date.today().isoformat()
def sp(t):
    m=re.search(r'([A-Za-z0-9]{22})',t.get('spotify','') or ''); return 'https://open.spotify.com/track/'+m.group(1) if m else ''
def yt(t):
    m=re.search(r'(?:v=|youtu\.be/|embed/)([A-Za-z0-9_-]{11})',t.get('youtube','') or ''); return 'https://www.youtube.com/watch?v='+m.group(1) if m else ''
items=[]
for t in T:
    rec={"@type":"MusicRecording","name":t['title'],"byArtist":{"@type":"MusicGroup","name":t['artist']},"inPlaylist":{"@type":"MusicPlaylist","name":"PMN+ Hot 10","url":D+"/charts"}}
    u=sp(t) or yt(t)
    if u: rec["sameAs"]=u
    items.append({"@type":"ListItem","position":t['rank'],"item":rec})
ld={"@context":"https://schema.org","@graph":[
 {"@type":"CollectionPage","@id":D+"/charts#page","url":D+"/charts","name":"PMN+ Hot 10 — Top Pasifika Songs This Week",
  "description":"The PMN+ Hot 10: this week's biggest Pasifika songs. Play every track, see who's #1 and read the stories behind the music. Updated weekly.",
  "inLanguage":"en","dateModified":mod,"isPartOf":{"@type":"WebSite","name":"PMN+","url":D+"/"},
  "publisher":{"@type":"Organization","name":"PMN+ (Polynesian Music Network Plus)","url":D+"/","logo":{"@type":"ImageObject","url":D+"/assets/pmn-logo.png"}},
  "primaryImageOfPage":{"@type":"ImageObject","url":D+"/assets/pmn-plus-og-music-culture-tradition-sports.jpg","width":1200,"height":630},
  "mainEntity":{"@id":D+"/charts#list"}},
 {"@type":"ItemList","@id":D+"/charts#list","name":"PMN+ Hot 10","itemListOrder":"https://schema.org/ItemListOrderAscending","numberOfItems":len(T),"itemListElement":items},
 {"@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":1,"name":"PMN+","item":D+"/"},{"@type":"ListItem","position":2,"name":"PMN+ Hot 10","item":D+"/charts"}]}]}
ldhtml='<!--chart-ld--><script type="application/ld+json">'+json.dumps(ld,ensure_ascii=False,separators=(',',':')).replace('</','<\\/')+'</script><!--/chart-ld-->'
e=html.escape
one=T[0]
pre_one='<h2 class="cp-one-song">%s</h2><p class="cp-one-artist">%s</p>'%(e(one['title']),e(one['artist']))
pre_list=''.join('<li><span class="cp-rank">%d</span><span class="cp-info"><span class="cp-song">%s</span><span class="cp-artist">%s</span></span></li>'%(t['rank'],e(t['title']),e(t['artist'])) for t in T[1:])

# ---- prerender the stories rail + 3 "More from PMN+" cards (JS refreshes them on load) ----
SJ=json.load(open(R+'/assets/content/stories.json',encoding='utf-8'))
SJ=sorted([x for x in SJ if x and x.get('s')],key=lambda x:str(x.get('d','')),reverse=True)
def rz(u,w):
    return '/_vercel/image?url=%s&w=%d&q=72'%(urllib.parse.quote(u,safe=''),w) if re.search(r'supabase\.co/storage/v1/object/public/',u or '') else (u or '')
def fdate(d):
    try: return datetime.datetime.fromisoformat(d.replace('Z','+00:00')).strftime('%b %-d, %Y').upper()
    except Exception: return ''
rail=[x for x in SJ if (x.get('c') or '').lower()=='music'][:6]
used={x['s'] for x in rail}
more=[x for x in SJ if x['s'] not in used][:3]
def _meta(slug):
    try: h=open(R+'/stories/%s/index.html'%slug,encoding='utf-8').read()
    except Exception: return '',''
    d=re.search(r'name="description" content="([^"]*)"',h); a=re.search(r'class="ed-byline"><span class="who">([^<]*)<',h)
    return (d.group(1) if d else ''),(a.group(1) if a else 'PMN+')
rail_html=''.join('<a class="ed-scard" href="/stories/%s">%s<div class="meta"><span class="cat">MUSIC</span><span class="t">%s</span><span class="by">%s</span></div></a>'%(e(x['s']),('<img class="thumb" loading="lazy" decoding="async" src="%s" alt="%s">'%(e(rz(x.get('h'),320)),e(x['t']))) if x.get('h') else '<div class="thumb"></div>',e(x['t']),_meta(x['s'])[1]) for x in rail[:5])
def _card(x):
    dek,au=_meta(x['s'])
    img=('<img class="ph" loading="lazy" decoding="async" src="%s" alt="%s" width="640" height="400">'%(e(rz(x.get('h'),640)),e(x['t']))) if x.get('h') else '<div class="ph"></div>'
    return '<a class="ed-card" href="/stories/%s">%s<div class="b"><span class="cat">%s</span><span class="t">%s</span><span class="d">%s</span><span class="by">%s</span></div></a>'%(e(x['s']),img,e((x.get('c') or 'Stories').upper()),e(x['t']),dek,au.upper() if False else au)
more_html=''.join(_card(x) for x in more)
f=R+'/charts/index.html'; c=open(f,encoding='utf-8').read()
c,n=re.subn(r'<!--chart-ld-->.*?<!--/chart-ld-->',lambda m:ldhtml,c,flags=re.S); assert n==1,'chart-ld markers missing'
c,n=re.subn(r'(<article class="cp-one" id="cpOne">).*?(</article>)',lambda m:m.group(1)+pre_one+m.group(2),c,flags=re.S); assert n==1
c,n=re.subn(r'(<ol class="cp-list" id="cpList">).*?(</ol>)',lambda m:m.group(1)+pre_list+m.group(2),c,flags=re.S); assert n==1
c,n=re.subn(r'(<div class="ed-cards" id="cpStories">).*?(</div>)(?=<a class="ed-btn")',lambda m:m.group(1)+rail_html+m.group(2),c,count=1,flags=re.S); assert n==1
c,n=re.subn(r'(<div class="grid3" id="cpMore">).*?(</div></div><!--/cpMore-->)',lambda m:m.group(1)+more_html+m.group(2),c,count=1,flags=re.S); assert n==1
open(f,'w',encoding='utf-8').write(c); print('charts page synced:',len(T),'tracks, modified',mod)
