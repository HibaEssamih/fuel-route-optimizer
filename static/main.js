const $=id=>document.getElementById(id),map=L.map('map').setView([39,-97],4),layer=L.featureGroup().addTo(map)
drawAtlas(map).catch(()=>{$("msg").textContent="Map assets unavailable. Check static files."})
const api='/api/v1/routes/',fixed=document.body.dataset.id
fetch('/api/v1/ready/').then(r=>$('health').textContent=r.ok?'● API online':'Offline').catch(()=>$('health').textContent='Offline')
function el(parent,tag,text,cls=''){let node=document.createElement(tag);node.textContent=text;node.className=cls;parent.append(node);return node}
function pin(p,label,cls,info){
 return L.marker([p.latitude,p.longitude],{icon:L.divIcon({className:'pin '+cls,html:String(label),iconSize:[32,32]})}).addTo(layer).bindPopup(el(document.createDocumentFragment(),'div',info))
}
async function get(url,opts){
 const r=await fetch(url,opts),v=await r.json()
 if(v.error?.code==='INSUFFICIENT_STATION_DATA')throw Error('No verified fuel plan for this route. Import stations with coordinates, or choose a route with more station coverage.');if(!r.ok)throw Error(v.error?.message||'Could not retrieve route.')
 return v
}
async function run(payload){
 const result=$('result'),msg=$('msg')
 document.querySelectorAll('form button').forEach(b=>b.disabled=true)
 result.replaceChildren();layer.clearLayers();msg.textContent='Loading route…'
 try{
 const t=await (fixed?get(api+fixed+'/'):get(api+'optimize/',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}))
 const g=await get(t.map.geojson_url),s=t.summary,r=t.route
 msg.className='warn'
 msg.textContent=(t.metadata.demo?'Sample stations and prices · recorded route. ':'')+(t.metadata.demo?'':t.metadata.candidate_count+' candidates · '+t.metadata.matched_stations+' of '+t.metadata.total_stations+' US stations mapped. ')+'Station access and truck restrictions unverified. Detours excluded.'
 let line=L.geoJSON(g.features[0],{color:'#2467d7',weight:5}).addTo(layer)
 map.fitBounds(line.getBounds(),{padding:[36,36]})
 pin(r.start,'A','start',r.start.name);pin(r.finish,'B','end',r.finish.name)
 el(result,'h2',r.start.name+' → '+r.finish.name)
 const box=el(result,'div','Fuel purchases · USD','summary')
 el(box,'b','$'+s.total_fuel_cost)
 el(box,'div',s.total_distance_miles.toFixed(1)+' mi · '+r.duration_formatted+' · '+s.total_refueling_stops+(s.total_refueling_stops===1?' stop':' stops'))
 el(box,'p',s.total_fuel_purchased_gallons.toFixed(2)+' gal bought · '+s.total_fuel_consumed_gallons.toFixed(2)+' gal used. Starting '+t.vehicle.initial_fuel_gallons+' gal prepaid.')
 el(result,'a','Open saved map ↗').href=t.map.url
 if(!t.fuel_stops.length)el(result,'p','No fuel stop required.')
 for(const p of t.fuel_stops){
 let title=p.stop_number+'. '+p.station_name+' · '+p.city+', '+p.state
 let info=p.gallons_to_purchase.toFixed(2)+' gal at $'+Number(p.price_per_gallon)+'/gal · $'+p.purchase_cost
 let card=el(result,'button',title,'card')
 el(card,'p','Mile '+p.distance_from_start_miles.toFixed(1)+' · Arrive with '+p.fuel_on_arrival_gallons.toFixed(2)+' gal')
 el(card,'span',info);el(card,'p',p.reason+' Range '+p.remaining_range_miles.toFixed(1)+' mi.')
 let m=pin(p,p.stop_number,'',title+' — '+info)
 card.onclick=()=>{map.setView(m.getLatLng(),11);m.openPopup()}
 m.on('popupopen',()=>{document.querySelectorAll('.card').forEach(c=>c.classList.remove('active'));card.classList.add('active');card.scrollIntoView({block:'nearest'})})
 }
 }catch(e){msg.textContent=e.message}
 finally{document.querySelectorAll('form button').forEach(b=>b.disabled=false)}
}
$('plan').onsubmit=e=>{e.preventDefault();run({start:$('origin').value,finish:$('destination').value,initial_fuel_gallons:$('fuel').value})}
$('demo').onclick=()=>{$('plan').reset();$('destination').value='Los Angeles, CA';$('plan').requestSubmit()}
$('swap').onclick=()=>{[$('origin').value,$('destination').value]=[$('destination').value,$('origin').value]}
$('clearTrip').onclick=()=>location.assign('/')
if(fixed){$('plan').hidden=true;run()}
