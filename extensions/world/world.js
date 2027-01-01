import {raster} from './raster.js'
import {software} from './software.js'
import Globe from 'globe.gl'
import {SRGBColorSpace} from 'three'
import maplibre from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import texture from './node_modules/three-globe/example/img/earth-blue-marble.jpg'
import {observations} from './frames.mjs'
const el=id=>document.getElementById(id)
const surface=el('surface'), frame=el('frame'), play=el('play')
const note=t=>{el('notice').textContent=t}
let clean,earth,map,frames=[],timer,epoch=0,view='globe',pos={lat:21.49,lng:86.93}
function stop(){clearInterval(timer);timer=null;play.textContent='Play'}
function reset(){
  if(clean){clean();clean=null}epoch++;stop();frame.disabled=play.disabled=true
  if(earth){earth.pauseAnimation();earth._destructor();earth=null}
  if(map){map.remove();map=null}
  surface.replaceChildren()
}
function spin(){
  if(!earth)return
  if(document.hidden)earth.pauseAnimation()
  else earth.resumeAnimation()
}
function showEarth(){
  reset(); view='globe'
  try{
    earth=new Globe(surface,{animateIn:false,rendererConfig:{antialias:false}})
      .width(surface.clientWidth).height(surface.clientHeight)
      .backgroundColor('#0b1219').globeImageUrl(texture).atmosphereColor('#94cffa')
      .pointOfView({...pos,altitude:1.75}).pointsData([pos])
      .pointAltitude(0.04).pointColor(()=> '#ffca72').pointRadius(0.7)
      .onGlobeClick(({lat,lng})=>{el('lat').value=lat.toFixed(3);el('lon').value=lng.toFixed(3);locate()})
    earth.renderer().outputColorSpace=SRGBColorSpace
    earth.renderer().setPixelRatio(1)
    earth.controls().autoRotate=location.hash!=='#still'&&!matchMedia('(prefers-reduced-motion: reduce)').matches
    earth.controls().autoRotateSpeed=0.36
    earth.controls().addEventListener('start',()=>{if(earth)earth.controls().autoRotate=false})
    note('Drag to rotate · Click to select · Initial view is Balasore, not GPS')
  }catch{earth=null;clean=software(surface,texture,pos,location.hash==="#still"||matchMedia("(prefers-reduced-motion: reduce)").matches);note("Software globe · drag to rotate · initial view is Balasore")}
}
function satellite(){
  reset(); view='map'
  try{
    map=new maplibre.Map({container:surface,center:[pos.lng,pos.lat],zoom:6,maxZoom:7,
      attributionControl:false,style:{version:8,sources:{base:{type:'raster',tileSize:256,
        tiles:['https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/BlueMarble_ShadedRelief/default/GoogleMapsCompatible_Level8/{z}/{y}/{x}.jpg']}},
      layers:[{id:'base',type:'raster',source:'base'}]}})
    map.addControl(new maplibre.NavigationControl())
    new maplibre.Marker({color:'#ffc873'}).setLngLat([pos.lng,pos.lat]).addTo(map)
    map.on('error',()=>{stop();note('Map or radar tiles unavailable. No conditions inferred.')})
    note('NASA Blue Marble · static imagery · Select Load radar for observations')
  }catch{map=raster(surface,pos,note)}
}
function locate(){
  const lat=el('lat').valueAsNumber,lng=el('lon').valueAsNumber
  if(!(Math.abs(lat)<=85&&Math.abs(lng)<=180))return note('Choose latitude ±85 and longitude ±180.')
  pos={lat,lng}
  if(view==='map')satellite()
  else if(clean)showEarth();else if(earth){earth.controls().autoRotate=false;earth.pointsData([pos]).pointOfView({...pos,altitude:1.1},500)}
}
function paint(){
  const f=frames[Number(frame.value)]
  if(!f||!map)return
  const url='https://tilecache.rainviewer.com'+f.path+'/256/{z}/{x}/{y}/2/1_1.png'
  if(map.getSource('radar'))map.getSource('radar').setTiles([url])
  else{
    map.addSource('radar',{type:'raster',tiles:[url],tileSize:256,maxzoom:7})
    map.addLayer({id:'radar',type:'raster',source:'radar',paint:{'raster-opacity':0.8,'raster-fade-duration':0}})
  }
  note(new Date(f.time*1000).toLocaleString()+' · Radar observation · dark mask = no coverage')
}
async function radar(){
  if(!map)satellite()
  if(!map)return
  const current=++epoch
  stop();frame.disabled=play.disabled=true
  note('Checking radar observation times…')
  try{
    const res=await fetch('https://api.rainviewer.com/public/weather-maps.json',{credentials:'omit',signal:AbortSignal.timeout(10000)})
    if(!res.ok)throw Error()
    const history=observations(await res.json())
    if(current!==epoch)return
    if(!history.length)throw Error()
    const render=()=>{
      if(current!==epoch)return
      frames=history;frame.max=frame.value=frames.length-1
      frame.disabled=false;play.disabled=frames.length<2
      paint()
      if(!map.getSource('coverage')){
        map.addSource('coverage',{type:'raster',tileSize:256,tiles:['https://tilecache.rainviewer.com/v2/coverage/0/256/{z}/{x}/{y}/0/0_0.png']})
        map.addLayer({id:'coverage',type:'raster',source:'coverage',paint:{'raster-opacity':0.63}})
      }
    }
    if(map.isStyleLoaded()||map.loaded?.())render();else map.once('idle',render)
  }catch{if(current===epoch){if(map.getLayer('radar'))map.removeLayer('radar');if(map.getSource('radar'))map.removeSource('radar');note('Recent radar unavailable. No conditions inferred.')}}
}
el('globe').onclick=showEarth;el('map').onclick=satellite;el('go').onclick=locate
el('radar').onclick=radar;frame.oninput=()=>{stop();paint()}
play.onclick=()=>{if(timer)return stop();play.textContent='Pause';timer=setInterval(()=>{frame.value=(+frame.value+1)%frames.length;paint()},1600)}
document.onvisibilitychange=()=>{if(document.hidden)stop();spin()}
window.onresize=()=>{if(earth)earth.width(surface.clientWidth).height(surface.clientHeight)}
showEarth()
