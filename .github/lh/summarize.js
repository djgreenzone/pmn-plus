// Reads Lighthouse JSON reports (argv) and prints a compact median summary per URL.
const fs=require('fs');
const reps=process.argv.slice(2).map(f=>JSON.parse(fs.readFileSync(f,'utf8')));
const med=a=>{a=a.slice().sort((x,y)=>x-y);return a[Math.floor(a.length/2)]};
const by={};for(const r of reps){(by[r.finalDisplayedUrl]=by[r.finalDisplayedUrl]||[]).push(r)}
for(const [u,rs] of Object.entries(by)){
  const a=k=>med(rs.map(r=>r.audits[k].numericValue));
  const score=med(rs.map(r=>Math.round(r.categories.performance.score*100)));
  const best=rs.sort((x,y)=>Math.abs(x.categories.performance.score*100-score)-Math.abs(y.categories.performance.score*100-score))[0];
  const A=best.audits, it=k=>(A[k]&&A[k].details&&A[k].details.items)||[];
  const out={url:u,score,runs:rs.map(r=>Math.round(r.categories.performance.score*100)),
    FCP:Math.round(a('first-contentful-paint')),LCP:Math.round(a('largest-contentful-paint')),TBT:Math.round(a('total-blocking-time')),CLS:+a('cumulative-layout-shift').toFixed(3),SI:Math.round(a('speed-index')),
    lcpEl:(it('largest-contentful-paint-element')[0]?.items?.[0]?.node?.snippet||'').slice(0,400),
    lcpPhases:(it('largest-contentful-paint-element')[1]?.items||[]).map(p=>`${p.phase}:${Math.round(p.timing)}`).join(' '),
    renderBlocking:it('render-blocking-resources').map(i=>`${i.url.replace(/^https?:\/\/[^/]+/,'')} ${Math.round(i.wastedMs)}ms`),
    unusedJS:it('unused-javascript').slice(0,6).map(i=>`${i.url.slice(0,90)} ${Math.round(i.wastedBytes/1024)}KB/${Math.round(i.totalBytes/1024)}KB`),
    bootup:it('bootup-time').slice(0,6).map(i=>`${i.url.slice(0,80)} ${Math.round(i.total)}ms(script ${Math.round(i.scripting)})`),
    thirdParty:it('third-party-summary').slice(0,6).map(i=>`${(i.entity&&i.entity.text)||i.entity} block ${Math.round(i.blockingTime)}ms ${Math.round(i.transferSize/1024)}KB`),
    weight:Math.round(A['total-byte-weight'].numericValue/1024)+'KB',
    bigItems:it('total-byte-weight').slice(0,6).map(i=>`${i.url.slice(0,90)} ${Math.round(i.totalBytes/1024)}KB`),
    shifts:it('layout-shifts').slice(0,5).map(i=>`${(i.node&&i.node.snippet||'').slice(0,140)} ${(+i.score).toFixed(3)}`),
    longTasks:it('long-tasks').slice(0,5).map(i=>`${i.url.slice(0,70)} ${Math.round(i.duration)}ms`),
  };
  console.log('LH '+JSON.stringify(out));
}
