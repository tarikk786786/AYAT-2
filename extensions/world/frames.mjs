export function observations(meta, now=Date.now()/1000) {
  if(meta?.host!=='https://tilecache.rainviewer.com'||!Array.isArray(meta.radar?.past)) return []
  return meta.radar.past.filter(x=>Number.isSafeInteger(x?.time)&&x.time<=now+60&&
    x.time>=now-3*3600&&typeof x.path==='string'&&/^\/v2\/radar\/[a-zA-Z0-9_-]{1,64}$/.test(x.path))
    .sort((a,b)=>a.time-b.time).slice(-13)
}
