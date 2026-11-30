// Vercel Routing Middleware: tell Google that retired pages are gone for good (410), so they drop out
// of the "Not found (404)" report instead of being re-checked forever.
// It only runs on the paths in `config.matcher` below; every other request skips it entirely.
//
// 1) Old WordPress articles (pre-2026 PMN site) that were written off in the rebuild and have no
//    matching story. Articles that DO have a matching story are 301-redirected in vercel.json instead.
//    If one of these stories is ever re-published, delete its line here and add a redirect in vercel.json.
// 2) Bare homepage-photo names (/assets/home/<name> with no file extension). Google picked these up
//    from the photo-gallery script; the real files always end in .webp/.avif.

const GONE_HTML = `<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="robots" content="noindex"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>This page has been removed | PMN+</title>
<style>body{margin:0;min-height:100vh;display:grid;place-items:center;background:#05060a;color:#f4f2ee;font:16px/1.5 system-ui,sans-serif;text-align:center;padding:24px}a{color:#22c5c5}</style>
</head><body><main><h1>This page has been removed</h1>
<p>It was part of the old PMN site. Find the latest on <a href="https://www.polynesianmusicnetwork.com/stories">PMN+ Stories</a>
or <a href="https://www.polynesianmusicnetwork.com/shop">shop the drop</a>.</p></main></body></html>`;

export const config = {
  matcher: [
    "/20-pacific-islander-films-to-rewatch-or-watch-for-the-first-time",
    "/5-samoan-proverbs-to-carry-into-the-new-year",
    "/a-hawaiian-roller-coaster-ride-of-a-lifetime",
    "/black-ferns-vs-usa-a-pasifika-story-of-legacy-debut-and-sisterhood",
    "/how-perfect-can-you-be-when-you-owe-nothing-to-me-and-still-love-me-unconditionally",
    "/kaseki-celebrates-samoan-language-week-with-new-rendition-of-faanoa-e",
    "/netflixs-tongan-kiwi-stars-in-the-night-agent-season-2",
    "/new-zealand-secures-historic-spot-in-2026-fifa-world-cup-a-victory-for-kiwi-and-pasifika-football",
    "/pasifika-power-in-texas-houston-sabercats-set-for-a-high-stakes-international-night-showdown",
    "/pov-you-may-not-have-grown-up-in-samoa-but-chances-are-you-know-these-classic-songs-without-a-doubt",
    "/take-me-home-molo-trys-musical-prayer-from-the-heart-of-tonga",
    "/te-matatini-the-pinnacle-of-maori-performing-arts",
    "/we-need-more-pasifika-influencers",
    "/why-frankie-luvus-story-hits-different-for-us",
    "/assets/home/:name([a-z0-9-]+)",
  ],
};

export default function middleware() {
  return new Response(GONE_HTML, {
    status: 410,
    headers: { "content-type": "text/html; charset=utf-8", "x-robots-tag": "noindex", "cache-control": "public, max-age=3600" },
  });
}
