// Orthographic sampling of the same Blue Marble texture without a WebGL context.
export function software(surface, texture, pos, still) {
  const canvas=document.createElement('canvas')
  const size=420, r=size/2, ctx=canvas.getContext('2d')
  canvas.width=canvas.height=size
  canvas.style.cssText='width:100%;height:100%;object-fit:contain;cursor:grab;touch-action:none'
  surface.replaceChildren(canvas)
  const img=new Image()
  let lon=pos.lng, lat=pos.lat, last=null, pixels, timer
  const rgba=ctx.createImageData(size,size), out=rgba.data
  function draw(){
    if(!pixels)return
    const rot=lat*Math.PI/180,s=Math.sin(rot),c=Math.cos(rot)
    for(let y=0;y<size;y++){
      const b=(r-y)/r
      for(let x=0;x<size;x++){
        const a=(x-r)/r, z2=1-a*a-b*b
        if(z2<=0)continue
        const z=Math.sqrt(z2),i=4*(x+y*size)
        const u=Math.floor(1024*((lon/360+0.5+Math.atan2(a,z*c-b*s)/(Math.PI*2))%1+1))%1024
        const v=Math.max(0,Math.min(511,Math.floor(512*(0.5-Math.asin(Math.min(1,Math.max(-1,b*c+z*s)))/Math.PI))))
        const j=(v*1024+u)*4,light=0.35+0.75*Math.max(0,z*0.9+b*0.3-a*0.35)
        out[i]=pixels[j]*light;out[i+1]=pixels[j+1]*light+18*(1-z)
        out[i+2]=pixels[j+2]*light+70*(1-z);out[i+3]=255
      }
    }
    ctx.putImageData(rgba,0,0)
  }
  img.onload=()=>{
    const src=document.createElement('canvas')
    src.width=1024;src.height=512
    const sc=src.getContext('2d')
    sc.drawImage(img,0,0,1024,512)
    pixels=sc.getImageData(0,0,1024,512).data
    draw()
    if(!still&&canvas.isConnected)timer=setInterval(()=>{if(!document.hidden&&!last){lon=(lon+0.45)%360;draw()}},160)
  }
  img.src=texture
  canvas.onpointerdown=e=>{clearInterval(timer);last=e;canvas.setPointerCapture(e.pointerId)}
  canvas.onpointermove=e=>{if(last){lon-=(e.clientX-last.clientX)/2;lat=Math.max(-89,Math.min(89,lat+(e.clientY-last.clientY)/2));last=e;draw()}}
  canvas.onlostpointercapture=()=>{last=null}
  return ()=>{clearInterval(timer);img.onload=null}
}
