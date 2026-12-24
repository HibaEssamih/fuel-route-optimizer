// Draw local vectors below routes. No third-party tile requests.
async function drawAtlas(map) {
  map.setMinZoom(3).setMaxZoom(14);
  map.attributionControl.addAttribution('US Census · GeoNames · Route © <a href="https://www.openstreetmap.org/copyright">OSM contributors</a>');
  L.control.scale({metric:false}).addTo(map);
  const pane=map.createPane('atlas');
  pane.style.zIndex=250;
  pane.style.pointerEvents='none';
  const renderer=L.canvas({pane:'atlas',padding:0.25});
  const response=await fetch('/static/atlas.json');
  if(!response.ok) throw Error('Missing map file');
  const [states,roads,cities]=await response.json();
  const common={renderer,interactive:false,pane:'atlas'};
  L.geoJSON(states,{...common,style:{color:'#a4bdb5',weight:1,fillColor:'#f5f5e9',fillOpacity:1}}).addTo(map);
  L.geoJSON(roads,{...common,style:{color:'#dcb174',opacity:.59,weight:1.15}}).addTo(map);
  const labels=L.layerGroup().addTo(map);
  const major='New York|Chicago|Philadelphia|Boston|Washington|Miami|Atlanta|Dallas|Los Angeles|Las Vegas|Houston|Seattle|Portland|San Francisco|Denver|Phoenix|Detroit|Pittsburgh|Cleveland|Toledo|Salt Lake City|Omaha|Austin|Columbus|Kansas City|Minneapolis|Nashville|San Diego|Indianapolis|St. Louis|New Orleans|Buffalo|Baltimore|Charlotte|Memphis|Milwaukee|Tampa|Albuquerque|Oklahoma City|Sacramento|Boise|Spokane|Missoula|Fargo|El Paso|Jacksonville|Little Rock|Billings|Rapid City|Birmingham|Reno|Anchorage|Honolulu'.split('|');
  const rank=a=>major.includes(a[0])?major.indexOf(a[0]):500;
  cities.sort((a,b)=>rank(a)-rank(b));
  function update(){
    labels.clearLayers();
    const placed=[],bounds=map.getBounds(),zoom=map.getZoom();
    for(const city of cities){
      const [name,state,x,y]=city;
      if(zoom<7 && rank(city)===500)break;
      const point=[y,x];
      if(!bounds.contains(point))continue;
      const {x:l,y:t}=map.latLngToContainerPoint(point);
      const width=name.length*7+20;
      if(placed.some(([a,b,w])=>Math.abs(a-l)<(w+width)/2 && Math.abs(b-t)<32))continue;
      placed.push([l,t,width]);
      const text=document.createElement('div');
      text.textContent=name;
      L.marker(point,{pane:'atlas',interactive:false,keyboard:false,icon:L.divIcon({className:'town',html:text,iconSize:[width,18]})}).addTo(labels);
    }
  }
  map.on('moveend',update);update();
}
