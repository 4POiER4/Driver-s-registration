const state={user:null,drivers:[],vehicles:[],documents:[],notifications:[],edit:null};
const $=s=>document.querySelector(s), $$=s=>document.querySelectorAll(s);
const esc=v=>String(v??'').replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));
const labels={ok:'Действует',warning:'Скоро истекает',critical:'Критично',expired:'Просрочено'};
const api=async(url,options={})=>{const r=await fetch('/api'+url,{headers:{'Content-Type':'application/json',...(options.headers||{})},...options});if(r.status===401){showLogin();throw new Error('Требуется авторизация')}const data=await r.json().catch(()=>({}));if(!r.ok){let msg=data.detail||'Ошибка запроса';if(Array.isArray(msg))msg=msg.map(x=>x.msg).join('. ');throw new Error(msg)}return data};
const showLogin=()=>{$('#app').classList.add('hidden');$('#login-screen').classList.remove('hidden')};
const toast=msg=>{const el=$('#toast');el.textContent=msg;el.classList.add('show');setTimeout(()=>el.classList.remove('show'),2500)};
const dateRu=s=>s?new Date(s+'T00:00:00').toLocaleDateString('ru-RU'):'—';

$('#login-form').addEventListener('submit',async e=>{e.preventDefault();$('#login-error').textContent='';const data=Object.fromEntries(new FormData(e.target));try{await api('/auth/login',{method:'POST',body:JSON.stringify(data)});await boot()}catch(err){$('#login-error').textContent=err.message}});
$('#logout').onclick=async()=>{await api('/auth/logout',{method:'POST'});showLogin()};

async function boot(){
  try{state.user=await api('/auth/me')}catch{return}
  $('#login-screen').classList.add('hidden');$('#app').classList.remove('hidden');
  $('#user-name').textContent=state.user.full_name;$('#user-role').textContent=state.user.role==='responsible'?'Ответственный':'Проверяющий';$('#avatar').textContent=state.user.full_name[0];
  document.body.classList.toggle('checker',state.user.role!=='responsible');
  if(state.user.role!=='responsible')$$('.responsible-only').forEach(x=>x.classList.add('hidden'));
  updateClock();
  if(!state.clockTimer)state.clockTimer=setInterval(updateClock,1000);
  await loadAll();
}

function updateClock(){
  const now=new Date();
  const date=now.toLocaleDateString('ru-RU',{weekday:'long',day:'numeric',month:'long',year:'numeric'});
  const time=now.toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit',second:'2-digit'});
  $('#today').textContent=`${date} • ${time}`;
}

async function loadAll(){
  const [dash,drivers,vehicles,documents,notifications]=await Promise.all([api('/dashboard'),api('/drivers'),api('/vehicles'),api('/documents'),api('/notifications')]);
  Object.assign(state,{drivers,vehicles,documents,notifications});renderDashboard(dash);renderDrivers();renderVehicles();renderDocuments();renderNotifications();
}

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
function renderDocuments(items=state.documents){
  $('#documents-body').innerHTML=items.length?items.map(x=>`<tr><td><strong>${esc(x.type_label)}</strong><small>${esc(x.number||'Без номера')}</small></td><td>${esc(x.subject)}</td><td><strong>${dateRu(x.valid_from)} — ${dateRu(x.valid_until)}</strong><small>${x.days_left<0?`просрочено на ${Math.abs(x.days_left)} дн.`:`осталось ${x.days_left} дн.`}</small></td><td><span class="status status-${x.status}">${labels[x.status]}</span></td><td class="actions responsible-only"><button data-edit-document="${x.id}">Изменить</button><button class="danger" data-delete-document="${x.id}">Удалить</button></td></tr>`).join(''):'<tr><td colspan="5" class="empty">Документы не найдены</td></tr>';hideRoleColumns();
}
function noticeHtml(items){return items.length?items.map(x=>`<div class="notice ${x.is_read?'read':''}" data-notice="${x.id}"><span class="notice-dot fill-${x.level}"></span><div><p>${esc(x.message)}</p><small>${x.is_read?'Прочитано':'Новое уведомление'}</small></div></div>`).join(''):'<div class="empty">Нет уведомлений — все сроки в порядке</div>'}
function renderNotifications(){$('#all-notifications').innerHTML=noticeHtml(state.notifications)}
function hideRoleColumns(){if(state.user?.role!=='responsible')$$('.responsible-only').forEach(x=>x.classList.add('hidden'))}

const pageMeta={dashboard:['Обзор','Состояние документов на сегодня'],documents:['Документы','Все контролируемые сроки'],drivers:['Водители','Справочник сотрудников'],vehicles:['Автомобили','Справочник транспорта'],notifications:['Уведомления','Сроки, требующие внимания']};
function gotoPage(name){$$('.page').forEach(x=>x.classList.toggle('active',x.id==='page-'+name));$$('.nav-item').forEach(x=>x.classList.toggle('active',x.dataset.page===name));[$('#page-title').textContent,$('#page-subtitle').textContent]=pageMeta[name]}
$$('.nav-item').forEach(x=>x.onclick=()=>gotoPage(x.dataset.page));$$('[data-goto]').forEach(x=>x.onclick=()=>gotoPage(x.dataset.goto));

$('#document-search').oninput=filterDocuments;$('#status-filter').onchange=filterDocuments;
function filterDocuments(){const q=$('#document-search').value.toLowerCase(),s=$('#status-filter').value;renderDocuments(state.documents.filter(x=>(!s||x.status===s)&&(!q||(x.subject+' '+(x.number||'')+' '+x.type_label).toLowerCase().includes(q))))}

$$('[data-add]').forEach(x=>x.onclick=()=>openForm(x.dataset.add));
$$('[data-close]').forEach(x=>x.onclick=()=>$('#entity-dialog').close());
const input=(name,label,value='',type='text',full='')=>`<label class="${full}">${label}<input name="${name}" type="${type}" value="${esc(value)}"></label>`;

function openForm(type,item=null){
  state.edit={type,item};$('#form-error').textContent='';const title=item?'Изменить':'Добавить';let fields='';
  if(type==='driver'){ $('#dialog-title').textContent=`${title} водителя`;$('#dialog-subtitle').textContent='Персональные данные сотрудника';fields=input('full_name','ФИО *',item?.full_name,'text','full')+input('personnel_number','Табельный номер',item?.personnel_number)+input('phone','Телефон',item?.phone); }
  if(type==='vehicle'){ $('#dialog-title').textContent=`${title} автомобиль`;$('#dialog-subtitle').textContent='Данные транспортного средства';fields=input('registration_number','Государственный номер *',item?.registration_number)+input('make_model','Марка и модель *',item?.make_model)+input('vin','VIN',item?.vin,'text','full'); }
  if(type==='document'){
    $('#dialog-title').textContent=`${title} документ`;$('#dialog-subtitle').textContent='Укажите тип, объект и период действия';
    const t=item?.document_type||'tech_inspection';
    fields=`<label class="full">Тип документа *<select name="document_type" id="doc-type"><option value="tech_inspection">Технический осмотр</option><option value="vehicle_insurance">Страховка автомобиля</option><option value="medical_certificate">Медицинская справка</option><option value="driver_license">Водительское удостоверение</option></select></label><label class="full" id="subject-wrap"></label>${input('number','Номер документа',item?.number)}${input('valid_from','Действует с *',item?.valid_from,'date')}${input('valid_until','Действует по *',item?.valid_until,'date')}<label class="full">Примечание<textarea name="notes">${esc(item?.notes||'')}</textarea></label>`;
    $('#form-fields').innerHTML=fields;$('#doc-type').value=t;$('#doc-type').onchange=()=>renderSubject(item);renderSubject(item);$('#entity-dialog').showModal();return;
  }
  $('#form-fields').innerHTML=fields;$('#entity-dialog').showModal();
}
function renderSubject(item){const vehicle=['tech_inspection','vehicle_insurance'].includes($('#doc-type').value),items=vehicle?state.vehicles:state.drivers,name=vehicle?'vehicle_id':'driver_id',selected=vehicle?item?.vehicle_id:item?.driver_id;$('#subject-wrap').innerHTML=`${vehicle?'Автомобиль':'Водитель'} *<select name="${name}" required><option value="">Выберите...</option>${items.map(x=>`<option value="${x.id}" ${x.id===selected?'selected':''}>${esc(vehicle?x.registration_number+' — '+x.make_model:x.full_name)}</option>`).join('')}</select>`}

$('#entity-form').onsubmit=async e=>{e.preventDefault();const {type,item}=state.edit;const fd=new FormData(e.target),data=Object.fromEntries(fd);Object.keys(data).forEach(k=>{if(data[k]==='')data[k]=null});if(data.driver_id)data.driver_id=+data.driver_id;if(data.vehicle_id)data.vehicle_id=+data.vehicle_id;try{await api(`/${type==='driver'?'drivers':type==='vehicle'?'vehicles':'documents'}${item?'/'+item.id:''}`,{method:item?'PUT':'POST',body:JSON.stringify(data)});$('#entity-dialog').close();toast('Данные сохранены');await loadAll()}catch(err){$('#form-error').textContent=err.message}};

document.addEventListener('click',async e=>{
  const map=[['editDriver','driver','drivers'],['editVehicle','vehicle','vehicles'],['editDocument','document','documents']];for(const [key,type,list] of map)if(e.target.dataset[key])openForm(type,state[list].find(x=>x.id===+e.target.dataset[key]));
  const dels=[['deleteDriver','drivers'],['deleteVehicle','vehicles'],['deleteDocument','documents']];for(const [key,path] of dels)if(e.target.dataset[key]&&confirm('Удалить запись? Связанные данные также будут удалены.')){try{await api(`/${path}/${e.target.dataset[key]}`,{method:'DELETE'});toast('Запись удалена');await loadAll()}catch(err){toast(err.message)}}
  const notice=e.target.closest('[data-notice]');if(notice){await api(`/notifications/${notice.dataset.notice}/read`,{method:'POST'});await loadAll()}
});
$('#read-all').onclick=async()=>{await api('/notifications/read-all',{method:'POST'});await loadAll();toast('Уведомления прочитаны')};

boot();
