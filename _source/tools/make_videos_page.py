#!/usr/bin/env python3
"""Build /top-10-music-videos and the homepage 'PMN+ Top 10 Music Videos' block from
assets/content/music-videos.json. Run after every weekly edit of that file:
    python3 _source/tools/make_videos_page.py
Header/footer/CSS base are borrowed from charts/index.html so the two pages stay in step."""
import json, re, os, html, urllib.parse, datetime
R=os.path.abspath(os.path.join(os.path.dirname(__file__),'..','..'))
e=lambda s:html.escape(str(s or ''),quote=True)
D='https://www.polynesianmusicnetwork.com'
J=json.load(open(R+'/assets/content/music-videos.json',encoding='utf-8')); V=J['videos']
YEAR=J.get('year',2026)

# ---------- shared CSS / markup ----------
MV_CSS='''/*mv-css*/
.mv-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:clamp(1rem,2.6vw,2.2rem);align-items:start}
.mv-col{min-width:0}
.mv-list{list-style:none;margin:0;padding:0}
.mv-row{display:grid;grid-template-columns:2rem 120px minmax(0,1fr);gap:.85rem;align-items:center;width:100%;padding:.5rem .55rem;border:0;border-radius:12px;background:none;color:#fff;font:inherit;text-align:left;cursor:pointer;transition:background .2s}
.mv-row:hover{background:rgba(255,255,255,.06)}
.mv-row.on{background:rgba(255,255,255,.11)}
.mv-n{font-family:var(--display,'Bebas Neue',sans-serif);font-size:1.55rem;line-height:1;color:#8A8A8E;text-align:center}
.mv-row.on .mv-n{color:#22c5c5}
.mv-th{position:relative;aspect-ratio:16/9;border-radius:8px;overflow:hidden;background:#111}
.mv-th img{width:100%;height:100%;object-fit:cover;display:block}
.mv-row.on .mv-th{box-shadow:0 0 0 2px #22c5c5}
.mv-tx{min-width:0}
.mv-t{display:block;font-weight:600;font-size:1rem;line-height:1.25;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.mv-row.on .mv-t{color:#22c5c5}
.mv-a{display:block;color:#8A8A8E;font-size:.86rem;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin-top:.1rem}
.mv-tag{display:inline-block;margin-left:.45rem;font-family:var(--display,'Bebas Neue',sans-serif);letter-spacing:.08em;font-size:.72rem;color:#042c2b;background:#22c5c5;border-radius:999px;padding:.05em .6em;vertical-align:.1em}
.mv-player{position:sticky;top:5.2rem;min-width:0;max-height:calc(100vh - 6rem);overflow-y:auto;scrollbar-width:none}.mv-player::-webkit-scrollbar{display:none}
.mv-frame{position:relative;aspect-ratio:16/9;border-radius:16px;overflow:hidden;background:#000;box-shadow:0 18px 50px rgba(0,0,0,.55)}
.mv-frame iframe,.mv-poster{position:absolute;inset:0;width:100%;height:100%;border:0}
.mv-poster{padding:0;background:#000;cursor:pointer}
.mv-layer{position:absolute;inset:0}.mv-ytwrap{position:absolute;inset:0;opacity:0;pointer-events:none}.mv-ytwrap.on{opacity:1;pointer-events:auto;z-index:2}.mv-ytwrap iframe{position:absolute;inset:0;width:100%;height:100%;border:0}
.mv-poster img{width:100%;height:100%;object-fit:cover;display:block;opacity:.92}
.mv-bigplay{position:absolute;left:50%;top:50%;width:68px;height:68px;margin:-34px 0 0 -34px;border-radius:50%;background:#22c5c5;display:flex;align-items:center;justify-content:center;box-shadow:0 8px 30px rgba(0,0,0,.5);transition:transform .2s}
.mv-poster:hover .mv-bigplay{transform:scale(1.08)}
.mv-bigplay svg{width:26px;height:26px;fill:#042c2b;margin-left:3px}
.mv-now{padding:1rem .15rem 0}
.mv-now h3{font-family:var(--display,'Bebas Neue',sans-serif);font-weight:400;text-transform:uppercase;letter-spacing:.02em;font-size:clamp(1.7rem,3vw,2.3rem);line-height:1;margin:0}
.mv-now p{color:#8A8A8E;margin:.3rem 0 0;font-size:1rem}
.mv-more{display:inline-flex;align-items:center;gap:.5rem;margin:1rem 0 0 .55rem;background:#fff;color:#000;font-family:var(--display,'Bebas Neue',sans-serif);letter-spacing:.06em;text-transform:uppercase;font-size:1rem;border-radius:999px;padding:.6rem 1.5rem;text-decoration:none}
.mv-more:hover{background:#22c5c5}
@media(max-width:900px){.mv-grid{grid-template-columns:minmax(0,1fr)}.mv-player{position:static;order:-1;max-height:none;overflow:visible}.mv-st{flex-basis:min(82%,340px)}.mv-row{grid-template-columns:1.6rem 104px minmax(0,1fr);gap:.7rem}}
/*mvblk*/.mv-blocked{cursor:default}.mv-blocked img{opacity:.35}.mv-blk{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:.9rem;padding:1rem;text-align:center}.mv-blk p{margin:0;font-size:1rem;color:#fff;max-width:26ch}.mv-yt{display:inline-flex;background:#fff;color:#000;font-family:var(--display,'Bebas Neue',sans-serif);letter-spacing:.06em;text-transform:uppercase;font-size:1rem;border-radius:999px;padding:.6rem 1.5rem;text-decoration:none}.mv-yt:hover{background:#22c5c5}/*/mvblk*/
/*mvfeat*/.mv-feat{margin-top:1.3rem;padding-top:1.1rem;border-top:1px solid #242426}.mv-feat[hidden]{display:none}.mv-feat-top{display:flex;align-items:center;justify-content:space-between;gap:1rem;margin:0 0 .7rem}.mv-feat-h{font-family:var(--display,'Bebas Neue',sans-serif);font-weight:400;letter-spacing:.06em;text-transform:uppercase;font-size:1.15rem;color:#fff;margin:0}.mv-car-nav{display:flex;gap:.4rem}.mv-car-nav[hidden]{display:none}.mv-car-b{width:2rem;height:2rem;border-radius:50%;border:1px solid #36373d;background:rgba(255,255,255,.06);color:#fff;font-size:1.2rem;line-height:1;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0 0 .12rem}.mv-car-b:hover:not(:disabled){border-color:#22c5c5;color:#22c5c5}.mv-car-b:disabled{opacity:.3;cursor:default}.mv-feat-l{display:flex;gap:.6rem;overflow-x:auto;overflow-y:hidden;scroll-snap-type:x mandatory;scrollbar-width:none;-webkit-overflow-scrolling:touch;overscroll-behavior-x:contain}.mv-feat-l::-webkit-scrollbar{display:none}.mv-st{flex:0 0 clamp(250px,48%,430px);scroll-snap-align:start;display:grid;grid-template-columns:76px minmax(0,1fr);gap:.8rem;align-items:center;text-decoration:none;color:#fff;background:#0d0e12;border:1px solid #242426;border-radius:14px;overflow:hidden;transition:border-color .2s,transform .2s}.mv-st:hover{border-color:#36373d;transform:translateY(-1px)}.mv-st-i{display:block;aspect-ratio:1/1;background:#111}.mv-st-i img{width:100%;height:100%;object-fit:cover;display:block}.mv-st-b{display:block;padding:.5rem .8rem .5rem 0;min-width:0}.mv-st-k{display:block;font-family:var(--display,'Bebas Neue',sans-serif);letter-spacing:.1em;font-size:.78rem;color:#22c5c5}.mv-st-t{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-weight:600;font-size:.95rem;line-height:1.25}.mv-next{display:flex;align-items:center;gap:.8rem;width:100%;margin-top:.9rem;padding:.8rem 1rem;background:rgba(255,255,255,.06);border:1px solid #242426;border-radius:14px;color:#fff;font:inherit;text-align:left;cursor:pointer}.mv-next[hidden]{display:none}.mv-next:hover{border-color:#22c5c5}.mv-next-k{font-family:var(--display,'Bebas Neue',sans-serif);letter-spacing:.1em;color:#22c5c5;font-size:.95rem;flex:none}.mv-next-t{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#b9b9be;font-size:.92rem}/*/mvfeat*/
/*/mv-css*/'''

MV_JS='''(function(){var root=document.getElementById('mvRoot');if(!root)return;
var rows=[].slice.call(root.querySelectorAll('.mv-row')),frame=document.getElementById('mvLayer'),yw=document.getElementById('mvYTw'),T=document.getElementById('mvTitle'),A=document.getElementById('mvArtist'),cur=0;
var PL='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>';
function poster(r){return '<button type="button" class="mv-poster" aria-label="Play '+r.dataset.t.replace(/"/g,'&quot;')+'"><img src="https://i.ytimg.com/vi/'+r.dataset.yt+'/hqdefault.jpg" alt="" width="480" height="360"><span class="mv-bigplay">'+PL+'</span></button>';}
var yt=null,ytReady=false,ytLoading=false;
function ifr(r){return '<iframe src="https://www.youtube.com/embed/'+r.dataset.yt+'?autoplay=1&rel=0&playsinline=1" title="'+r.dataset.t.replace(/"/g,'&quot;')+' \u2014 '+r.dataset.a.replace(/"/g,'&quot;')+'" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe>';}
function ytOff(){yw.classList.remove('on');if(ytReady){try{yt.stopVideo();}catch(_){}}}
function ytInit(){if(yt||!window.YT||!YT.Player)return;yt=new YT.Player('mvYT',{width:'100%',height:'100%',videoId:rows[0].dataset.yt,playerVars:{rel:0,playsinline:1,modestbranding:1},events:{onReady:function(){ytReady=true;},onError:function(){var r=rows[cur];ytOff();frame.innerHTML='<div class="mv-poster mv-blocked"><img src="https://i.ytimg.com/vi/'+r.dataset.yt+'/hqdefault.jpg" alt="" width="480" height="360"><div class="mv-blk"><p>This video can&#39;t be played on other websites.</p><a class="mv-yt" href="https://www.youtube.com/watch?v='+r.dataset.yt+'" target="_blank" rel="noopener">Watch on YouTube &#8599;</a></div></div>';}}});}
function ytLoad(){if(ytLoading)return;ytLoading=true;if(window.YT&&YT.Player){ytInit();return;}var pv=window.onYouTubeIframeAPIReady;window.onYouTubeIframeAPIReady=function(){if(pv)try{pv();}catch(_){}ytInit();};var s=document.createElement('script');s.src='https://www.youtube.com/iframe_api';s.async=true;document.head.appendChild(s);}
['pointerdown','touchstart','mouseover'].forEach(function(t){root.addEventListener(t,ytLoad,{once:true,passive:true});});
addEventListener('load',function(){setTimeout(ytLoad,2500);});
function sel(i,play){var r=rows[i];if(!r)return;rows.forEach(function(x){x.classList.remove('on');x.removeAttribute('aria-current');});r.classList.add('on');r.setAttribute('aria-current','true');cur=i;T.textContent=r.dataset.t;A.textContent=r.dataset.a;[].forEach.call(root.querySelectorAll('.mv-feat'),function(f){f.hidden=(+f.dataset.i!==i);if(!f.hidden){var tr=f.querySelector('.mv-feat-l');if(tr)tr.scrollLeft=0;}});carAll();var nx=rows[i+1],NT=document.getElementById('mvNextT'),NB=document.getElementById('mvNext');if(NB){NB.hidden=!nx;if(nx)NT.textContent=nx.dataset.t+' — '+nx.dataset.a;}
if(play&&r.dataset.embed==='0'){ytOff();frame.innerHTML='<div class="mv-poster mv-blocked"><img src="https://i.ytimg.com/vi/'+r.dataset.yt+'/hqdefault.jpg" alt="" width="480" height="360"><div class="mv-blk"><p>This video can&#39;t be played on other websites.</p><a class="mv-yt" href="https://www.youtube.com/watch?v='+r.dataset.yt+'" target="_blank" rel="noopener">Watch on YouTube &#8599;</a></div></div>';}
else if(play&&ytReady){yw.classList.add('on');frame.innerHTML='';try{yt.loadVideoById(r.dataset.yt);yt.playVideo();}catch(_){ytReady=false;yw.classList.remove('on');frame.innerHTML=ifr(r);}
 if(innerWidth<=900){var y0=frame.getBoundingClientRect().top+pageYOffset-80;scrollTo({top:y0,behavior:'smooth'});}}
else if(play){ytOff();frame.innerHTML=ifr(r);
 if(innerWidth<=900){var y=frame.getBoundingClientRect().top+pageYOffset-80;scrollTo({top:y,behavior:'smooth'});}}
else if(false){frame.innerHTML='<iframe src="https://www.youtube.com/embed/'+r.dataset.yt+'?autoplay=1&rel=0&playsinline=1" title="'+r.dataset.t.replace(/"/g,'&quot;')+' — '+r.dataset.a.replace(/"/g,'&quot;')+'" allow="autoplay; encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe>';
 if(innerWidth<=900){var y=frame.getBoundingClientRect().top+pageYOffset-80;scrollTo({top:y,behavior:'smooth'});}}
else{ytOff();frame.innerHTML=poster(r);}}
function car(f){var t=f.querySelector('.mv-feat-l'),n=f.querySelector('.mv-car-nav'),b=n.querySelectorAll('.mv-car-b');if(!t)return;var more=t.scrollWidth>t.clientWidth+4;n.hidden=!more;b[0].disabled=t.scrollLeft<4;b[1].disabled=t.scrollLeft+t.clientWidth>=t.scrollWidth-4;}
function carAll(){[].forEach.call(root.querySelectorAll('.mv-feat'),function(f){if(!f.hidden)car(f);});}
[].forEach.call(root.querySelectorAll('.mv-feat-l'),function(t){t.addEventListener('scroll',function(){car(t.parentNode);},{passive:true});});
addEventListener('resize',carAll);setTimeout(carAll,0);
root.addEventListener('click',function(ev){var cb=ev.target.closest('.mv-car-b');if(cb){var t=cb.closest('.mv-feat').querySelector('.mv-feat-l');t.scrollBy({left:(+cb.dataset.d)*(t.firstElementChild.offsetWidth+10),behavior:'smooth'});return;}var b=ev.target.closest('.mv-row');if(b){sel(rows.indexOf(b),true);return;}
 if(ev.target.closest('.mv-poster')){sel(cur,true);return;}
 if(ev.target.closest('#mvNext')&&rows[cur+1])sel(cur+1,true);});
sel(0,false);
})();'''

def rows_html(items):
    out=[]
    for x in items:
        tag='<span class="mv-tag">VISUALISER</span>' if x.get('note','').lower().startswith('visual') else ''
        out.append('<li><button type="button" class="mv-row%s" data-yt="%s" data-t="%s" data-a="%s"%s><span class="mv-n">%d</span><span class="mv-th"><img src="https://i.ytimg.com/vi/%s/mqdefault.jpg" alt="" loading="%s" width="320" height="180"></span><span class="mv-tx"><span class="mv-t">%s%s</span><span class="mv-a">%s</span></span></button></li>'
          %(' on' if x['rank']==1 else '',e(x['yt']),e(x['title']),e(x['artist']),' data-embed="0"' if x.get('embed') is False else '',x['rank'],e(x['yt']),'eager' if x['rank']<=3 else 'lazy',e(x['title']),tag,e(x['artist'])))
    return ''.join(out)

def player_html(first,items=None):
    items=items or [first]
    return ('<aside class="mv-player" aria-label="Video player"><div class="mv-frame" id="mvFrame"><div class="mv-layer" id="mvLayer"><button type="button" class="mv-poster" aria-label="Play %s"><img src="https://i.ytimg.com/vi/%s/hqdefault.jpg" alt="" width="480" height="360"><span class="mv-bigplay"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg></span></button></div><div class="mv-ytwrap" id="mvYTw"><div id="mvYT"></div></div></div>'
            '<div class="mv-now"><h3 id="mvTitle">%s</h3><p id="mvArtist">%s</p></div><div id="mvFeatBox">%s</div><button type="button" class="mv-next" id="mvNext"><span class="mv-next-k">UP NEXT</span><span class="mv-next-t" id="mvNextT"></span></button></aside>')%(e(first['title']),e(first['yt']),e(first['title']),e(first['artist']),feat_html(items))


# ---------- per-video "Featured on PMN+" (real stories that mention the artist) ----------
import glob
SJ_ALL=[];_IDX={}
for _f in glob.glob(R+'/stories/*/index.html'):
    _slug=os.path.basename(os.path.dirname(_f))
    try: _t=open(_f,encoding='utf-8').read()
    except Exception: continue
    def _m(p):
        m=re.search(p,_t); return html.unescape(m.group(1)) if m else ''
    _title=re.sub(r'\s*[|—-]\s*PMN\+.*$','',_m(r'<meta property="og:title" content="([^"]*)"'))
    _img=_m(r'<meta property="og:image" content="([^"]*)"'); _cat=_m(r'<meta property="article:section" content="([^"]*)"'); _pub=_m(r'<meta property="article:published_time" content="([^"]*)"')
    if not _title or not _pub: continue
    _d=_m(r'name="description" content="([^"]*)"'); _tags=re.findall(r'class="ed-tag"[^>]*>([^<]*)<',_t)
    SJ_ALL.append({'s':_slug,'t':_title,'h':_img,'c':_cat,'d':_pub})
    _IDX[_slug]=html.unescape(' '.join([_title,_d,' '.join(_tags)])).lower()
SJ_ALL.sort(key=lambda x:str(x['d']),reverse=True)
def _rz(u,w): return '/_vercel/image?url=%s&w=%d&q=72'%(urllib.parse.quote(u,safe=''),w) if re.search(r'supabase\.co/storage/v1/object/public/',u or '') else (u or '')
def _names(x):
    if x.get('match'): return x['match']
    return [n.strip() for n in re.split(r',|&| x | ft\.? | and ',x['artist']) if len(n.strip())>=3]
def feat_for(x):
    ns=[n.lower() for n in _names(x)]; sc=[]
    for st in SJ_ALL:
        t=_IDX.get(st['s'],'')
        n=sum(1 for q in ns if re.search(r'(?<![a-z0-9])'+re.escape(q)+r'(?![a-z0-9])',t))
        if n: sc.append((n,str(st.get('d','')),st))
    sc.sort(key=lambda z:(z[0],z[1]),reverse=True)
    return [z[2] for z in sc[:3]]
def _stcard(st):
    img='<img src="%s" alt="" loading="lazy" width="168" height="168">'%e(_rz(st.get('h'),320)) if st.get('h') else ''
    return '<a class="mv-st" href="/stories/%s"><span class="mv-st-i">%s</span><span class="mv-st-b"><span class="mv-st-k">%s</span><span class="mv-st-t">%s</span></span></a>'%(e(st['s']),img,e((st.get('c') or 'Stories').upper()),e(st['t']))
_FALL=[z for z in SJ_ALL if (z.get('c') or '').lower()=='music'][:3]
def feat_html(items):
    out=[]
    for i,x in enumerate(items):
        hit=feat_for(x); head='Featured on PMN+' if hit else 'More PMN+ music stories'
        out.append('<div class="mv-feat" data-i="%d"%s><div class="mv-feat-top"><h4 class="mv-feat-h">%s</h4><span class="mv-car-nav" hidden><button type="button" class="mv-car-b" data-d="-1" aria-label="Previous stories">&#8249;</button><button type="button" class="mv-car-b" data-d="1" aria-label="Next stories">&#8250;</button></span></div><div class="mv-feat-l">%s</div></div>'%(i,'' if i==0 else ' hidden',head,''.join(_stcard(z) for z in (hit or _FALL))))
    return ''.join(out)

# ---------- homepage block ----------
home_block=('<!--mv-home--><div class="chartbar mvbar"><div class="chartbar-top"><h2 class="chartbar-h">PMN+ Top 10 Music Videos <small>PASIFIKA ARTISTS</small></h2><a class="chartbar-link" href="/top-10-music-videos">More →</a></div>'
 '<div class="mv-grid" id="mvRoot"><div class="mv-col"><ol class="mv-list" aria-label="PMN+ Top 10 Music Videos">'+rows_html(V[:6])+'</ol><a class="mv-more" href="/top-10-music-videos">More videos →</a></div>'
 +player_html(V[0],V[:6])+'</div><script>'+MV_JS+'</script></div><!--/mv-home-->')
hp=R+'/index.html'; h=open(hp,encoding='utf-8').read()
if '<!--mv-home-->' in h:
    h,n=re.subn(r'<!--mv-home-->.*?<!--/mv-home-->',lambda m:home_block,h,flags=re.S); assert n==1
else:
    h,n=re.subn(r'(<div class="cs-dock" id="csDock"[^\n]*\n    </div>\n)',lambda m:m.group(1)+'    '+home_block+'\n',h,count=1); assert n==1,'home anchor'
if '/*mv-css*/' in h:
    h,n=re.subn(r'/\*mv-css\*/.*?/\*/mv-css\*/',lambda m:MV_CSS,h,flags=re.S); assert n==1
else:
    assert '.chartbar{margin' in h; h=h.replace('.chartbar{margin',MV_CSS+'\n.chartbar{margin',1)
open(hp,'w',encoding='utf-8').write(h)

# ---------- full page ----------
ch=open(R+'/charts/index.html',encoding='utf-8').read()
css=ch[ch.index('<style>')+7:ch.index('</style>')]
header=re.search(r'<header class="nav pn-bar".*?</header>',ch,re.S).group(0)
footer=re.search(r'<footer class="foot">.*?</footer>',ch,re.S).group(0)
SJ=json.load(open(R+'/assets/content/stories.json',encoding='utf-8'))
SJ=sorted([x for x in SJ if x and x.get('s')],key=lambda x:str(x.get('d','')),reverse=True)
def rz(u,w): return '/_vercel/image?url=%s&w=%d&q=72'%(urllib.parse.quote(u,safe=''),w) if re.search(r'supabase\.co/storage/v1/object/public/',u or '') else (u or '')
def meta(slug):
    try: t=open(R+'/stories/%s/index.html'%slug,encoding='utf-8').read()
    except Exception: return '',''
    d=re.search(r'name="description" content="([^"]*)"',t); a=re.search(r'class="ed-byline"><span class="who">([^<]*)<',t)
    return (d.group(1) if d else ''),(a.group(1) if a else 'PMN+')
def card(x):
    dek,au=meta(x['s'])
    img=('<img class="ph" loading="lazy" decoding="async" src="%s" alt="%s" width="640" height="400">'%(e(rz(x.get('h'),640)),e(x['t']))) if x.get('h') else '<div class="ph"></div>'
    return '<a class="ed-card" href="/stories/%s">%s<div class="b"><span class="cat">%s</span><span class="t">%s</span><span class="d">%s</span><span class="by">%s</span></div></a>'%(e(x['s']),img,e((x.get('c') or 'Stories').upper()),e(x['t']),dek,au)
music=[x for x in SJ if (x.get('c') or '').lower()=='music'][:3]
cards=''.join(card(x) for x in music)
tags=[("Pasifika Artists","pasifika-artists"),("Island Reggae","island-reggae"),("Hip-Hop","hip-hop"),("R&amp;B","r-b"),("Samoan Music","samoan-music"),("Tongan Music","tongan-music")]
tg='<div class="ed-tags">'+''.join('<a class="ed-tag" href="/stories/tag/%s">%s</a>'%(h2,t) for t,h2 in tags)+'<a class="ed-tag" href="/charts">PMN+ Hot 10</a><a class="ed-tag" href="/artists">Artist Hub</a></div>'
shop=re.search(r'<section class="ed-shop cp-shop".*?</section>',ch,re.S).group(0)

def _iso(t):
    try: return datetime.datetime.strptime(t,'%B %d, %Y').date().isoformat()
    except Exception: return datetime.date.today().isoformat()
UPD=_iso(J.get('updated',''))
def _mmss(n): return '%d:%02d'%(n//60,n%60)
def _pt(n): return 'PT%dM%dS'%(n//60,n%60)
def _long(d):
    try: x=datetime.date.fromisoformat(d); return x.strftime('%B ')+str(x.day)+x.strftime(', %Y')
    except Exception: return d
TOP=V[0]
TITLE='PMN+ Top 10 Music Videos %d — Best Pasifika Music Videos'%YEAR
DESC=('The PMN+ Top 10 Music Videos of %d, ranked: %s by %s leads the best Pasifika music videos. Watch every video on PMN+.'%(YEAR,TOP['title'],TOP['artist']))
if len(DESC)>158: DESC=('The PMN+ Top 10 Music Videos of %d, ranked: the best Pasifika music videos, led by %s. Watch them all on PMN+.'%(YEAR,TOP['title']))
URL=D+'/top-10-music-videos'; OG=D+'/assets/pmn-plus-og-music-culture-tradition-sports.jpg'
ORG={"@type":"Organization","@id":D+"/#org","name":"PMN+ (Polynesian Music Network Plus)","url":D+"/","logo":{"@type":"ImageObject","url":D+"/assets/pmn-logo.png"}}
def vobj(x):
    o={"@type":"VideoObject","name":"%s — %s"%(x['title'],x['artist']),
       "description":'%s "%s" by %s, ranked #%d on the PMN+ Top 10 Music Videos of %d.'%('Visualiser for' if x.get('note') else 'Music video for',x['title'],x['artist'],x['rank'],YEAR),
       "thumbnailUrl":["https://i.ytimg.com/vi/%s/hqdefault.jpg"%x['yt'],"https://i.ytimg.com/vi/%s/mqdefault.jpg"%x['yt']],
       "uploadDate":x.get('uploaded',UPD),"duration":_pt(x.get('secs',0)) if x.get('secs') else None,
       "url":"https://www.youtube.com/watch?v="+x['yt'],"inLanguage":"en",
       "creator":{"@type":"MusicGroup","name":x['artist']},"isFamilyFriendly":True}
    if x.get('embed') is not False: o["embedUrl"]="https://www.youtube.com/embed/"+x['yt']
    return {k:v for k,v in o.items() if v is not None}
BLK=[x for x in V if x.get('embed') is False]
FAQ=[("What are the PMN+ Top 10 Music Videos?","The PMN+ Top 10 Music Videos is a ranked list of the best Pasifika music videos of %d, chosen by the PMN+ editorial team. Right now %s by %s is number one."%(YEAR,TOP['title'],TOP['artist'])),
 ("How are the PMN+ Top 10 Music Videos chosen?","The list is chosen by the PMN+ editorial team. Videos play from YouTube, and all rights remain with the original artists and creators."),
 ("How often is the Top 10 Music Videos list updated?","PMN+ updates the list regularly. It was last updated on %s."%_long(UPD)),
 ("Why do some videos open on YouTube instead of playing on PMN+?","Some labels block their videos from playing on other websites. For those videos (%s), select Watch on YouTube to watch them there."%', '.join(x['title'] for x in BLK) if BLK else "Every video in the list can play right on the page."),
 ("Where can I find the best Pasifika songs of the week?","The PMN+ Hot 10 ranks the biggest Pasifika songs every week. See it at polynesianmusicnetwork.com/charts.")]
ld={"@context":"https://schema.org","@graph":[
 {"@type":"CollectionPage","@id":URL+"#page","url":URL,"name":TITLE,"description":DESC,"inLanguage":"en","datePublished":"2026-12-02","dateModified":UPD,"isPartOf":{"@id":D+"/#website"},"publisher":ORG,"about":{"@type":"Thing","name":"Pasifika music videos"},"primaryImageOfPage":{"@type":"ImageObject","url":OG,"width":1200,"height":630},"mainEntity":{"@id":URL+"#list"}},
 {"@type":"ItemList","@id":URL+"#list","name":"PMN+ Top 10 Music Videos %d"%YEAR,"itemListOrder":"https://schema.org/ItemListOrderAscending","numberOfItems":len(V),
  "itemListElement":[{"@type":"ListItem","position":x['rank'],"url":"%s#%d-%s"%(URL,x['rank'],re.sub(r'[^a-z0-9]+','-',x['title'].lower()).strip('-')),"item":vobj(x)} for x in V]},
 {"@type":"FAQPage","@id":URL+"#faq","mainEntity":[{"@type":"Question","name":q,"acceptedAnswer":{"@type":"Answer","text":a}} for q,a in FAQ]},
 {"@type":"BreadcrumbList","itemListElement":[{"@type":"ListItem","position":1,"name":"PMN+","item":D+"/"},{"@type":"ListItem","position":2,"name":"Top 10 Music Videos","item":URL}]}]}
def _slug(x): return '%d-%s'%(x['rank'],re.sub(r'[^a-z0-9]+','-',x['title'].lower()).strip('-'))
INTRO=('<p class="mv-intro">The PMN+ editorial team\'s pick of the best Pasifika music videos of %d. Press play on any video, then dig into the stories behind the artists. Want songs instead? See the weekly <a href="/charts">PMN+ Hot 10</a>, or browse <a href="/stories/music">more music stories</a>.</p>'%YEAR)
GLANCE=('<h2>The %d PMN+ Top 10 Music Videos at a glance</h2><ol class="mv-gl">'%YEAR
 +''.join('<li id="%s"><strong>%s</strong> — %s<span class="mv-gl-m"> · %s%s · <a href="https://www.youtube.com/watch?v=%s" target="_blank" rel="noopener">Watch on YouTube</a></span></li>'%(_slug(x),e(x['title']),e(x['artist']),('Uploaded %s'%_long(x['uploaded'])) if x.get('uploaded') else 'Music video',(' · '+_mmss(x['secs'])) if x.get('secs') else '',x['yt']) for x in V)
 +'</ol>')
FAQH=('<section class="faq" aria-labelledby="faqH"><h2 class="faq-title" id="faqH">FAQ</h2><div class="faq-list">'+''.join('<details><summary>%s</summary><p>%s</p></details>'%(e(q),e(a)) for q,a in FAQ)+'</div></section>')
ARTICLE=FAQH
extra_css=MV_CSS+'''
.mv-hero-vid{position:absolute;inset:0;width:100%;height:100%;max-width:none;object-fit:cover;z-index:-2;opacity:0;transition:opacity .9s}.mv-hero-vid.on{opacity:1}
.mv-hero{background:#000 url(/assets/home/home-hero-poster-640.webp) center/cover no-repeat}
.mv-page-col{min-width:0}
@media(max-width:900px){.mv-page-col{display:contents}.mv-page-col>*{order:3}.mv-page-col>.mv-intro{order:0;margin-bottom:0}.mv-page-col>.mv-list{order:2}.mv-page-col~.mv-player{order:1}.mv-page-col>.mv-intro,.mv-page-col~.mv-player #mvFeatBox,.mv-page-col~.mv-player .mv-next{display:none}}
.mv-intro{color:#b9b9be;font-size:1.02rem;line-height:1.55;margin:0 0 1.3rem;max-width:68ch}.mv-intro strong{color:#fff}.mv-intro a{color:#22c5c5;text-decoration:underline;text-underline-offset:3px}
.faq{display:grid;gap:14px;margin-top:28px}
.faq-title{margin:0;font-family:var(--display);font-weight:400;font-size:34px;line-height:1;letter-spacing:.02em;color:var(--ink)}
.faq-list{display:grid;gap:10px}
.faq-list details{border:1px solid rgba(244,242,238,.22);border-radius:14px;background:rgba(255,255,255,.03);transition:border-color .2s,background .2s}
.faq-list details[open]{border-color:rgba(244,242,238,.5);background:rgba(255,255,255,.06)}
.faq-list summary{list-style:none;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:14px;padding:16px;font-size:14.5px;font-weight:600}
.faq-list summary::-webkit-details-marker{display:none}
.faq-list summary::after{content:"";flex:none;width:9px;height:9px;border-right:2px solid var(--ink);border-bottom:2px solid var(--ink);transform:translateY(-3px) rotate(45deg);transition:transform .2s}
.faq-list details[open] summary::after{transform:translateY(2px) rotate(-135deg)}
.faq-list summary:focus-visible{outline:2px solid var(--ink);outline-offset:2px;border-radius:14px}
.faq-list p{margin:0;padding:0 16px 16px;font-size:14px;line-height:1.55;color:rgba(244,242,238,.82)}
.mv-page-col .faq{max-width:68ch;margin-top:34px}
.mv-page-col .ed-shop{margin-top:34px}
.mv-page-col .ed-strip .grid3{display:flex;gap:16px;overflow-x:auto;scroll-snap-type:x mandatory;scrollbar-width:none;overscroll-behavior-x:contain;-webkit-overflow-scrolling:touch}.mv-page-col .ed-strip .grid3::-webkit-scrollbar{display:none}.mv-page-col .ed-strip .grid3>.ed-card{flex:0 0 clamp(230px,47%,330px);scroll-snap-align:start}
.mv-strip-h{display:flex;align-items:flex-end;justify-content:space-between;gap:1rem}.mv-strip-h .mv-car-nav{margin-bottom:.4rem}
'''
head=('<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
 '<title>%s</title>\n<meta name="description" content="%s">\n<meta name="robots" content="index,follow,max-image-preview:large,max-snippet:-1">\n<link rel="canonical" href="%s">\n'
 '<meta property="og:site_name" content="PMN+">\n<meta property="og:locale" content="en_US">\n<meta property="og:type" content="website">\n<meta property="og:title" content="%s">\n<meta property="og:description" content="%s">\n<meta property="og:url" content="%s">\n'
 '<meta property="og:image" content="%s">\n<meta property="og:image:secure_url" content="%s">\n<meta property="og:image:type" content="image/jpeg">\n<meta property="og:image:width" content="1200">\n<meta property="og:image:height" content="630">\n<meta property="og:image:alt" content="PMN+ logo over Pasifika music, sports and culture scenes: Music, Culture, Tradition, Sports">\n'
 '<meta property="og:video" content="https://www.polynesianmusicnetwork.com/assets/pmn-plus-homepage-og.mp4">\n<meta property="og:video:secure_url" content="https://www.polynesianmusicnetwork.com/assets/pmn-plus-homepage-og.mp4">\n<meta property="og:video:type" content="video/mp4">\n<meta property="og:video:width" content="1200">\n<meta property="og:video:height" content="630">\n'
 '<meta name="twitter:card" content="summary_large_image">\n<meta name="twitter:title" content="%s">\n<meta name="twitter:description" content="%s">\n<meta name="twitter:image" content="%s">\n<meta name="twitter:image:alt" content="PMN+ logo over Pasifika music, sports and culture scenes: Music, Culture, Tradition, Sports">\n'
 '<link rel="alternate" type="application/rss+xml" title="PMN+ Stories" href="/stories/feed.xml">\n<script type="application/ld+json">%s</script>\n<meta name="theme-color" content="#000000">\n'
 '<link rel="stylesheet" href="/assets/content/shop-this-story.css">\n<link rel="icon" type="image/png" href="/assets/favicon.png">\n<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png">\n'
 '<link rel="preload" as="image" href="/assets/home/home-hero-poster-640.webp" fetchpriority="high">\n<link rel="preconnect" href="https://fonts.googleapis.com">\n<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n<link rel="preconnect" href="https://i.ytimg.com">\n'
 )%(e(TITLE),e(DESC),URL,e(TITLE),e(DESC),URL,OG,OG,e(TITLE),e(DESC),OG,json.dumps(ld,ensure_ascii=False,separators=(',',':')))
# font links copied from charts
head+=''.join(re.findall(r'<link rel="preload" as="style" href="https://fonts[^\n]*\n',ch)[:1])
head+='<style>'+css+extra_css+'</style>\n<link rel="stylesheet" href="/assets/pmn-nav.css?v=620ede5c">\n</head>\n<body>\n'
main=('<main id="main" class="chartpg">\n<section class="cp-hero mv-hero"><video class="mv-hero-vid" id="mvHeroVid" muted loop playsinline preload="none" poster="/assets/home/home-hero-poster-640.webp" aria-hidden="true"></video>'
 '<div class="cp-head"><p class="eyebrow">PMN+ · Pasifika Music Videos</p><h1 class="cp-title">PMN+ Top 10 Music Videos</h1><p class="cp-week">%d · Updated %s</p></div></section>\n'%(YEAR,e(J.get('updated','')))
 +'<div class="cwrap"><div class="mv-grid" id="mvRoot"><div class="mv-page-col">'+INTRO+'<ol class="mv-list" aria-label="PMN+ Top 10 Music Videos %d">%s</ol>\n'%(YEAR,rows_html(V))
 +shop+'\n'+tg+'\n<p class="ed-rights">The PMN+ Top 10 Music Videos are chosen by the PMN+ editorial team. Videos play from YouTube; all rights remain with the original artists and creators.</p>\n'+ARTICLE
 +'<div class="ed-strip" id="mvStrip"><div class="mv-strip-h"><div><div class="ey">MORE FROM PMN+</div><h2>Latest Music Stories</h2></div><span class="mv-car-nav" hidden><button type="button" class="mv-car-b" data-d="-1" aria-label="Previous stories">&#8249;</button><button type="button" class="mv-car-b" data-d="1" aria-label="Next stories">&#8250;</button></span></div><div class="grid3">'+cards+'</div></div></div>\n'
 +player_html(V[0],V)+'</div></div>\n</main>\n')
strip_js='''(function(){var s=document.getElementById('mvStrip');if(!s)return;var t=s.querySelector('.grid3'),n=s.querySelector('.mv-car-nav'),b=n.querySelectorAll('.mv-car-b');
function u(){n.hidden=!(t.scrollWidth>t.clientWidth+4);b[0].disabled=t.scrollLeft<4;b[1].disabled=t.scrollLeft+t.clientWidth>=t.scrollWidth-4;}
n.addEventListener('click',function(ev){var x=ev.target.closest('.mv-car-b');if(!x)return;t.scrollBy({left:(+x.dataset.d)*(t.firstElementChild.offsetWidth+16),behavior:'smooth'});});
t.addEventListener('scroll',u,{passive:true});addEventListener('resize',u);u();setTimeout(u,300);})();'''
hero_js='''(function(){var v=document.getElementById('mvHeroVid');if(!v)return;var c=navigator.connection;if((c&&c.saveData)||matchMedia('(prefers-reduced-motion:reduce)').matches)return;
var go=function(){setTimeout(function(){v.src=innerWidth>=1100?'/assets/home/home-hero-bg-1280.mp4':'/assets/home/home-hero-bg-960.mp4';v.play().then(function(){v.classList.add('on')}).catch(function(){});v.addEventListener('playing',function(){v.classList.add('on')},{once:true})},900)};
document.readyState==='complete'?go():addEventListener('load',go,{once:true})})();'''
tail=('\n<script src="/assets/pmn-config.js"></script>\n<script src="/assets/content/shop-this-story.js" defer></script>\n<script src="/assets/pmn-nav.js?v=09ec096e"></script>\n<script>'+MV_JS+'</script>\n<script>'+hero_js+'</script>\n<script>'+strip_js+'</script>\n'
 '<script>var _y=document.getElementById(\'yr\');if(_y)_y.textContent=new Date().getFullYear();</script>\n</body>\n</html>\n')
os.makedirs(R+'/top-10-music-videos',exist_ok=True)
open(R+'/top-10-music-videos/index.html','w',encoding='utf-8').write(head+header+'\n'+main+footer+tail)
print('videos page + home block synced:',len(V),'videos')
