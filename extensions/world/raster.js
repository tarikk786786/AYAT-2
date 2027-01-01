// Fixed zoom, georeferenced raster view for machines without WebGL.
export function raster(surface, pos, notice) {
  const layers = new Map(), zoom=6, count=2**zoom
  const x0=(pos.lng+180)/360*count
  const y0=(1-Math.asinh(Math.tan(pos.lat*Math.PI/180))/Math.PI)/2*count
  surface.replaceChildren()
  surface.style.overflow='hidden'
  const marker=document.createElement('div')
  marker.style.cssText='position:absolute;top:50%;left:50%;width:10px;height:10px;border-radius:50%;background:#fcb85b;border:2px solid #111;z-index:4;transform:translate(-50%,-50%)'
  surface.append(marker)
  function render(key,url) {
    if(!layers.has(key))return
    const layer=layers.get(key)
    layer.replaceChildren()
    for(let y=Math.floor(y0)-1;y<=Math.floor(y0)+1;y++){
      if(y<0||y>=count)continue
      for(let x=Math.floor(x0)-2;x<=Math.floor(x0)+2;x++){
        const img=new Image()
        img.style.cssText='position:absolute;width:256px;height:256px;left:calc(50% + '+(x-x0)*256+'px);top:calc(50% + '+(y-y0)*256+'px)'
        img.onerror=()=>{if(img.isConnected)notice('Tile unavailable · check connectivity and coverage')}
        img.src=url.replace('{x}',(x+count)%count).replace('{y}',y).replace('{z}',zoom)
        layer.append(img)
      }
    }
  }
  const api={
    isStyleLoaded:()=>true,
    addSource(key,opts){
      const layer=document.createElement('div')
      layer.style.cssText='position:absolute;inset:0'
      layers.set(key,layer)
      surface.append(layer)
      render(key,opts.tiles[0])
    },
    getSource:key=>layers.has(key)?{setTiles:urls=>render(key,urls[0])}:null,
    addLayer:opts=>{layers.get(opts.id).style.opacity=opts.paint['raster-opacity']},
    getLayer:key=>layers.has(key),
    removeLayer:key=>layers.get(key).remove(),
    removeSource:key=>layers.delete(key),
    remove:()=>{layers.clear();surface.replaceChildren()}
  }
  api.addSource('base',{tiles:['https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/BlueMarble_ShadedRelief/default/GoogleMapsCompatible_Level8/{z}/{y}/{x}.jpg']})
  notice('Software map · use coordinates to recenter · NASA Blue Marble')
  return api
}
