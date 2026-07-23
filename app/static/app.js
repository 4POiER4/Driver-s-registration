const state={user:null,drivers:[],vehicles:[],documents:[],waybills:[],notifications:[],edit:null};
const $=s=>document.querySelector(s), $$=s=>document.querySelectorAll(s);
const esc=v=>String(v??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
const labels={ok:'Действует',warning:'Скоро истекает',critical:'Критично',expired:'Просрочено'};
const api=async(url,options={})=>{const r=await fetch('/api'+url,{headers:{'Content-Type':'application/json',...(options.headers||{})},...options});if(r.status===401){showLogin();throw new Error('Требуется авторизация')}const data=await r.json().catch(()=>({}));if(!r.ok){let msg=data.detail||'Ошибка запроса';if(Array.isArray(msg))msg=msg.map(x=>x.msg).join('. ');throw new Error(msg)}return data};
const showLogin=()=>{state.user=null;$('#app').classList.add('hidden');$('#login-screen').classList.remove('hidden')};
const toast=msg=>{const el=$('#toast');el.textContent=msg;el.classList.add('show');setTimeout(()=>el.classList.remove('show'),2500)};
const dateRu=s=>s?new Date(s+'T00:00:00').toLocaleDateString('ru-RU'):'—';

$('#login-form').addEventListener('submit',async e=>{e.preventDefault();$('#login-error').textContent='';const data=Object.fromEntries(new FormData(e.target));try{await api('/auth/login',{method:'POST',body:JSON.stringify(data)});await boot()}catch(err){$('#login-error').textContent=err.message}});
$('#logout').onclick=async()=>{await api('/auth/logout',{method:'POST'});showLogin()};

async function boot(){
  try{state.user=await api('/auth/me')}catch{return}
  $('#login-screen').classList.add('hidden');$('#app').classList.remove('hidden');
  $('#user-name').textContent=state.user.full_name;$('#user-role').textContent=state.user.role==='responsible'?'Ответственный':'Проверяющий';$('#avatar').textContent=state.user.full_name[0];
  const isResponsible=state.user.role==='responsible';
  document.body.classList.toggle('checker',!isResponsible);
  $$('.responsible-only').forEach(x=>x.classList.toggle('hidden',!isResponsible));
  updateClock();
  if(!state.clockTimer)state.clockTimer=setInterval(updateClock,1000);
  const versionBefore=(await api('/system/version')).revision;await loadAll();const versionAfter=(await api('/system/version')).revision;state.serverRevision=versionAfter;if(versionAfter!==versionBefore)await loadAll();
  if(!state.changeTimer)state.changeTimer=setInterval(checkServerChanges,2000);
  if(!state.refreshEventsBound){window.addEventListener('focus',checkServerChanges);document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkServerChanges()});state.refreshEventsBound=true}
}

function updateClock(){
  const now=new Date();
  const date=now.toLocaleDateString('ru-RU',{weekday:'long',day:'numeric',month:'long',year:'numeric'});
  const time=now.toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit',second:'2-digit'});
  $('#today').textContent=`${date} • ${time}`;
}

async function loadAll(){
  if(state.loading)return;state.loading=true;
  try{const [dash,drivers,vehicles,documents,waybills,notifications]=await Promise.all([api('/dashboard'),api('/drivers'),api('/vehicles'),api('/documents'),api('/waybills'),api('/notifications')]);Object.assign(state,{drivers,vehicles,documents,waybills,notifications});renderDashboard(dash);renderDrivers();renderVehicles();renderDocuments();renderWaybills();renderNotifications()}finally{state.loading=false}
}

async function checkServerChanges(){if(!state.user||state.loading||document.hidden||$('#entity-dialog').open)return;try{const current=(await api('/system/version')).revision;if(state.serverRevision===null||state.serverRevision===undefined){state.serverRevision=current;return}if(current!==state.serverRevision){state.serverRevision=current;await loadAll()}}catch{}}

function renderDashboard(d){
  $('#stat-drivers').textContent=d.drivers;$('#stat-vehicles').textContent=d.vehicles;$('#stat-documents').textContent=d.documents;$('#stat-alerts').textContent=d.statuses.warning+d.statuses.critical+d.statuses.expired;
  const total=Math.max(d.documents,1);$('#status-bars').innerHTML=[['ok','Действуют'],['warning','Скоро истекают'],['critical','Критичные'],['expired','Просрочены']].map(([k,l])=>`<div class="bar-row"><div class="bar-label"><span>${l}</span><b>${d.statuses[k]}</b></div><div class="bar-track"><div class="bar-fill fill-${k}" style="width:${d.statuses[k]/total*100}%"></div></div></div>`).join('');
  $('#recent-notifications').innerHTML=noticeHtml(state.notifications.slice(0,4));
  const unread=state.notifications.filter(x=>!x.is_read).length;$('#nav-badge').textContent=unread;$('#nav-badge').classList.toggle('hidden',!unread);
}

function renderDrivers(){
  $('#drivers-body').innerHTML=state.drivers.length?state.drivers.map(x=>`<tr><td><strong>${esc(x.full_name)}</strong></td><td>${esc(x.personnel_number||'—')}</td><td>${esc(x.phone||'—')}</td><td class="actions responsible-only"><button data-edit-driver="${x.id}">Изменить</button><button class="danger" data-delete-driver="${x.id}">Удалить</button></td></tr>`).join(''):'<tr><td colspan="4" class="empty">Водители ещё не добавлены</td></tr>';hideRoleColumns();
}
function renderVehicles(){
  $('#vehicles-body').innerHTML=state.vehicles.length?state.vehicles.map(x=>`<tr><td><strong>${esc(x.registration_number)}</strong></td><td>${esc(x.make_model)}</td><td>${esc(x.vin||'—')}</td><td class="actions responsible-only"><button data-edit-vehicle="${x.id}">Изменить</button><button class="danger" data-delete-vehicle="${x.id}">Удалить</button></td></tr>`).join(''):'<tr><td colspan="4" class="empty">Автомобили ещё не добавлены</td></tr>';hideRoleColumns();
}
function renderWaybills(){
  const typeNames={electric:'Электромобиль',car:'Легковой автомобиль',bus:'Автобус'};
  $('#waybills-body').innerHTML=state.waybills.length?state.waybills.map(x=>`<tr><td><strong>№ ${esc(x.number)}</strong><small>${esc(typeNames[x.waybill_type]||x.waybill_type)} · ${dateRu(x.waybill_date)}${x.period_end&&x.period_end!==x.waybill_date?' — '+dateRu(x.period_end):''}</small></td><td>${esc(x.vehicle_name)}</td><td>${esc(x.driver_name)}</td><td>${x.mileage==null?'—':esc(x.mileage)+' км'}</td><td><a class="btn secondary export-btn" href="/api/waybills/${x.id}/export">Excel / печать</a></td><td class="actions responsible-only"><button data-edit-waybill="${x.id}">Изменить</button><button class="danger" data-delete-waybill="${x.id}">Удалить</button></td></tr>`).join(''):'<tr><td colspan="6" class="empty">Путевые листы ещё не созданы</td></tr>';hideRoleColumns();
}
function renderDocuments(items=state.documents){
  $('#documents-body').innerHTML=items.length?items.map(x=>`<tr><td><strong>${esc(x.type_label)}</strong><small>${esc(x.number||'Без номера')}</small></td><td>${esc(x.subject)}</td><td><strong>${dateRu(x.valid_from)} — ${dateRu(x.valid_until)}</strong><small>${x.days_left<0?`просрочено на ${Math.abs(x.days_left)} дн.`:`осталось ${x.days_left} дн.`}</small></td><td><span class="status status-${x.status}">${labels[x.status]}</span></td><td class="actions responsible-only"><button data-edit-document="${x.id}">Изменить</button><button class="danger" data-delete-document="${x.id}">Удалить</button></td></tr>`).join(''):'<tr><td colspan="5" class="empty">Документы не найдены</td></tr>';hideRoleColumns();
}
function noticeHtml(items){return items.length?items.map(x=>`<div class="notice ${x.is_read?'read':''}" data-notice="${x.id}"><span class="notice-dot fill-${x.level}"></span><div><p>${esc(x.message)}</p><small>${x.is_read?'Прочитано':'Новое уведомление'}</small></div></div>`).join(''):'<div class="empty">Нет уведомлений — все сроки в порядке</div>'}
function renderNotifications(){$('#all-notifications').innerHTML=noticeHtml(state.notifications)}
function hideRoleColumns(){const hidden=state.user?.role!=='responsible';$$('.responsible-only').forEach(x=>x.classList.toggle('hidden',hidden))}

const pageMeta={dashboard:['Обзор','Состояние документов на сегодня'],documents:['Документы','Все контролируемые сроки'],drivers:['Водители','Справочник сотрудников'],vehicles:['Автомобили','Справочник транспорта'],waybills:['Путевые листы','Заполнение и печать путевых листов электромобилей'],notifications:['Уведомления','Сроки, требующие внимания']};
function gotoPage(name){$$('.page').forEach(x=>x.classList.toggle('active',x.id==='page-'+name));$$('.nav-item').forEach(x=>x.classList.toggle('active',x.dataset.page===name));[$('#page-title').textContent,$('#page-subtitle').textContent]=pageMeta[name]}
$$('.nav-item').forEach(x=>x.onclick=()=>gotoPage(x.dataset.page));$$('[data-goto]').forEach(x=>x.onclick=()=>gotoPage(x.dataset.goto));

$('#document-search').oninput=filterDocuments;$('#status-filter').onchange=filterDocuments;
function filterDocuments(){const q=$('#document-search').value.toLowerCase(),s=$('#status-filter').value;renderDocuments(state.documents.filter(x=>(!s||x.status===s)&&(!q||(x.subject+' '+(x.number||'')+' '+x.type_label).toLowerCase().includes(q))))}

$$('[data-add]').forEach(x=>x.onclick=()=>openForm(x.dataset.add));
$$('[data-close]').forEach(x=>x.onclick=()=>$('#entity-dialog').close());
const input=(name,label,value='',type='text',full='')=>`<label class="${full}">${label}<input name="${name}" type="${type}" value="${esc(value)}"></label>`;

function openForm(type,item=null){
  state.edit={type,item};$('#form-error').textContent='';$('#entity-dialog').classList.toggle('wide-dialog',type==='waybill');const title=item?'Изменить':'Добавить';let fields='';
  if(type==='driver'){ $('#dialog-title').textContent=`${title} водителя`;$('#dialog-subtitle').textContent='Персональные данные сотрудника';fields=input('full_name','ФИО *',item?.full_name,'text','full')+input('personnel_number','Табельный номер',item?.personnel_number)+input('phone','Телефон',item?.phone); }
  if(type==='vehicle'){ $('#dialog-title').textContent=`${title} автомобиль`;$('#dialog-subtitle').textContent='Данные транспортного средства';fields=input('registration_number','Государственный номер *',item?.registration_number)+input('make_model','Марка и модель *',item?.make_model)+input('vin','VIN',item?.vin,'text','full'); }
  if(type==='document'){
    $('#dialog-title').textContent=`${title} документ`;$('#dialog-subtitle').textContent='Укажите тип, объект и период действия';
    const t=item?.document_type||'tech_inspection';
    fields=`<label class="full">Тип документа *<select name="document_type" id="doc-type"><option value="tech_inspection">Технический осмотр</option><option value="vehicle_insurance">Страховка автомобиля</option><option value="medical_certificate">Медицинская справка</option><option value="driver_license">Водительское удостоверение</option></select></label><label class="full" id="subject-wrap"></label>${input('number','Номер документа',item?.number)}${input('valid_from','Действует с *',item?.valid_from,'date')}${input('valid_until','Действует по *',item?.valid_until,'date')}<label class="full">Примечание<textarea name="notes">${esc(item?.notes||'')}</textarea></label>`;
    $('#form-fields').innerHTML=fields;$('#doc-type').value=t;$('#doc-type').onchange=()=>renderSubject(item);renderSubject(item);$('#entity-dialog').showModal();return;
  }
  if(type==='waybill'){
    $('#dialog-title').textContent=`${item?'Изменить':'Создать'} путевой лист`;$('#dialog-subtitle').textContent='Транспорт, водитель, показатели эксплуатации и маршруты';
    const driverOptions=state.drivers.map(x=>`<option value="${x.id}" ${x.id===item?.driver_id?'selected':''}>${esc(x.full_name)}</option>`).join('');
    const vehicleOptions=state.vehicles.map(x=>`<option value="${x.id}" ${x.id===item?.vehicle_id?'selected':''}>${esc(x.registration_number+' — '+x.make_model)}</option>`).join('');
    const baseDate=item?.waybill_date||new Date().toISOString().slice(0,10);
    fields=`<label class="full">Тип путевого листа *<select name="waybill_type" id="waybill-type"><option value="electric">Электромобиль</option><option value="car">Легковой служебный автомобиль</option><option value="bus">Автобус</option></select></label>${input('number','Номер путевого листа *',item?.number)}${input('waybill_date','Дата / начало периода *',baseDate,'date')}<div id="fuel-common" class="field-group hidden">${input('period_end','Конец периода *',item?.period_end||baseDate,'date')}</div><label>Водитель *<select name="driver_id" required><option value="">Выберите...</option>${driverOptions}</select></label><label>Транспортное средство *<select name="vehicle_id" required><option value="">Выберите...</option>${vehicleOptions}</select></label><div id="electric-fields" class="field-group">${input('battery_capacity','Ёмкость батареи, кВт/ч *',item?.battery_capacity??60,'number')}${input('departure_time','Время выезда',item?.departure_time,'time')}${input('return_time','Время возвращения',item?.return_time,'time')}${input('odometer_out','Спидометр при выезде',item?.odometer_out,'number')}${input('odometer_in','Спидометр при возвращении',item?.odometer_in,'number')}${input('battery_out_percent','Заряд при выезде, %',item?.battery_out_percent,'number')}${input('battery_out_kwh','Заряд при выезде, кВт/ч',item?.battery_out_kwh,'number')}${input('battery_in_percent','Заряд при возвращении, %',item?.battery_in_percent,'number')}${input('battery_in_kwh','Заряд при возвращении, кВт/ч',item?.battery_in_kwh,'number')}${input('charged_percent','Заряжено, %',item?.charged_percent,'number')}${input('charged_kwh','Заряжено, кВт/ч',item?.charged_kwh,'number')}${input('charging_location','Место зарядки',item?.charging_location)}${input('actual_consumption','Фактический расход, кВт/ч',item?.actual_consumption,'number')}</div><div id="fuel-fields" class="waybill-section hidden"><h3>Эксплуатация и движение топлива (до 15 дней)</h3><div class="daily-row daily-head"><span>№</span><span>Дата</span><span>Выезд</span><span>Возвр.</span><span>Спид. выезд</span><span>Спид. возвр.</span><span>Топл. выезд</span><span>Топл. возвр.</span><span>Заправлено</span><span>По норме</span><span>Фактически</span><span>+/−</span><span></span></div><div id="daily-rows"></div><button type="button" id="add-daily" class="btn secondary">+ Добавить день</button></div><label class="full">Примечание<textarea name="notes">${esc(item?.notes||'')}</textarea></label><div class="waybill-section"><h3 id="trips-title">Выполнение задания</h3><div class="trip-row trip-head"><span>№</span><span>Дата</span><span>Откуда</span><span>Куда</span><span>Пробег</span><span>Заказчик</span><span>Прочие сведения</span><span></span></div><div id="trip-rows"></div><button type="button" id="add-trip" class="btn secondary">+ Добавить маршрут</button></div>`;
    $('#form-fields').innerHTML=fields;$('#waybill-type').value=item?.waybill_type||'electric';$$('#form-fields input[type="number"]').forEach(x=>x.step='0.01');const trips=item?.trips?.length?item.trips:[{trip_date:baseDate,origin:'',destination:'',distance_km:null,customer_name:''}];trips.forEach(addTripRow);(item?.daily_records||[]).forEach(addDailyRow);$('#add-trip').onclick=()=>addTripRow({trip_date:$('[name="waybill_date"]').value});$('#add-daily').onclick=()=>addDailyRow({record_date:$('[name="waybill_date"]').value});$('#waybill-type').onchange=toggleWaybillType;toggleWaybillType();$('#entity-dialog').showModal();return;
  }
  $('#form-fields').innerHTML=fields;$('#entity-dialog').showModal();
}
function renderSubject(item){const vehicle=['tech_inspection','vehicle_insurance'].includes($('#doc-type').value),items=vehicle?state.vehicles:state.drivers,name=vehicle?'vehicle_id':'driver_id',selected=vehicle?item?.vehicle_id:item?.driver_id;$('#subject-wrap').innerHTML=`${vehicle?'Автомобиль':'Водитель'} *<select name="${name}" required><option value="">Выберите...</option>${items.map(x=>`<option value="${x.id}" ${x.id===selected?'selected':''}>${esc(vehicle?x.registration_number+' — '+x.make_model:x.full_name)}</option>`).join('')}</select>`}

function addTripRow(trip={}){const rows=$$('#trip-rows .trip-row'),max=$('#waybill-type')?.value==='electric'?13:22;if(rows.length>=max){toast(`В выбранном шаблоне предусмотрено не более ${max} маршрутов`);return}const row=document.createElement('div');row.className='trip-row';row.innerHTML=`<span>${rows.length+1}</span><input data-trip="trip_date" type="date" value="${esc(trip.trip_date||'')}"><input data-trip="origin" placeholder="Пункт отправления" value="${esc(trip.origin||'')}"><input data-trip="destination" placeholder="Пункт назначения" value="${esc(trip.destination||'')}"><input data-trip="distance_km" type="number" min="0" step="0.01" value="${esc(trip.distance_km??'')}"><input data-trip="customer_name" placeholder="Ф.И.О. заказчика" value="${esc(trip.customer_name||'')}"><input data-trip="calculation_note" placeholder="Место для расчётов" value="${esc(trip.calculation_note||'')}"><button type="button" class="remove-trip">×</button>`;$('#trip-rows').appendChild(row)}

function addDailyRow(record={}){const rows=$$('#daily-rows .daily-row');if(rows.length>=15){toast('В шаблоне предусмотрено не более 15 дней');return}const row=document.createElement('div');row.className='daily-row';const field=(name,type='number',value='')=>`<input data-daily="${name}" type="${type}" ${type==='number'?`${name==='fuel_difference'?'':'min="0" '}step="0.01"`:''} value="${esc(value??'')}">`;row.innerHTML=`<span>${rows.length+1}</span>${field('record_date','date',record.record_date||'')}${field('departure_time','time',record.departure_time)}${field('return_time','time',record.return_time)}${field('odometer_out','number',record.odometer_out)}${field('odometer_in','number',record.odometer_in)}${field('fuel_out_liters','number',record.fuel_out_liters)}${field('fuel_in_liters','number',record.fuel_in_liters)}${field('refueled_liters','number',record.refueled_liters)}${field('normative_consumption','number',record.normative_consumption)}${field('actual_consumption','number',record.actual_consumption)}${field('fuel_difference','number',record.fuel_difference)}<button type="button" class="remove-daily">×</button>`;$('#daily-rows').appendChild(row)}

function toggleWaybillType(){const electric=$('#waybill-type').value==='electric';$('#electric-fields').classList.toggle('hidden',!electric);$('#fuel-common').classList.toggle('hidden',electric);$('#fuel-fields').classList.toggle('hidden',electric);$('#trips-title').textContent=`Выполнение задания (до ${electric?13:22} маршрутов)`;if(!electric&&!$$('#daily-rows .daily-row').length)addDailyRow({record_date:$('[name="waybill_date"]').value})}

$('#entity-form').onsubmit=async e=>{
  e.preventDefault();const {type,item}=state.edit;const fd=new FormData(e.target),data=Object.fromEntries(fd);
  Object.keys(data).forEach(k=>{if(data[k]==='')data[k]=null});if(data.driver_id)data.driver_id=+data.driver_id;if(data.vehicle_id)data.vehicle_id=+data.vehicle_id;
  if(type==='waybill'){
    const numeric=['battery_capacity','odometer_out','odometer_in','battery_out_percent','battery_out_kwh','battery_in_percent','battery_in_kwh','charged_percent','charged_kwh','actual_consumption'];numeric.forEach(k=>{if(data[k]!=null)data[k]=+data[k]});
    data.trips=[...$$('#trip-rows .trip-row')].map(row=>{const value=k=>row.querySelector(`[data-trip="${k}"]`).value;return{trip_date:value('trip_date'),origin:value('origin').trim(),destination:value('destination').trim(),distance_km:value('distance_km')?+value('distance_km'):null,customer_name:value('customer_name').trim()||null,calculation_note:value('calculation_note').trim()||null}}).filter(x=>x.trip_date||x.origin||x.destination);
    const dailyNumber=['odometer_out','odometer_in','fuel_out_liters','fuel_in_liters','refueled_liters','normative_consumption','actual_consumption','fuel_difference'];
    data.daily_records=[...$$('#daily-rows .daily-row')].map(row=>{const value=k=>row.querySelector(`[data-daily="${k}"]`).value,result={record_date:value('record_date'),departure_time:value('departure_time')||null,return_time:value('return_time')||null};dailyNumber.forEach(k=>result[k]=value(k)?+value(k):null);return result}).filter(x=>x.record_date);
    if(data.waybill_type==='electric'){data.period_end=null;data.daily_records=[]}
  }
  const path=type==='driver'?'drivers':type==='vehicle'?'vehicles':type==='waybill'?'waybills':'documents';
  try{await api(`/${path}${item?'/'+item.id:''}`,{method:item?'PUT':'POST',body:JSON.stringify(data)});$('#entity-dialog').close();toast('Данные сохранены');await loadAll()}catch(err){$('#form-error').textContent=err.message}
};

document.addEventListener('click',async e=>{
  const map=[['editDriver','driver','drivers'],['editVehicle','vehicle','vehicles'],['editDocument','document','documents'],['editWaybill','waybill','waybills']];for(const [key,type,list] of map)if(e.target.dataset[key])openForm(type,state[list].find(x=>x.id===+e.target.dataset[key]));
  const dels=[['deleteDriver','drivers'],['deleteVehicle','vehicles'],['deleteDocument','documents'],['deleteWaybill','waybills']];for(const [key,path] of dels)if(e.target.dataset[key]){const historical=['drivers','vehicles'].includes(path),message=historical?'Удалить запись? Данные в старых путевых листах будут сохранены.':'Удалить запись? Связанные данные также будут удалены.';if(confirm(message)){try{await api(`/${path}/${e.target.dataset[key]}`,{method:'DELETE'});toast('Запись удалена');await loadAll()}catch(err){toast(err.message)}}}
  if(e.target.classList.contains('remove-trip')){e.target.closest('.trip-row').remove();$$('#trip-rows .trip-row').forEach((row,index)=>row.firstElementChild.textContent=index+1)}
  if(e.target.classList.contains('remove-daily')){e.target.closest('.daily-row').remove();$$('#daily-rows .daily-row').forEach((row,index)=>row.firstElementChild.textContent=index+1)}
  const notice=e.target.closest('[data-notice]');if(notice){await api(`/notifications/${notice.dataset.notice}/read`,{method:'POST'});await loadAll()}
});
$('#read-all').onclick=async()=>{await api('/notifications/read-all',{method:'POST'});await loadAll();toast('Уведомления прочитаны')};

boot();
