// /api/awards — PMN+ People's Choice Awards (page: /awards).
//
// GET  /api/awards?action=board&category=song|video
//        -> [{id, artist, title, artwork_url, source_url, votes}]  (verified entries only, live counts)
// GET  /api/awards?action=verify&category=song|video&artist=..&title=..
//        -> {matches:[{artist,title,year,artwork,url,eligible}]}   (iTunes Search, no key needed)
// POST {action:"nominate", category, artist, title, email, release_year?, source_url?, artwork_url?, voter}
//        -> {status:"ok"|"exists", id}      (always stored as 'pending' — the team approves before it shows)
// POST {action:"vote", category, nomination_id, email, voter}
//        -> {status:"ok"|"already"|"invalid"}
// Admin (header x-pca-admin: PCA_ADMIN_TOKEN):
// POST {action:"queue"}                      -> {rows:[...]}   all nominations, newest first
// POST {action:"approve"|"reject", id}       -> {status:"ok"}
//
// Emails are captured straight into Klaviyo (newsletter list, custom source "People's Choice Award") with an
// event ("PCA Nomination"/"PCA Vote") carrying the category + nominee, so flows/segments can target voters and
// the "voting is live" email can deep-link each person to the song they backed. In Supabase, the email is stored
// only as a salted hash (the address lives in Klaviyo); dedupe + one-vote-per-email are enforced in SQL functions.
// Env (already in Vercel): SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY. Optional: KLAVIYO_LIST_ID (default Sggasa),
// PCA_ADMIN_TOKEN (required for the admin actions / the verify queue).
const crypto = require('crypto');

const KLAVIYO_COMPANY_ID = 'T9JJzp';
const KLAVIYO_REVISION = '2026-07-15';
const CATS = { song: 'Song of the Year', video: 'Music Video of the Year' };
const PAGE = '/awards';

function send(res, status, body, cache) {
  res.statusCode = status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.setHeader('Cache-Control', cache || 'no-store');
  res.end(JSON.stringify(body));
}

function supa() {
  const url = (process.env.SUPABASE_URL || '').replace(/\/+$/, '');
  const key = process.env.SUPABASE_SERVICE_ROLE_KEY;
  if (!url || !key) throw Object.assign(new Error('Supabase env missing'), { code: 'config' });
  return { url, h: { apikey: key, Authorization: `Bearer ${key}` } };
}

async function rpc(fn, args) {
  const s = supa();
  const r = await fetch(`${s.url}/rest/v1/rpc/${fn}`, {
    method: 'POST', headers: { ...s.h, 'Content-Type': 'application/json' }, body: JSON.stringify(args),
  });
  if (!r.ok) throw Object.assign(new Error(`rpc ${fn} ${r.status}: ${(await r.text()).slice(0, 200)}`), { code: 'db' });
  return r.json();
}

async function klaviyo(path, body) {
  const r = await fetch(`https://a.klaviyo.com/client/${path}/?company_id=${KLAVIYO_COMPANY_ID}`, {
    method: 'POST', headers: { 'content-type': 'application/json', revision: KLAVIYO_REVISION }, body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`klaviyo ${path} ${r.status} ${(await r.text()).slice(0, 200)}`);
}

const salt = () => (process.env.SUPABASE_SERVICE_ROLE_KEY || 'pmn').slice(-16);
const hash = (v) => crypto.createHash('sha256').update(salt() + '|' + v).digest('hex').slice(0, 40);
const str = (v, n = 200) => (typeof v === 'string' ? v.trim().slice(0, n) : '');
const emailOk = (e) => /^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(e);
// Dedupe key: lowercase, strip accents + punctuation, collapse spaces.
const norm = (artist, title) => (artist + '|' + title).toLowerCase().normalize('NFD')
  .replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9|]+/g, ' ').replace(/\s+/g, ' ').trim();

// iTunes Search API — free, no key. Returns real release date, cover art and an Apple Music link.
async function appleVerify(category, artist, title) {
  const term = encodeURIComponent((artist + ' ' + title).trim());
  const entity = category === 'video' ? 'musicVideo' : 'song';
  const url = `https://itunes.apple.com/search?term=${term}&entity=${entity}&media=music&limit=6`;
  const r = await fetch(url, { headers: { accept: 'application/json' } });
  if (!r.ok) return [];
  const j = await r.json().catch(() => ({ results: [] }));
  return (j.results || []).map((x) => {
    const year = String(x.releaseDate || '').slice(0, 4);
    return {
      artist: x.artistName || '', title: x.trackName || x.collectionName || '', year,
      artwork: String(x.artworkUrl100 || '').replace('100x100bb', '600x600bb'),
      url: x.trackViewUrl || x.collectionViewUrl || '',
      eligible: year === '2026',
    };
  }).filter((x) => x.title && x.artist);
}

const nn = (s) => String(s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\s*[(\[].*?[)\]]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
const artistLike = (a, b) => { a = nn(a); b = nn(b); return !!a && !!b && (a.includes(b) || b.includes(a)); };

const decodeEnt = (s) => String(s || '').replace(/&amp;/g, '&').replace(/&#39;|&apos;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&gt;/g, '>');
const ytId = (s) => { const m = String(s || '').match(/(?:youtu\.be\/|[?&]v=|\/shorts\/|\/embed\/)([A-Za-z0-9_-]{11})/); return m ? m[1] : null; };
const ytArtist = (c) => decodeEnt(c).replace(/\s*-\s*Topic$/i, '').replace(/VEVO$/i, '').trim();
function ytClean(raw, artist) {
  let t = decodeEnt(raw).replace(/[(\[][^)\]]*(official|music video|video|lyric|audio|visuali[sz]er|4k|hd)[^)\]]*[)\]]/gi, '').replace(/\s+/g, ' ').trim();
  const i = t.indexOf(' - ');
  if (i > 0 && artistLike(t.slice(0, i), artist)) t = t.slice(i + 3).trim();
  return t || decodeEnt(raw);
}

async function ytVerify(artist, title) {
  const key = process.env.YOUTUBE_API_KEY;
  if (!key) return [];
  const id = ytId(title);
  const url = id
    ? `https://www.googleapis.com/youtube/v3/videos?part=snippet&id=${id}&key=${key}`
    : `https://www.googleapis.com/youtube/v3/search?part=snippet&type=video&maxResults=6&q=${encodeURIComponent((artist + ' ' + title).trim())}&key=${key}`;
  const r = await fetch(url, { headers: { accept: 'application/json' } });
  if (!r.ok) { console.warn('awards: youtube', r.status); return []; }
  const j = await r.json().catch(() => ({ items: [] }));
  return (j.items || []).map((x) => {
    const vid = typeof x.id === 'string' ? x.id : (x.id && x.id.videoId);
    const s = x.snippet || {};
    const th = s.thumbnails || {};
    const year = String(s.publishedAt || '').slice(0, 4);
    return {
      artist: ytArtist(s.channelTitle), title: ytClean(s.title, artist), year,
      artwork: (th.medium || th.high || th.default || {}).url || '',
      url: vid ? `https://www.youtube.com/watch?v=${vid}` : '',
      eligible: year === '2026',
    };
  }).filter((x) => x.title && x.url);
}

async function verify(category, artist, title) {
  if (category === 'video' && process.env.YOUTUBE_API_KEY) {
    const yt = await ytVerify(artist, title);
    if (yt.length) return dedupe(yt);
  }
  return dedupe(await appleVerify(category, artist, title));
}

const stripFeat = (s) => String(s || '').replace(/\s*[(\[]\s*(feat\.?|ft\.?|featuring|with)\s[^)\]]*[)\]]/gi, '').replace(/\s+(feat\.?|ft\.?|featuring)\s.*$/i, '').trim();

function dedupe(list) {
  const seen = new Map();
  for (const x of list) {
    const k = nn(stripFeat(x.title)) + '|' + nn(stripFeat(x.artist));
    const cur = seen.get(k);
    if (!cur || (!cur.eligible && x.eligible)) seen.set(k, x);
  }
  return [...seen.values()];
}

function ipHash(req) {
  const ip = String(req.headers['x-forwarded-for'] || req.socket?.remoteAddress || '').split(',')[0].trim();
  return ip ? hash('ip|' + ip) : null;
}
const isAdmin = (req) => !!process.env.PCA_ADMIN_TOKEN && req.headers['x-pca-admin'] === process.env.PCA_ADMIN_TOKEN;

const RC_SITE = '6LfjRk0uAAAAACRIznxwsT-ATDrn2dVgNd0BF6QO';
async function humanOk(token) {
  const key = process.env.RECAPTCHA_API_KEY, proj = process.env.RECAPTCHA_PROJECT;
  if (!key || !proj) return true;
  if (!token) return false;
  try {
    const r = await fetch(`https://recaptchaenterprise.googleapis.com/v1/projects/${encodeURIComponent(proj)}/assessments?key=${encodeURIComponent(key)}`, {
      method: 'POST', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ event: { token, siteKey: RC_SITE, expectedAction: 'vote' } }),
      signal: AbortSignal.timeout(4000),
    });
    if (!r.ok) { console.warn('awards: recaptcha', r.status, (await r.text()).slice(0, 200)); return true; }
    const j = await r.json();
    const tp = j.tokenProperties || {};
    if (!tp.valid || tp.action !== 'vote') return false;
    const score = j.riskAnalysis && typeof j.riskAnalysis.score === 'number' ? j.riskAnalysis.score : 1;
    return score >= 0.3;
  } catch (e) { console.warn('awards: recaptcha', e.message); return true; }
}

async function recentEmails(col, val) {
  const s = supa();
  const since = new Date(Date.now() - 3600 * 1000).toISOString();
  const r = await fetch(`${s.url}/rest/v1/pca_votes?select=email_hash&${col}=eq.${encodeURIComponent(val)}&created_at=gte.${since}&limit=200`, { headers: s.h });
  if (!r.ok) return null;
  return new Set((await r.json()).map((x) => x.email_hash));
}

const NOM_CLOSE_AT = new Date('2026-12-21T00:00:00-08:00');
const VOTE_OPEN_AT = new Date('2026-12-21T00:15:00-08:00');
const VOTE_CLOSE_AT = new Date('2026-12-28T00:00:00-08:00');

async function doNominate(req, res, b) {
  if (Date.now() >= NOM_CLOSE_AT.getTime()) return send(res, 403, { error: 'Nominations are closed. Voting is open December 21 to December 27.' });
  const category = str(b.category, 10);
  const artist = str(b.artist, 120), title = str(b.title, 160);
  const email = str(b.email, 200).toLowerCase();
  if (!CATS[category]) return send(res, 400, { error: 'Pick a category.' });
  if (!artist) return send(res, 400, { error: 'Add the artist.', field: 'artist' });
  if (!title) return send(res, 400, { error: 'Add the title.', field: 'title' });
  if (!emailOk(email)) return send(res, 400, { error: 'Check your email address.', field: 'email' });

  const year = /^(19|20)\d{2}$/.test(String(b.release_year)) ? parseInt(b.release_year, 10) : null;
  const sourceUrl = /^https?:\/\//i.test(String(b.source_url)) ? str(b.source_url, 400) : null;
  const artworkUrl = /^https?:\/\//i.test(String(b.artwork_url)) ? str(b.artwork_url, 400) : null;

  const tooOld = (y) => send(res, 400, { error: 'That release is from ' + y + '. The People\u2019s Choice is 2026 releases only.', field: 'title' });
  if (year && year !== 2026) return tooOld(year);
  try {
    const hits = (category !== 'song' ? [] : await appleVerify(category, artist, title)).filter((x) => nn(x.title) === nn(title) && artistLike(x.artist, artist));
    if (hits.length && !hits.some((x) => x.eligible)) return tooOld(hits[0].year);
  } catch (e) { console.warn('awards nominate: year check', e.message); }

  // Always 'pending' — a person reviews every entry before it hits the board.
  const out = await rpc('pca_nominate_cast', {
    p_category: category, p_artist: artist, p_title: title, p_norm: norm(stripFeat(artist), stripFeat(title)),
    p_release_year: year, p_source: sourceUrl ? (/youtu/i.test(sourceUrl) ? 'youtube' : 'itunes') : 'manual', p_source_url: sourceUrl,
    p_artwork_url: artworkUrl, p_status: 'pending',
  });

  // Store the submitter's email on this nomination so the team can see who sent it (first submitter wins — only sets when still null).
  if (out && out.id && email) {
    try {
      const s = supa();
      await fetch(`${s.url}/rest/v1/pca_nominations?id=eq.${encodeURIComponent(out.id)}&email=is.null`, {
        method: 'PATCH', headers: { ...s.h, 'Content-Type': 'application/json', Prefer: 'return=minimal' },
        body: JSON.stringify({ email }),
      });
    } catch (e) { console.warn('awards nominate: email store', e.message); }
  }

  // Capture the nominator into Klaviyo (list + event). Best-effort; never blocks the response.
  await Promise.race([
    klaviyoCapture(email, 'PCA Nomination', { Category: CATS[category], Nominee: `${artist} — ${title}`,
      Artwork: /^https:\/\/[^/]*(mzstatic\.com|ytimg\.com)\//i.test(artworkUrl || '') ? artworkUrl : '' })
      .catch((e) => console.warn('awards nominate: klaviyo', e.message)),
    new Promise((r) => setTimeout(r, 4000)),
  ]);

  send(res, 200, { status: out.status, id: out.id });
}

async function doVote(req, res, b) {
  const nowMs = Date.now();
  if (nowMs < VOTE_OPEN_AT.getTime()) return send(res, 403, { error: 'Voting opens December 21.' });
  if (nowMs >= VOTE_CLOSE_AT.getTime()) return send(res, 403, { error: 'Voting is closed. Winners are announced December 28.' });
  const category = str(b.category, 10);
  const id = str(b.nomination_id, 60);
  const email = str(b.email, 200).toLowerCase();
  const voter = str(b.voter, 64);
  if (!CATS[category]) return send(res, 400, { error: 'Pick a category.' });
  if (!/^[0-9a-f-]{32,40}$/i.test(id)) return send(res, 400, { error: 'Reload the page and try again.' });
  if (!emailOk(email)) return send(res, 400, { error: 'Check your email address.', field: 'email' });

  if (!(await humanOk(str(b.rc, 4000)))) return send(res, 403, { error: 'We could not verify you are human. Reload the page and try again.' });

  const eh = hash('email|' + email);
  const ip = ipHash(req);
  const limits = [['voter', voter, 3], ['ip_hash', ip, 8]];
  for (const [col, val, max] of limits) {
    if (!val) continue;
    const seen = await recentEmails(col, val).catch(() => null);
    if (seen && !seen.has(eh) && seen.size >= max) return send(res, 429, { error: 'Too many different emails from this device. Please try again later.' });
  }

  const out = await rpc('pca_vote_cast', {
    p_category: category, p_nomination_id: id, p_email_hash: eh, p_voter: voter || null, p_ip: ip,
  });

  if (out.status === 'ok') {
    try {
      const s = supa();
      await fetch(`${s.url}/rest/v1/pca_votes?nomination_id=eq.${encodeURIComponent(id)}&email_hash=eq.${eh}`, {
        method: 'PATCH', headers: { ...s.h, 'Content-Type': 'application/json', Prefer: 'return=minimal' }, body: JSON.stringify({ email }),
      });
    } catch (e) { console.warn('awards vote: email save', e.message); }
    await Promise.race([
      klaviyoCapture(email, 'PCA Vote', { Category: CATS[category], Nomination: id })
        .catch((e) => console.warn('awards vote: klaviyo', e.message)),
      new Promise((r) => setTimeout(r, 1200)),
    ]);
  }
  send(res, 200, out);
}

// Subscribe to the newsletter list + record an event on the profile (so flows/segments can target).
async function klaviyoCapture(email, metric, props) {
  const list = process.env.KLAVIYO_LIST_ID || 'Sggasa';
  const profile = { data: { type: 'profile', attributes: { email } } };
  await Promise.allSettled([
    klaviyo('subscriptions', { data: { type: 'subscription', attributes: {
      custom_source: 'People\'s Choice Award',
      profile: { data: { type: 'profile', attributes: { email,
        subscriptions: { email: { marketing: { consent: 'SUBSCRIBED' } } } } } },
    }, relationships: { list: { data: { type: 'list', id: list } } } } }),
    klaviyo('events', { data: { type: 'event', attributes: {
      properties: { ...props, Page: PAGE },
      metric: { data: { type: 'metric', attributes: { name: metric } } },
      profile,
    } } }),
  ]).then((r) => r.forEach((x) => x.status === 'rejected' && console.warn('awards: capture', x.reason && x.reason.message)));
}

async function adminQueue(res) {
  const s = supa();
  const r = await fetch(`${s.url}/rest/v1/pca_nominations?select=*&order=created_at.desc&limit=1000`, { headers: s.h });
  if (!r.ok) throw Object.assign(new Error('queue ' + r.status), { code: 'db' });
  send(res, 200, { rows: await r.json() });
}

async function adminTally(res) {
  const s = supa();
  const nr = await fetch(`${s.url}/rest/v1/pca_nominations?select=id,category,artist,title,artwork_url,source_url,nominations_count&status=eq.verified&limit=1000`, { headers: s.h });
  if (!nr.ok) throw Object.assign(new Error('tally noms ' + nr.status), { code: 'db' });
  const noms = await nr.json();
  const votes = [];
  for (let from = 0; from < 100000; from += 1000) {
    const vr = await fetch(`${s.url}/rest/v1/pca_votes?select=nomination_id,category,email_hash,email,created_at&order=id.asc`, { headers: { ...s.h, Range: from + '-' + (from + 999) } });
    if (!vr.ok) throw Object.assign(new Error('tally votes ' + vr.status), { code: 'db' });
    const part = await vr.json();
    votes.push(...part);
    if (part.length < 1000) break;
  }
  const byNom = new Map();
  const nomInfo = new Map(noms.map((n) => [n.id, n]));
  const people = new Map();
  const voters = { all: new Set(), song: new Set(), video: new Set() };
  const days = {};
  for (const v of votes) {
    byNom.set(v.nomination_id, (byNom.get(v.nomination_id) || 0) + 1);
    const pk = v.email || v.email_hash;
    const p = people.get(pk) || { email: v.email || null, votes: 0, first_vote_at: v.created_at, last_vote_at: v.created_at, entries: [] };
    const ni = nomInfo.get(v.nomination_id);
    p.votes += 1; p.last_vote_at = v.created_at;
    p.entries.push({ c: v.category, t: ni ? ni.title : '', a: ni ? ni.artist : '' });
    people.set(pk, p);
    voters.all.add(v.email_hash);
    if (voters[v.category]) voters[v.category].add(v.email_hash);
    const d = new Date(new Date(v.created_at).getTime() - 8 * 3600 * 1000).toISOString().slice(0, 10);
    days[d] = (days[d] || 0) + 1;
  }
  const entries = noms.map((n) => ({ id: n.id, category: n.category, artist: n.artist, title: n.title, artwork_url: n.artwork_url, source_url: n.source_url, nominations: n.nominations_count || 1, votes: byNom.get(n.id) || 0 }));
  entries.sort((a, b) => b.votes - a.votes || a.artist.toLowerCase().localeCompare(b.artist.toLowerCase()) || a.title.toLowerCase().localeCompare(b.title.toLowerCase()));
  const last = votes.length ? votes[votes.length - 1].created_at : null;
  send(res, 200, {
    entries,
    voter_list: [...people.values()].sort((x, y) => y.votes - x.votes || (y.last_vote_at > x.last_vote_at ? 1 : -1)),
    totals: { votes: votes.length, voters: voters.all.size, song_voters: voters.song.size, video_voters: voters.video.size },
    days: Object.keys(days).sort().map((d) => ({ day: d, votes: days[d] })),
    last_vote_at: last,
    generated_at: new Date().toISOString(),
  });
}

async function adminSet(res, id, status, reviewer) {
  if (!/^[0-9a-f-]{32,40}$/i.test(id)) return send(res, 400, { error: 'Bad id' });
  const s = supa();
  const now = new Date().toISOString();
  const patch = (body) => fetch(`${s.url}/rest/v1/pca_nominations?id=eq.${encodeURIComponent(id)}`, {
    method: 'PATCH', headers: { ...s.h, 'Content-Type': 'application/json', Prefer: 'return=minimal' },
    body: JSON.stringify(body),
  });
  let r = await patch({ status, updated_at: now, reviewed_by: reviewer || null, reviewed_at: now });
  if (r.status === 400) r = await patch({ status, updated_at: now });
  if (!r.ok) throw Object.assign(new Error('set ' + r.status), { code: 'db' });
  send(res, 200, { status: 'ok' });
}

module.exports = async (req, res) => {
  try {
    if (req.method === 'GET') {
      const q = req.query || {};
      const action = String(q.action || '');
      if (action === 'board') {
        const category = String(q.category || '');
        if (!CATS[category]) return send(res, 400, { error: 'Unknown category' });
        const rows = await rpc('pca_board', { p_category: category });
        return send(res, 200, { rows }, 'public, max-age=0, s-maxage=5');
      }
      if (action === 'verify') {
        const category = String(q.category || 'song');
        const matches = await verify(CATS[category] ? category : 'song', String(q.artist || ''), String(q.title || ''));
        return send(res, 200, { matches }, category === 'video' ? 'public, max-age=0, s-maxage=21600, stale-while-revalidate=3600' : 'public, max-age=0, s-maxage=60');
      }
      return send(res, 400, { error: 'Unknown action' });
    }
    if (req.method !== 'POST') return send(res, 405, { error: 'GET or POST only' });

    let b = req.body;
    if (typeof b === 'string') b = JSON.parse(b || '{}');
    b = b || {};
    const action = String(b.action || '');

    if (action === 'nominate') return await doNominate(req, res, b);
    if (action === 'vote') return await doVote(req, res, b);

    if (['queue', 'tally', 'approve', 'reject'].includes(action)) {
      if (!isAdmin(req)) return send(res, 401, { error: 'Not authorized' });
      if (action === 'queue') return await adminQueue(res);
      if (action === 'tally') return await adminTally(res);
      return await adminSet(res, str(b.id, 60), action === 'approve' ? 'verified' : 'rejected', str(b.reviewer, 80));
    }
    send(res, 400, { error: 'Unknown action' });
  } catch (e) {
    console.error('awards', e.code || '', e.message);
    send(res, 500, { error: 'The awards are busy right now. Try again in a minute.', code: e.code || 'server' });
  }
};
