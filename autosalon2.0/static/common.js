(function(){
const A={},$=A.$=i=>document.getElementById(i);
const ROLE=A.ROLE={admin:"Адміністратор",manager:"Менеджер",accountant:"Бухгалтер",director:"Керівник"};
const ALL="admin manager accountant director";
const NAV=[["index","Головна",ALL],["catalog","Каталог автомобілів",ALL],["clients","Клієнти","admin manager director"],["sales","Продажі",ALL],
 ["testdrives","Тест-драйви","admin manager director"],["reports","Звіти","admin accountant director"],["settings","Налаштування",ALL]];
const I={index:'<path d="M3 11l9-8 9 8v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z"/>',catalog:'<path d="M3 13l2-6h14l2 6v5h-3v-2H6v2H3z"/><circle cx="7.5" cy="14.5" r="1"/><circle cx="16.5" cy="14.5" r="1"/>',clients:'<circle cx="9" cy="8" r="3.5"/><path d="M2 20c0-4 3-6 7-6s7 2 7 6M17 5a3.5 3.5 0 0 1 0 6.5M22 20c0-3-1.5-4.8-4-5.5"/>',sales:'<path d="M4 4h16v16l-3-2-3 2-2-2-2 2-3-2-3 2z"/><path d="M8 9h8M8 13h5"/>',testdrives:'<circle cx="12" cy="12" r="9"/><path d="M12 12l4-3M5 15h2M17 15h2M12 3v2"/>',reports:'<path d="M4 20V6M10 20V10M16 20v-6M22 20H2"/>',settings:'<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>'};
const svg=n=>`<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${I[n]}</svg>`;
A.user=JSON.parse(localStorage.getItem("usr")||"null");A.tok=localStorage.getItem("tok")||"";
const page=document.body.dataset.page;
if(!A.user){location.replace("/login.html")}else{const n=NAV.find(x=>x[0]==page);if(n&&!n[2].includes(A.user.role))location.replace("/index.html")}
A.esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const esc=A.esc;
A.money=n=>"$"+Math.round(n).toLocaleString("uk-UA");
A.date=s=>s?s.slice(0,10).split("-").reverse().join(".")+(s.length>10?" "+s.slice(11,16):""):"";
A.CST={available:"У наявності",reserved:"Зарезервований",sold:"Проданий"};
A.pill=(t,c="")=>`<span class="pill ${c}">${esc(t)}</span>`;
A.tdPill=s=>A.pill(s,{"Заплановано":"","Підтверджено":"g","Завершено":"o","Скасовано":"r"}[s]);
A.toast=t=>{let e=$("toast");if(!e){e=document.createElement("div");e.id="toast";document.body.appendChild(e)}e.textContent=t;e.classList.add("on");clearTimeout(e.t);e.t=setTimeout(()=>e.classList.remove("on"),2600)};
A.api=async(u,o={})=>{const r=await fetch(u,{...o,headers:{"Content-Type":"application/json",Authorization:A.tok}});
 if(r.status==401&&A.user){localStorage.clear();location.replace("/login.html");throw new Error("Сесію завершено")}
 if(r.status==204)return null;const d=await r.json().catch(()=>({}));
 if(!r.ok)throw new Error(typeof d.detail=="string"?d.detail:"Перевірте правильність заповнення полів");return d};
A.bars=(items,money=true)=>{const m=Math.max(1,...items.map(i=>i[1]));return items.length?items.map(i=>`<div class="br"><span>${esc(i[0])}</span><i style="width:${i[1]/m*100}%"></i><em>${money?A.money(i[1]):i[1]}</em></div>`).join(""):'<p style="color:var(--mut)">Даних немає</p>'};
A.modal=h=>{const o=document.createElement("div");o.className="ov on";o.innerHTML='<div class="md">'+h+'</div>';document.body.appendChild(o);o.addEventListener("mousedown",e=>{if(e.target==o)o.remove()});return o};
A.confirm=t=>new Promise(r=>{const o=A.modal(`<h2>Підтвердіть дію</h2><p style="color:var(--mut)">${esc(t)}</p><div class="ft"><button class="btn" id="n">Скасувати</button><button class="btn d" id="y">Підтвердити</button></div>`);
 o.firstChild.classList.add("sm");o.querySelector("#n").onclick=()=>{o.remove();r(false)};o.querySelector("#y").onclick=()=>{o.remove();r(true)}});
if(A.user){
 if($("nav"))$("nav").innerHTML='<div class="logo">AutoSalon</div>'+NAV.filter(n=>n[2].includes(A.user.role)).map(n=>`<a href="/${n[0]}.html" class="${n[0]==page?"on":""}">${svg(n[0])}<span>${n[1]}</span></a>`).join("");
 if($("usr")){$("usr").innerHTML=`<div class="ava">${esc(A.user.full_name[0])}</div><div>${esc(A.user.full_name)}<small>${ROLE[A.user.role]}</small></div><button class="btn" id="out">Вийти</button>`;
  $("out").onclick=()=>{localStorage.clear();location.href="/login.html"}}
}
// Універсальна сторінка зі списком і CRUD
A.crud=async cfg=>{
 const root=$(cfg.root||"app"),opts={};let rows=[];
 for(const f of cfg.fields)if(f.src&&cfg.write)opts[f.k]=(await A.api(f.src)).filter(f.filter||(()=>1)).map(f.map);
 root.innerHTML=`<div class="bar"><input id="s${root.id}" placeholder="Пошук…" style="max-width:320px"><span id="n${root.id}"></span>${cfg.write?`<button class="btn p" id="a${root.id}">+ ${cfg.addLabel}</button>`:""}</div>
 <div class="tw"><table><thead><tr>${cfg.cols.map(c=>`<th>${c[1]}</th>`).join("")}<th></th></tr></thead><tbody></tbody></table></div>`;
 const tb=root.querySelector("tbody"),S=$("s"+root.id);
 const draw=()=>{const q=S.value.toLowerCase(),r=rows.filter(x=>JSON.stringify(x).toLowerCase().includes(q));$("n"+root.id).textContent="Записів: "+r.length;
  tb.innerHTML=r.length?r.map(x=>`<tr>${cfg.cols.map(c=>`<td>${c[2]?c[2](x[c[0]],x):esc(x[c[0]])}</td>`).join("")}<td class="ac">${cfg.edit&&cfg.write?`<button class="btn" data-e="${x.id}">Редагувати</button>`:""}${cfg.remove?`<button class="btn d" data-d="${x.id}">Видалити</button>`:""}</td></tr>`).join(""):`<tr><td colspan="${cfg.cols.length+1}" class="empty2">Записів немає</td></tr>`};
 const load=async()=>{rows=await A.api(cfg.url);draw()};
 const input=(f,row)=>{const v=row?row[f.k]:(typeof f.def=="function"?f.def():f.def??"");
  if(f.type=="select"||f.src){const o=f.opts||opts[f.k]||[];return`<select name="${f.k}">${o.map(x=>`<option value="${esc(x[0])}" ${String(x[0])==String(v)?"selected":""}>${esc(x[1])}</option>`).join("")}</select>`}
  if(f.type=="textarea")return`<textarea name="${f.k}" rows="3">${esc(v)}</textarea>`;
  if(f.type=="checkbox")return`<input type="checkbox" name="${f.k}" ${v?"checked":""} style="width:auto">`;
  return`<input name="${f.k}" type="${f.type||"text"}" value="${f.type=="password"?"":esc(v)}" ${f.req||(f.reqNew&&!row)?"required":""} ${f.attrs||""} ${f.type=="password"&&row?'placeholder="Залиште порожнім, щоб не змінювати"':""}>`};
 const form=row=>{const o=A.modal(`<form novalidate><h2>${row?cfg.editLabel:cfg.addLabel}</h2><div class="fg">${cfg.fields.map(f=>`<div class="${f.wide?"w":""}"><label>${f.t}${f.req||(f.reqNew&&!row)?" *":""}</label>${input(f,row)}</div>`).join("")}</div><div class="err"></div><div class="ft"><button type="button" class="btn" data-x>Скасувати</button><button class="btn p">Зберегти</button></div></form>`);
  const fm=o.querySelector("form");o.querySelector("[data-x]").onclick=()=>o.remove();
  fm.onsubmit=async e=>{e.preventDefault();if(!fm.checkValidity()){fm.reportValidity();return}const p={};
   for(const f of cfg.fields){const el=fm.elements[f.k];let v=f.type=="checkbox"?el.checked:el.value;
    if(f.type=="password"&&!v&&row)continue;if(f.num||f.src)v=Number(v);if(f.type=="password"&&!v)continue;p[f.k]=v}
   try{await A.api(cfg.url+(row?"/"+row.id:""),{method:row?"PUT":"POST",body:JSON.stringify(p)});o.remove();A.toast(row?"Зміни збережено":"Запис додано");await load()}
   catch(x){o.querySelector(".err").textContent=x.message}}};
 root.addEventListener("click",async e=>{const t=e.target;
  if(t.id=="a"+root.id)form(null);
  if(t.dataset.e)form(rows.find(x=>x.id==t.dataset.e));
  if(t.dataset.d&&await A.confirm("Видалити запис №"+t.dataset.d+"? Дію неможливо скасувати.")){try{await A.api(cfg.url+"/"+t.dataset.d,{method:"DELETE"});A.toast("Запис видалено");await load()}catch(x){A.toast(x.message)}}});
 S.oninput=draw;await load()};
window.A=A})();
