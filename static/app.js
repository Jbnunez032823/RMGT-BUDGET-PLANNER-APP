/* RMGT Budget Planner — no build tool, CDN, or frontend dependency required. */
const S={token:sessionStorage.getItem('rmgt_token')||'',user:null,year:2027,sbu:1,month:1,view:'overview',version:'ORIGINAL_BUDGET',boot:null,detail:null,report:null,forecast:null,audit:null,ws:null,busy:false};
const MONTHS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
const HEADINGS={overview:'Executive overview',setup:'Set up assumptions',refresh:'Refresh data',build:'Build the budget',reports:'Performance reports',approval:'QC & release',forecast:'Forecast laboratory',consolidation:'Group consolidation',audit:'Audit history',dictionary:'Budget Dictionary'};
const ICONS={HOTEL:'H',RESTAURANT:'R',CAFE:'C',LAUNDRY:'L',COMMISSARY:'P',DORMTEL:'D'};
const STAGES=['SET_UP','REFRESH','BUILD','REVIEW','RELEASED'];const STAGE_LABEL=['Set up','Refresh','Build','Review','Release'];
const $=(id)=>document.getElementById(id);
const esc=v=>String(v??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));
const money=n=>'₱'+Number(n||0).toLocaleString('en-PH',{maximumFractionDigits:2,minimumFractionDigits:2});
const compact=n=>'₱'+(Math.abs(+n)>=1e6?(+n/1e6).toFixed(2)+'M':Math.abs(+n)>=1e3?(+n/1e3).toFixed(1)+'K':(+n||0).toFixed(2));
const pct=n=>(+n||0).toFixed(1)+'%';const num=n=>Number(n||0).toLocaleString('en-PH',{maximumFractionDigits:1});
const currentUnit=()=>S.boot?.units.find(x=>x.id===+S.sbu);
const isAdmin=()=>S.user?.role==='ADMIN';const canManage=()=>['ADMIN','GM'].includes(S.user?.role);
const emptyMsg=(msg='No records yet')=>`<div class="empty"><b>${esc(msg)}</b>Use the setup and build screens to populate a plan.</div>`;
const stageTag=stage=>`<span class="tag ${stage==='RELEASED'?'green':stage==='REVIEW'?'orange':stage==='SET_UP'?'gray':''}">${esc(stage==='RELEASED'?'Released':stage?.replace('_',' ')||'Not created')}</span>`;
const b=(title,description,actions='')=>`<div class="page-head"><div><span class="eyebrow">RMGT FINANCIAL WORKSPACE / ${S.year}</span><h1>${title}</h1><p>${description}</p></div><div class="head-actions">${actions}</div></div>`;
const panel=(title,content,caption='',actions='')=>`<section class="panel"><div class="panel-head"><div><h3>${title}</h3>${caption?`<p>${caption}</p>`:''}</div>${actions}</div><div class="panel-body">${content}</div></section>`;
const stat=(name,value,foot='',color='')=>`<div class="stat ${color}"><div class="stat-label">${name}</div><div class="stat-value">${value}</div><div class="stat-foot">${foot}</div></div>`;
const field=(key,label,val,help='',type='number',extra='')=>`<label class="field">${label}<input name="${key}" type="${type}" ${type==='number'?'step="any"':''} value="${esc(val??0)}" ${extra}>${help?`<span class="field-hint">${help}</span>`:''}</label>`;
function toast(message,error=false){const el=$('toast');el.textContent=message;el.className='toast show'+(error?' error':'');clearTimeout(toast.timer);toast.timer=setTimeout(()=>el.className='toast',4100)}
async function api(path,method='GET',payload=null,opts={}){
 const headers={Authorization:`Bearer ${S.token}`};if(payload!==null)headers['Content-Type']='application/json';
 let response;
 try{response=await fetch(path,{method,headers,body:payload===null?undefined:JSON.stringify(payload)});}catch(e){throw new Error('The server is temporarily unreachable. Check your internet connection and try again.');}
 if(!response.ok){let out={};try{out=await response.json()}catch{};if(response.status===401){if(!opts.noSignout){S.token='';sessionStorage.removeItem('rmgt_token');showLogin();}}throw new Error(typeof out.detail==='string'?out.detail:('Request failed ('+response.status+')'));}
 return opts.raw?response:response.json();
}
function showLogin(){$('login').classList.remove('hidden');$('workspace').classList.add('hidden');if(S.ws){const ws=S.ws;S.ws=null;ws.close();}}
function showWorkspace(){$('login').classList.add('hidden');$('workspace').classList.remove('hidden');}
async function startBudgeting(){
 if(S.token.startsWith('guest_')){try{await api('/api/me','GET',null,{noSignout:true});await initialize();return;}catch{S.token='';sessionStorage.removeItem('rmgt_token');}}
 const v=await api('/api/guest','POST',null,{noSignout:true});S.token=v.token;sessionStorage.setItem('rmgt_token',v.token);await initialize();
}
async function initialize(){
 S.user=await api('/api/me');if(S.user.sbu_id)S.sbu=S.user.sbu_id;$('year-select').innerHTML=Array.from({length:16},(_,i)=>`<option value="${2025+i}">${2025+i}</option>`).join('');showWorkspace();connectWebSocket();await refresh();
}
function connectWebSocket(){if(S.ws)try{S.ws.close()}catch{};
 const protocol=location.protocol==='https:'?'wss':'ws';const ws=new WebSocket(`${protocol}://${location.host}/ws?token=${encodeURIComponent(S.token)}`);S.ws=ws;
 ws.onopen=()=>{$('live-dot').classList.add('connected');$('live-label').textContent='Live sync connected'};
 ws.onclose=()=>{if(S.ws!==ws)return;$('live-dot').classList.remove('connected');$('live-label').textContent='Reconnecting…';setTimeout(()=>{if(S.token&&S.ws===ws)connectWebSocket()},3000)};
 ws.onmessage=(event)=>{try{const m=JSON.parse(event.data);if(m.year!==S.year)return;clearTimeout(S.liveTimer);S.liveTimer=setTimeout(()=>refresh(true),550);}catch{}};
}
async function refresh(silent=false){
 try{
  S.boot=await api(`/api/bootstrap?year=${S.year}`);
  if(!S.boot.units.length){$('app').innerHTML=emptyMsg('No accessible units');return;}
  if(!S.boot.units.some(u=>u.id===+S.sbu))S.sbu=S.boot.units[0].id;
  const hasPlan=S.boot.plans.some(p=>p.sbu_id===+S.sbu);
  const requests=[api(`/api/reports?year=${S.year}&version=${S.version}&month=12`)];
  if(hasPlan)requests.push(api(`/api/sbus/${S.sbu}/plans/${S.year}`));
  const [report,detail]=await Promise.all(requests);S.report=report;S.detail=hasPlan?detail:null;
  $('sbu-select').innerHTML=S.boot.units.map(u=>`<option value="${u.id}" ${u.id===+S.sbu?'selected':''}>${esc(u.name)}</option>`).join('');
  $('year-select').value=S.year;const av=String(S.user.username).split('_').map(x=>x.charAt(0)).slice(0,2).join('').toUpperCase();$('avatar').textContent=S.user.guest?'P':av;$('avatar').title=S.user.guest?'Practice visitor':S.user.username;
  render();if(!silent)toast('Workspace data is up to date.');
 }catch(e){if(!silent)toast(e.message,true);$('app').innerHTML=`<div class="loading-card">${esc(e.message)}</div>`;}
}
function workflow(){const stage=S.detail?.plan.stage||'SET_UP';const idx=Math.max(0,STAGES.indexOf(stage));return `<div class="workflow">${STAGE_LABEL.map((name,i)=>`<div class="step ${i<idx?'done':i===idx?'active':''}"><span class="step-index">${i<idx?'✓':'0'+(i+1)}</span><strong>${name}</strong><small>${i<idx?'Completed':i===idx?'Current stage':'Upcoming'}</small></div>`).join('')}</div>`}
function selectMonth(){return `<select class="input-sm" id="month-select">${MONTHS.map((m,i)=>`<option value="${i+1}" ${i+1===S.month?'selected':''}>${m} ${S.year}</option>`).join('')}</select>`}
function render(){
 document.querySelectorAll('[data-view]').forEach(x=>x.classList.toggle('active',x.dataset.view===S.view));
 $('breadcrumb-current').textContent=HEADINGS[S.view]||({town:'Peso Town map',health:'Financial health',manage:'Manage workspace'})[S.view];document.querySelector('.sidebar').classList.remove('open');
 if(!S.detail&&['setup','refresh','build','approval'].includes(S.view)){
  $('app').innerHTML=b(HEADINGS[S.view],'Create a new plan to use this module.')+panel('No budget plan found',`<p>There is no ${S.year} budget for ${esc(currentUnit()?.name)}. Create one to begin the mandatory five-stage workflow.</p><button class="primary" data-action="new-plan">+ Start ${S.year} budget</button>`);return;
 }
 const views={...(window.townViews||{}),overview:()=>overview()+(window.townHealthSummary?.()||''),setup:setupView,refresh:refreshView,build:buildView,reports:reportsView,approval:approvalView,forecast:forecastView,consolidation:consolidationView,audit:auditView,dictionary:()=>window.budgetDictionaryView()};
 try{$('app').innerHTML=views[S.view]();}catch(e){console.error(e);$('app').innerHTML=`<div class="loading-card">Unable to show page: ${esc(e.message)}</div>`}
}
function chart(series){
 if(series.every(d=>d.revenue===0&&d.ebitda===0))return emptyMsg('No revenue or EBITDA recorded yet');
 const w=730,h=218,top=17,bottom=173,left=15,right=714,maximum=Math.max(1,...series.map(v=>Math.max(v.revenue,v.ebitda)))*1.13;
 const px=i=>left+(right-left)*i/11;const py=v=>bottom-(bottom-top)*v/maximum;
 const path=key=>series.map((d,i)=>(i?'L':'M')+px(i).toFixed(1)+','+py(d[key]).toFixed(1)).join(' ');
 return `<div class="chart-box"><svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-label="Monthly revenue and EBITDA trend" role="img">${[0,.25,.5,.75,1].map(x=>`<line x1="0" x2="730" y1="${py(maximum*x)}" y2="${py(maximum*x)}" stroke="#ecf1f8" stroke-dasharray="3 5"/>`).join('')}<path d="${path('revenue')}" fill="none" stroke="#5574f8" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/><path d="${path('ebitda')}" fill="none" stroke="#28bba8" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>${series.map((d,i)=>`<circle cx="${px(i)}" cy="${py(d.revenue)}" r="3.4" fill="#5574f8" stroke="white" stroke-width="1"/>`).join('')}${MONTHS.map((m,i)=>`<text x="${px(i)}" y="208" fill="#9daabd" text-anchor="middle" font-size="12">${m}</text>`).join('')}</svg></div><div class="legend"><span><i class="blue"></i>Revenue</span><span><i class="green"></i>EBITDA</span></div>`;
}
function overview(){
 const r=S.report;const c=r.consolidated;const y=S.year;const unitCount=r.units.length;
 return b('Financial command center','Your group-wide view of revenue, operating efficiency, and active budget plans. Figures update as financial records are entered.',`<button class="btn" data-action="export">↓ CSV</button><button class="btn" data-action="export-xlsx">↓ Excel</button><button class="primary" data-view="${S.detail?.plan.stage==='SET_UP'?'setup':'build'}">${S.detail?.plan.stage==='SET_UP'?'Start budget':'Edit budget'} →</button>`)
 +`<div class="grid-cards">${stat('Group revenue',compact(c.revenue),`${y} original budget`)}${stat('Gross profit',compact(c.gross_profit),`After cost of sales`,'teal')}${stat('EBITDA',compact(c.ebitda),`${pct(c.ebitda_pct)} margin`,'purple')}${stat('Business units',String(unitCount).padStart(2,'0'),`${S.boot.plans.filter(p=>p.stage==='RELEASED').length} plans released`,'orange')}</div>`
 +`<div class="section-grid">${panel('Group performance',chart(r.monthly),'Monthly financial trend · PHP',`<span class="tag">${y} Budget</span>`)}${panel('Business unit pulse',r.units.map(({unit,finance,stage})=>`<div class="mini-unit"><div class="left"><span class="unit-icon">${ICONS[unit.business_type]}</span><span><b>${esc(unit.name)}</b><small>${esc(unit.business_type)} · ${esc(stage)}</small></span></div><div class="right">${compact(finance.revenue)}<small>${pct(finance.ebitda_pct)} EBITDA</small></div></div>`).join(''))}</div>`
 +`<div class="section-grid">${panel('Planning pipeline',workflow()+`<div class="info-strip">Current selected unit: <strong>${esc(currentUnit()?.name)}</strong>. Complete each stage in order before corporate release.</div><button class="secondary" data-view="approval">Open approval workflow →</button>`,'Preparation & governance')}${panel('Profitability snapshot',`<div class="metrics-trio"><div class="metric-box"><small>TOTAL COS</small><strong>${compact(c.cos)}</strong></div><div class="metric-box"><small>TOTAL OPEX</small><strong>${compact(c.total_opex)}</strong></div><div class="metric-box"><small>INTERCO ELIM.</small><strong>${compact(r.eliminations)}</strong></div></div><div class="info-strip">Consolidated revenue and COS eliminate internal transfers. EBITDA remains unchanged when both sides were booked.</div>`)}</div>`;
}
function setupView(){
 const p=S.detail.plan;const editable=['SET_UP','REFRESH','BUILD'].includes(p.stage)&&canManage();
 return b('Planning assumptions','Step 01 · Align business, budget year, inflation, taxes, and fee schedules.',stageTag(p.stage))+workflow()
 +(isAdmin()?`<div class="panel panel-pad" style="margin-bottom:19px"><details><summary style="cursor:pointer;font-weight:800;color:#3757bb">＋ Register an additional business unit</summary><form id="sbu-form" style="margin-top:15px"><div class="fields">${field('code','Unique SBU code','RMGT-NEW','','text')}${field('name','Business unit name','New RMGT Property','','text')}<label class="field">Business type<select name="business_type">${S.boot.types.map(x=>`<option value="${x}">${x}</option>`).join('')}</select></label></div><p class="form-notice">Creates a new business unit and opens a ${S.year} plan at SET UP. No historical or financial entries are imported automatically.</p><button class="primary" style="margin-top:12px">Register SBU & create budget →</button></form></details></div>`:'')
 +`<div class="section-grid">${panel('Budget governance & assumptions',`<form id="setup-form"><div class="fields">${field('current_period','Current actual period (1–12)',p.current_period,'Months up to this period are used as YTD actuals.')}${field('inflation','General inflation (%)',p.inflation,'Baseline annual inflation assumption.')}${field('wage_increase','Wage increase (%)',p.wage_increase,'Scenario adjustment to payroll.')}${field('utilities_increase','Utilities increase (%)',p.utilities_increase,'Scenario adjustment to energy costs.')}${field('discount','Sales discount (%)',p.discount,'Planning governance assumption.')}${field('retirement','Retirement provision (%)',p.retirement,'Planning governance assumption.')}${field('fee_rate','Management fee (%)',p.fee_rate,'Fee assumption for financial review.')}${field('tax_rate','Income tax (%)',p.tax_rate,'Tax assumption for reporting.')}${field('profit_target','EBITDA target margin (%)',p.profit_target,'Release QC checks this target.')}</div><div class="divider"></div><label class="checkbox-label"><input type="checkbox" name="assumptions_confirmed" ${p.assumptions_confirmed?'checked':''} ${!editable?'disabled':''}>These assumptions agree with the approved planning pack.</label><div class="form-footer"><button class="primary" type="submit" ${!editable?'disabled':''}>Save assumptions</button>${p.stage==='SET_UP'&&canManage()?'<button type="button" class="secondary" data-action="advance">Confirm & proceed →</button>':''}<span class="form-notice">Only corporate FP&A and the SBU GM can edit planning assumptions.</span></div></form>`,'Set up · Version '+p.version)}${panel('Governance summary',`<div class="mini-unit"><div class="left"><span class="unit-icon">◈</span><span><b>${esc(S.detail.unit.name)}</b><small>${esc(S.detail.unit.code)}</small></span></div>${stageTag(p.stage)}</div><div class="mini-unit"><div class="left"><span><b>Fiscal year</b><small>${S.year}</small></span></div><strong>${S.year}</strong></div><div class="mini-unit"><div class="left"><span><b>Signed off</b><small>GM reviewed budget</small></span></div><span class="tag ${p.signed_by?'green':'gray'}">${p.signed_by?'Yes':'Awaiting'}</span></div><div class="mini-unit"><div class="left"><span><b>Submission lock</b><small>Immutable after corporate release</small></span></div><span class="tag ${p.stage==='RELEASED'?'green':'gray'}">${p.stage==='RELEASED'?'Locked':'Open'}</span></div><div class="info-strip">Assumptions are stored per SBU and fiscal year. Forecast adjustment percentages apply when running a scenario, not automatically to the original budget.</div>`)}</div>`;
}
function refreshView(){
 const d=S.detail,p=d.plan,history=d.entries.filter(e=>e.year===S.year-1),kinds=['ACTUAL','ORIGINAL_BUDGET'];
 const cov=kind=>new Set(history.filter(e=>e.version_type===kind).map(e=>e.month)).size;
 const allowed=['REFRESH','BUILD'].includes(p.stage)&&canManage();
 return b('Historical data refresh','Step 02 · Load the prior-year actuals, budget baselines, and HR headcount.',stageTag(p.stage))+workflow()
 +`<div class="grid-cards">${stat('Prior-year actuals',cov('ACTUAL')+'/12','Monthly periods mapped')}${stat('Prior-year budget',cov('ORIGINAL_BUDGET')+'/12','Monthly periods mapped','teal')}${stat('HR headcount',d.hr.length+'/12','Monthly periods mapped','purple')}${stat('Master GL codes',S.boot.accounts.length,'Unified account mappings','orange')}</div>`
 +`<div class="section-grid">${panel('Upload NetSuite / planning CSV',`<form id="import-form"><div class="fields two"><label class="field">Dataset<select name="version_type"><option value="ACTUAL">Prior-year actuals (ActTY)</option><option value="ORIGINAL_BUDGET">Prior-year budget (BudTY)</option><option value="HR">Employee headcount (HR)</option></select></label><label class="field">Source fiscal year<input value="${S.year-1}" disabled></label></div><label class="field" style="margin-top:18px">Select CSV file<input type="file" name="file" accept=".csv,text/csv" ${!allowed?'disabled':''}></label><div class="info-strip"><strong>Accepted headers:</strong><br>Financial: <code>period_month,account_code,amount</code><br>HR: <code>period_month,headcount</code><br>Period values must be 1–12. Unmapped GL codes and duplicate (month, GL) keys are rejected before any rows are saved.</div><button class="primary" type="submit" ${!allowed?'disabled':''}>↑ Import and validate</button></form>`,'CSV staging & mapping')}${panel('Refresh completion gate',`<ul class="checklist ${cov('ACTUAL')===12&&cov('ORIGINAL_BUDGET')===12&&d.hr.length===12?'ok':''}"><li>Historical actuals: ${cov('ACTUAL')} of 12 periods</li><li>Historical budget baseline: ${cov('ORIGINAL_BUDGET')} of 12 periods</li><li>Employee headcount: ${d.hr.length} of 12 periods</li><li>${S.boot.accounts.length} predefined mapped accounts; imports validate mapping uniqueness</li></ul><div class="form-footer">${p.stage==='REFRESH'&&canManage()?'<button class="primary" data-action="advance">Pass refresh gate →</button>':''}</div><div class="info-strip">No historical records are preloaded. Upload approved prior-year actuals, budget and HR data. For a genuinely new business, import verified zero balances for all 12 months only if approved by your instructor or planning authority.</div>`,'Period coverage & controls')}</div>`;
}
function inputsForType(typ){if(['HOTEL','DORMTEL'].includes(typ))return [['capacity','Rooms / beds'],['occupancy','Occupancy (%)'],['adr','Average daily rate (PHP)'],['variable_cost_pct','Variable COS (%)']];if(['CAFE','RESTAURANT'].includes(typ))return [['seats','Seating capacity'],['turnover','Daily cover turns'],['avg_check','Average check per cover (PHP)'],['beverage_ratio','Beverage ratio (%)'],['variable_cost_pct','Food cost of sales (%)']];return [['volume',typ==='LAUNDRY'?'Monthly KG processed':'Batch units produced'],['rate',typ==='LAUNDRY'?'Processing rate per KG':'Selling / transfer price'],['variable_cost_pct','Direct material cost (%)']];}
function previewCalc(typ,d,month=S.month){let v=0,days=new Date(S.year,month,0).getDate();if(['HOTEL','DORMTEL'].includes(typ))v=d.capacity*days*d.occupancy/100*d.adr;else if(['CAFE','RESTAURANT'].includes(typ))v=d.seats*d.turnover*days*d.avg_check;else v=d.volume*d.rate;return {revenue:v,cos:v*d.variable_cost_pct/100,days}}
function buildView(){
 const p=S.detail.plan,typ=S.detail.unit.business_type,drv=S.detail.drivers.find(x=>x.month===S.month)||{version:0},enabled=p.stage==='BUILD';
 const inputs=inputsForType(typ);const calculation=previewCalc(typ,Object.fromEntries(inputs.map(([k])=>[k,+drv[k]||0])));
 const budget=S.detail.entries.filter(e=>e.year===S.year&&e.month===S.month&&e.version_type==='ORIGINAL_BUDGET');
 const ledger=S.boot.accounts.map(a=>({...a,entry:budget.find(e=>e.account_code===a.code)}));
 const manualAllowed=enabled&&['ADMIN','GM','HEAD'].includes(S.user.role);
 const locked=['HOTEL','DORMTEL','CAFE','RESTAURANT','LAUNDRY','COMMISSARY'].includes(typ)?[typ==='HOTEL'||typ==='DORMTEL'?'4010':typ==='CAFE'||typ==='RESTAURANT'?'4020':typ==='LAUNDRY'?'4050':'4060',typ==='HOTEL'||typ==='DORMTEL'?'5030':typ==='CAFE'||typ==='RESTAURANT'?'5000':typ==='LAUNDRY'?'5010':'5020']:[];
 const rows=ledger.map(a=>{const own=S.user.role!=='HEAD'||a.usali_group===S.user.cost_center;const disabled=!manualAllowed||locked.includes(a.code)||!own;return `<tr><td><span class="tag gray">${a.code}</span></td><td><strong>${esc(a.name)}</strong><br><small style="color:#9ba8ba">${esc(a.usali_group)}</small></td><td><span class="tag gray">${a.category}</span></td><td class="numeric"><input class="input-sm" type="number" min="0" step=".01" data-gl="${a.code}" data-version="${a.entry?.version??-1}" value="${a.entry?.amount??0}" ${disabled?'disabled':''}></td><td>${locked.includes(a.code)?'<span class="tag">Auto</span>':`<button class="btn small-btn" data-action="entry" data-code="${a.code}" ${disabled?'disabled':''}>Save</button>`}</td></tr>`}).join('');
 return b('Operational budget builder',`Step 03 · Prepare ${esc(typ.toLowerCase())} revenue drivers, costs, payroll, operating expenses, and fixed charges.`,stageTag(p.stage))
 +workflow()+`<div class="panel panel-pad" style="margin-bottom:18px"><div class="head-actions" style="justify-content:space-between;width:100%"><span style="font-size:12px;font-weight:800">EDITING PERIOD</span>${selectMonth()}</div><div class="divider" style="margin:15px 0"></div><div class="pill-row" style="margin:0">${MONTHS.map((m,i)=>`<button class="pill ${i+1===S.month?'active':''}" data-month="${i+1}">${m}</button>`).join('')}</div></div>`
 +`<div class="section-grid">${panel('Revenue driver schedule',`<form id="driver-form"><div class="fields two">${inputs.map(([key,label])=>field(key,label,drv[key]||0)).join('')}</div><div class="form-footer"><button class="primary" ${!manualAllowed?'disabled':''}>Calculate & save month →</button><span class="form-notice">Recalculates linked revenue and variable COS instantly.</span></div></form><div class="divider"></div><p class="subheading">Calculation preview</p><div class="metrics-trio"><div class="metric-box"><small>CALENDAR DAYS</small><strong>${calculation.days}</strong></div><div class="metric-box"><small>MONTHLY REVENUE</small><strong id="driver-preview-revenue">${compact(calculation.revenue)}</strong></div><div class="metric-box"><small>VARIABLE COS</small><strong id="driver-preview-cos">${compact(calculation.cos)}</strong></div></div>`,'Bottom-up formula · linked to master ledger')}${panel('Business-specific formula',`<div class="preview-banner" style="display:block"><span>OPERATIONAL REVENUE FORMULA</span><strong style="font-size:21px;line-height:1.6">${['HOTEL','DORMTEL'].includes(typ)?'Capacity × Days × Occupancy × ADR':['CAFE','RESTAURANT'].includes(typ)?'Seats × Daily Turns × Days × Avg Check':typ==='LAUNDRY'?'KG Processed × Rate per KG':'Units Produced × Selling Price'}</strong><p>Driver inputs automatically populate the corresponding revenue center.</p></div><div class="info-strip"><strong>Cost of sales:</strong> Monthly revenue × variable COS percentage.<br><strong>Other accounts:</strong> Update payroll, OpEx, fixed charges, and non-operating items individually in the master ledger below.</div>${p.stage==='BUILD'&&canManage()?'<button class="secondary" data-action="advance">Submit budget for review →</button>':''}`,'USALI / operational model')}</div>`
 +`<div class="panel" style="margin-top:19px"><div class="panel-head"><div><h3>Master chart of accounts · ${MONTHS[S.month-1]} ${S.year}</h3><p>Revenue, COS, direct payroll, undistributed expenses, fixed charges and below-EBITDA items.</p></div><span class="tag">${ledger.length} GL codes</span></div><div class="table-scroll"><table class="data-table"><thead><tr><th>GL code</th><th>Account</th><th>Group</th><th class="numeric">Budget amount (PHP)</th><th>Action</th></tr></thead><tbody>${rows}</tbody></table></div></div>`+workforceView();
}

function workforceView(){
 const d=S.detail,p=d.plan,mp=d.manpower.find(x=>x.month===S.month)||{headcount:0,avg_wage:0,benefit_pct:0,version:0};
 const capex=d.capex||[];const allowed=p.stage==='BUILD';
 return `<div class="section-grid">${panel('Manpower planning · '+MONTHS[S.month-1],`<form id="manpower-form"><div class="fields">${field('headcount','Planned headcount',mp.headcount)}${field('avg_wage','Average monthly wage (PHP)',mp.avg_wage)}${field('benefit_pct','Incentives & benefits (%)',mp.benefit_pct)}</div><div class="info-strip">The planned headcount × monthly wage updates direct labor (GL 6000). Payroll × benefits % updates GL 6010. Linked monthly payroll: <strong>${money((mp.headcount||0)*(mp.avg_wage||0))}</strong>.</div><button class="primary" ${!allowed?'disabled':''}>Save manpower plan →</button></form>`,'Required schedule · 12 monthly periods')}${panel('Capital expenditures / CapEx',`<div class="table-scroll"><table class="data-table"><thead><tr><th>Month</th><th>Item</th><th class="numeric">CapEx (PHP)</th><th></th></tr></thead><tbody>${capex.map(x=>`<tr><td>${MONTHS[x.month-1]}</td><td>${esc(x.description)}</td><td class="numeric">${money(x.amount)}</td><td><button class="btn small-btn danger" data-action="delete-capex" data-id="${x.id}" ${!allowed?'disabled':''}>×</button></td></tr>`).join('')||'<tr><td colspan="4">No capital spending scheduled.</td></tr>'}</tbody></table></div><form id="capex-form"><div class="fields two">${field('month','Month (1–12)',S.month)}${field('amount','Capital expense (PHP)',0)}</div><label class="field" style="margin-top:13px">Equipment / project description<input name="description" placeholder="Enter equipment or project description"></label><button class="btn" style="margin-top:13px" ${!allowed?'disabled':''}>+ Add CapEx</button></form><div class="form-footer"><span class="tag ${p.capex_reviewed?'green':'orange'}">${p.capex_reviewed?'CapEx reviewed':'CapEx review pending'}</span><button class="secondary" data-action="capex-review" ${!allowed||!canManage()?'disabled':''}>✓ Confirm schedule</button></div><div class="info-strip">CapEx is shown separately from the operating P&L. Capital investments do not directly reduce EBITDA; depreciation is a separate account.</div>`,'Budgeted capital spending · annual total '+money(capex.reduce((a,x)=>a+x.amount,0)))}</div>`;
}

function pnlTable(fin,prior=null){
 const row=(label,key,em=false)=>`<tr class="${em?'total-row':''}"><td>${em?'<strong>':''}${label}${em?'</strong>':''}</td><td class="numeric">${money(fin[key]||0)}</td>${prior?`<td class="numeric">${money(prior[key]||0)}</td><td class="numeric">${money((fin[key]||0)-(prior[key]||0))}</td>`:''}</tr>`;
 return `<div class="table-scroll"><table class="data-table"><thead><tr><th>Financial statement / USALI grouping</th><th class="numeric">${S.year} budget</th>${prior?`<th class="numeric">${S.year-1} actual</th><th class="numeric">Variance</th>`:''}</tr></thead><tbody>${row('Gross revenue','revenue',true)}${row('Cost of sales','cos')}${row('Gross profit','gross_profit',true)}${row('Departmental payroll','payroll')}${row('Operating & undistributed expenses','opex')}${row('Fixed operating charges','fixed')}${row('Total OpEx, incl. payroll/fixed','total_opex',true)}${row('EBITDA','ebitda',true)}${row('Depreciation & amortization','depreciation')}${row('EBIT','ebit',true)}${row('Interest','interest')}${row('Earnings before tax (EBT)','ebt',true)}${row('Tax provision','tax')}${row('Earnings after tax (EAT)','eat',true)}</tbody></table></div>`;
}
function reportsView(){
 const info=S.report.units.find(r=>r.unit.id===+S.sbu);if(!info)return b('Performance reports','Choose an SBU with a budget plan.')+emptyMsg();
 const m=info.metrics,f=info.finance,comparison=info.prior;
 const v=S.version;
 return b('Performance & variance review','Step 04 · Assess the P&L, EBITDA, KPIs, and budget-versus-prior-actual variances.',`<select id="version-select" class="btn"><option value="ORIGINAL_BUDGET" ${v==='ORIGINAL_BUDGET'?'selected':''}>Original budget</option><option value="LE_FORECAST" ${v==='LE_FORECAST'?'selected':''}>Latest estimate</option><option value="ACTUAL" ${v==='ACTUAL'?'selected':''}>Actuals</option></select><button class="btn" data-action="export-xlsx">↓ Export Excel</button>`)
 +`<div class="grid-cards">${stat('SBU revenue',compact(f.revenue),`${esc(info.unit.business_type)} · ${S.year}`)}${stat('EBITDA',compact(f.ebitda),`${pct(f.ebitda_pct)} margin`,'teal')}${stat('Vs prior-year actual',pct(info.variance_pct),`${money(info.variance_revenue)} revenue variance`,'purple')}${stat('Gross profit',compact(f.gross_profit),`Gross margin ${f.revenue?pct(100*f.gross_profit/f.revenue):'0%'}`,'orange')}</div>`
 +`<div class="section-grid">${panel('Departmental P&L',pnlTable(f,comparison),'Original budget / actual comparisons')}${panel('Operational KPIs',`<div class="metrics-trio">${['HOTEL','DORMTEL'].includes(info.unit.business_type)?`<div class="metric-box"><small>OCCUPANCY</small><strong>${pct(m.occupancy)}</strong></div><div class="metric-box"><small>ADR</small><strong>${compact(m.adr)}</strong></div><div class="metric-box"><small>REVPAR</small><strong>${compact(m.revpar)}</strong></div>`:['RESTAURANT','CAFE'].includes(info.unit.business_type)?`<div class="metric-box"><small>ANNUAL COVERS</small><strong>${num(m.covers)}</strong></div><div class="metric-box"><small>GROSS MARGIN</small><strong>${pct(f.revenue?f.gross_profit/f.revenue*100:0)}</strong></div><div class="metric-box"><small>EBITDA MARGIN</small><strong>${pct(f.ebitda_pct)}</strong></div>`:`<div class="metric-box"><small>REVENUE</small><strong>${compact(f.revenue)}</strong></div><div class="metric-box"><small>COS %</small><strong>${pct(f.revenue?f.cos/f.revenue*100:0)}</strong></div><div class="metric-box"><small>EBITDA %</small><strong>${pct(f.ebitda_pct)}</strong></div>`}</div>${m.room_nights?`<div class="info-strip">Occupied room nights: <strong>${num(m.room_nights)}</strong><br>Available room nights: <strong>${num(m.available_room_nights)}</strong><br>Cost per occupied room: <strong>${money(m.cost_per_occupied_room)}</strong></div>`:''}<div class="divider"></div><h3 class="subheading">Monthly variance explanation</h3><form id="note-form"><label class="field">Month ${selectMonth()}</label><label class="field" style="margin-top:12px">Justification / FP&A review note<textarea name="note" placeholder="Explain major differences in revenue, rate, volume, or expense drivers…">${esc(S.detail?.notes.find(n=>n.month===S.month)?.note||'')}</textarea></label><button class="primary" type="submit" style="margin-top:13px" ${!S.detail||!['BUILD','REVIEW'].includes(S.detail.plan.stage)?'disabled':''}>Save variance explanation</button></form>`,'Physical drivers and management review')}</div>`;
}
function approvalView(){
 const p=S.detail.plan,q=S.detail.qc;const idx=STAGES.indexOf(p.stage);
 const checks=q.pass?`<ul class="checklist ok"><li>12 historical periods, operational schedules and EBITDA targets validated.</li><li>Variance justifications and financial mappings are complete.</li><li>All automated release QC checks passed.</li></ul>`:`<ul class="checklist">${q.issues.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>`;
 return b('Quality control & approval','Step 05 · Confirm completeness, sign off as GM, and lock the released budget.',stageTag(p.stage))+workflow()
 +`<div class="grid-cards">${stat('QC status',q.pass?'PASS':'REVIEW',q.issues.length+' pending issues',q.pass?'teal':'orange')}${stat('Driver schedules',q.driver_months+'/12','Completed period schedules')}${stat('Annual EBITDA',pct(q.annual.ebitda_pct),`Target ≥ ${pct(p.profit_target)}`,'purple')}${stat('Submission',p.stage==='RELEASED'?'LOCKED':'OPEN',p.stage==='RELEASED'?'No further edits':'Preparation in progress','orange')}</div>`
 +`<div class="section-grid">${panel('Automated quality checks',checks,`QC result · ${q.pass?'All checks passed':q.issues.length+' issue(s) found'}`)}${panel('Sequential approval process',`<div class="mini-unit"><div class="left"><span class="unit-icon">01</span><span><b>Preparatory stages</b><small>Setup → Refresh → Build</small></span></div>${stageTag(p.stage)}</div><div class="mini-unit"><div class="left"><span class="unit-icon">02</span><span><b>SBU General Manager</b><small>Signs off after QC passes</small></span></div><span class="tag ${p.signed_by?'green':'gray'}">${p.signed_by?'Signed':'Pending'}</span></div><div class="mini-unit"><div class="left"><span class="unit-icon">03</span><span><b>Corporate FP&A</b><small>Final release & cell locks</small></span></div><span class="tag ${p.stage==='RELEASED'?'green':'gray'}">${p.stage==='RELEASED'?'Released':'Pending'}</span></div><div class="form-footer">${['SET_UP','REFRESH','BUILD'].includes(p.stage)&&canManage()?'<button class="primary" data-action="advance">Advance to next stage →</button>':''}${p.stage==='REVIEW'&&(S.user.guest||S.user.role==='GM')?`<button class="primary" data-action="signoff" ${!q.pass?'disabled':''}>✓ ${S.user.guest?'Practice GM sign-off':'GM sign-off'}</button>`:''}${p.stage==='REVIEW'&&isAdmin()?`<button class="primary" data-action="release" ${!p.signed_by||!q.pass?'disabled':''}>Lock & release →</button>`:''}</div><div class="info-strip">${S.user.guest?'Practice mode: you simulate the GM and corporate approval steps; this is not an actual independent sign-off.':'Release requires two separate roles: General Manager sign-off and Corporate FP&A authorization.'} Released budgets are immutable through the application.</div>`,'Authority & handoff')}</div>`;
}
function forecastView(){
 const p=S.detail?.plan;const ready=p&&['BUILD','REVIEW'].includes(p.stage),f=S.forecast;
 return b('Rolling forecast studio','Driver-based planning, actual-plus-latest-estimate forecasts and scenario adjustments.',`<span class="tag">${esc(S.detail?.unit.business_type||'')}</span>`)
 +`<div class="section-grid">${panel('Build a latest estimate',`<form id="forecast-form"><label class="field">Forecast method<select name="method"><option value="last3">3-month moving run rate</option><option value="last12">12-month moving run rate</option><option value="yoy">Year-on-year historical growth</option></select></label><div class="info-strip">For months 1–${p?.current_period||0}, existing actuals are preserved. Remaining months are forecast from prior-year history / available recent actuals. Applying writes to LE_FORECAST only, keeping the original budget intact.</div><div class="form-footer"><button class="btn" data-action="forecast-preview" type="button" ${!p?'disabled':''}>Preview forecast</button><button class="primary" data-action="forecast-apply" type="button" ${!ready||!canManage()?'disabled':''}>Apply to latest estimate →</button></div></form>${f?`<div class="divider"></div><div class="metrics-trio"><div class="metric-box"><small>LE REVENUE</small><strong>${compact(f.finance.revenue)}</strong></div><div class="metric-box"><small>LE EBITDA</small><strong>${compact(f.finance.ebitda)}</strong></div><div class="metric-box"><small>LE MARGIN</small><strong>${pct(f.finance.ebitda_pct)}</strong></div></div><div class="info-strip ${f.applied?'success-strip':''}">${f.applied?'Forecast applied to latest estimate.':'Forecast preview only — no values changed.'}</div>`:''}`,'ACTUAL + remaining months estimate')}${panel('Corporate macro assumptions',`<form id="macro-form"><div class="fields two">${field('wage_increase','Payroll increase (%)',p?.wage_increase??0)}${field('utilities_increase','Utilities increase (%)',p?.utilities_increase??0)}</div><label class="field" style="margin-top:17px">Apply to business units<select name="sbu_id">${S.boot.units.map(x=>`<option value="${x.id}" ${x.id===+S.sbu?'selected':''}>${esc(x.name)}</option>`).join('')}</select></label><div class="info-strip">Changes are applied to the selected unit's LE_FORECAST payroll (GL 6000/6010) and utility expenses (GL 6240). Apply a latest estimate first.</div><div class="form-footer"><button type="button" class="btn" data-action="macro-preview" ${!isAdmin()?'disabled':''}>Preview scenario</button><button type="button" class="primary" data-action="macro-apply" ${!isAdmin()?'disabled':''}>Apply macro adjustment →</button></div></form>`,'Only Corporate FP&A can apply macro scenarios')}</div>`;
}
function consolidationView(){
 const r=S.report,c=r.consolidated,lines=r.units.map(o=>`<tr><td><strong>${esc(o.unit.code)}</strong><br><small>${esc(o.unit.name)}</small></td><td>${esc(o.unit.business_type)}</td><td class="numeric">${money(o.finance.revenue)}</td><td class="numeric">${money(o.finance.cos)}</td><td class="numeric">${money(o.finance.gross_profit)}</td><td class="numeric">${money(o.finance.total_opex)}</td><td class="numeric">${money(o.finance.ebitda)}</td><td class="numeric">${pct(o.finance.ebitda_pct)}</td></tr>`).join('');
 const transferRows=r.transfers.map(t=>`<tr><td>${MONTHS[t.month-1]}</td><td>${esc(t.seller)}</td><td>${esc(t.buyer)}</td><td>${esc(t.description)}</td><td class="numeric">${money(t.amount)}</td><td>${isAdmin()?`<button class="btn small-btn danger" data-action="remove-transfer" data-id="${t.id}">Remove</button>`:''}</td></tr>`).join('');
 return b('Group consolidation','Standardized executive performance reporting across all accessible units.',`<button class="btn" data-action="export-xlsx">↓ Export workbook</button>`)
 +`<div class="grid-cards">${stat('Net group revenue',compact(c.revenue),'After intercompany eliminations')}${stat('Net group COS',compact(c.cos),'After intercompany eliminations','teal')}${stat('Group EBITDA',compact(c.ebitda),pct(c.ebitda_pct)+' EBITDA margin','purple')}${stat('Internal eliminations',compact(r.eliminations),'Matched sales / direct costs','orange')}</div>`
 +`<section class="panel"><div class="panel-head"><div><h3>Executive performance matrix</h3><p>Uniform reporting across Hotel, Restaurant, Café, Laundry, Commissary and Dormtel</p></div><span class="tag">CONSO</span></div><div class="table-scroll"><table class="data-table"><thead><tr><th>SBU / business</th><th>Type</th><th class="numeric">Gross revenue</th><th class="numeric">Total COS</th><th class="numeric">Gross profit</th><th class="numeric">Total OpEx</th><th class="numeric">EBITDA</th><th class="numeric">EBITDA %</th></tr></thead><tbody>${lines}<tr class="total-row"><td colspan="2">INTERCOMPANY ELIMINATIONS</td><td class="numeric">(${money(r.eliminations)})</td><td class="numeric">(${money(r.eliminations)})</td><td colspan="4">Neutral to group EBITDA</td></tr><tr class="total-row"><td colspan="2"><strong>CONSOLIDATED GROUP TOTAL</strong></td><td class="numeric">${money(c.revenue)}</td><td class="numeric">${money(c.cos)}</td><td class="numeric">${money(c.gross_profit)}</td><td class="numeric">${money(c.total_opex)}</td><td class="numeric">${money(c.ebitda)}</td><td class="numeric">${pct(c.ebitda_pct)}</td></tr></tbody></table></div></section>`
 +`<div class="section-grid">${panel('Intercompany transfers',`<div class="table-scroll"><table class="data-table"><thead><tr><th>Month</th><th>Seller</th><th>Buyer</th><th>Comment</th><th class="numeric">Amount</th><th></th></tr></thead><tbody>${transferRows||'<tr><td colspan="6">No transfers for this plan/version.</td></tr>'}</tbody></table></div><div class="info-strip">Transfer amounts must already appear in the seller's revenue and the buyer's COS. Elimination is shown as a reporting adjustment, not a second posting.</div>`,'Elimination journal / group view')}${panel('Record an internal transfer',`<form id="transfer-form"><div class="fields two"><label class="field">Seller SBU<select name="seller_sbu_id">${S.boot.units.map(x=>`<option value="${x.id}">${esc(x.name)}</option>`).join('')}</select></label><label class="field">Buyer SBU<select name="buyer_sbu_id">${S.boot.units.map(x=>`<option value="${x.id}" ${x.id===3?'selected':''}>${esc(x.name)}</option>`).join('')}</select></label>${field('month','Month',S.month)}${field('amount','Transfer amount (PHP)',0)}</div><label class="field" style="margin-top:14px">Transfer description<input name="description" placeholder="Describe the internal transaction"></label><button class="primary" style="margin-top:18px" ${!isAdmin()?'disabled':''}>Record intercompany transfer</button></form>`,'Corporate only · subject to release locks')}</div>`;
}
function auditView(){
 const rows=S.audit?.rows||[];
 return b('Audit & activity ledger','Trace edits, changes, approvals and uploaded data to their source and timestamp.',`<button class="btn" data-action="refresh-audit">↻ Refresh log</button>`)
 +panel('Recent financial activity',`<div class="table-scroll"><table class="data-table"><thead><tr><th>Timestamp (UTC)</th><th>User</th><th>Entity</th><th>Reference</th><th>Field</th><th>Before</th><th>After</th></tr></thead><tbody>${rows.map(r=>`<tr><td>${esc(r.ts.replace('T',' '))}</td><td><strong>${esc(r.username)}</strong></td><td>${esc(r.entity)}</td><td>${esc(r.entity_key)}</td><td>${esc(r.field_name)}</td><td>${esc(r.old_value)}</td><td>${esc(r.new_value)}</td></tr>`).join('')||'<tr><td colspan="7">No edits recorded yet. Try editing a driver or expense.</td></tr>'}</tbody></table></div>`,'Append-only application log with chained integrity hashes')
 +`<div class="info-strip">Each audit entry includes a timestamp, user, old value and new value, plus a cryptographic hash linked to the previous entry. This is a tamper-evident demo control, not a substitute for a protected external audit service.</div>`;
}
async function guarded(task){if(S.busy)return;S.busy=true;try{await task();}catch(e){toast(e.message,true);console.error(e)}finally{S.busy=false}}
async function mutated(message='Saved successfully.'){await refresh(true);window.rmgtSaved?.();toast(message)}
function formNumbers(form,fields){return Object.fromEntries(fields.map(k=>[k,Number(form.elements[k].value)]))}
async function actions(action,target){
 const sid=S.sbu,year=S.year,root=`/api/sbus/${sid}/plans/${year}`;
 if(action==='new-plan'){await api('/api/plans','POST',{sbu_id:+sid,year});S.view='setup';await mutated('New budget year created. Start with assumptions.');return}
 if(action==='advance'){const r=await api(root+'/advance','POST');await mutated('Workflow moved to '+r.stage);return}
 if(action==='signoff'){await api(root+'/signoff','POST');await mutated('Sign-off recorded. Release is now available.');return}
 if(action==='release'){if(!confirm('Release and lock this entire budget? You will not be able to edit it afterward.'))return;await api(root+'/release','POST');await mutated('Budget released and locked.');return}
 if(action==='entry'){
  const code=target.dataset.code,inp=document.querySelector(`[data-gl="${code}"]`);if(!inp)throw Error('GL input unavailable');
  await api(root+'/entry','PUT',{month:S.month,account_code:code,amount:+inp.value,expected_version:+inp.dataset.version});await mutated('GL '+code+' updated.');return;
 }
 if(action==='forecast-preview'||action==='forecast-apply'){
  const form=$('forecast-form');const method=form.elements.method.value;S.forecast=await api('/api/forecast','POST',{sbu_id:+sid,year,method,apply:action.endsWith('apply')});
  if(action.endsWith('apply'))await refresh(true);else render();toast(action.endsWith('apply')?'Latest estimate applied.':'Forecast preview calculated.');return;
 }
 if(action==='macro-preview'||action==='macro-apply'){
  const form=$('macro-form');const values=formNumbers(form,['wage_increase','utilities_increase']);
  const result=await api('/api/macro','POST',{year,sbu_ids:[+form.elements.sbu_id.value],...values,apply:action==='macro-apply'});
  await (action==='macro-apply'?refresh(true):Promise.resolve());toast(`${result.changes.length} ${action==='macro-apply'?'forecast expense cells updated':'forecast expense cells in the preview'}.`);return;
 }
 if(action==='remove-transfer'){if(!confirm('Remove this transfer adjustment?'))return;await api('/api/transfers/'+target.dataset.id,'DELETE');await mutated('Internal transfer removed.');return;}
 if(action==='capex-review'){await api(root+'/capex-review','POST');await mutated('CapEx schedule confirmed for this budget year.');return;}
 if(action==='delete-capex'){if(!confirm('Delete this capital expenditure?'))return;await api(root+'/capex/'+target.dataset.id,'DELETE');await mutated('CapEx item removed. Reconfirm the schedule before review.');return;}
 if(action==='refresh-audit'){S.audit=await api('/api/audit?limit=100');render();toast('Activity history refreshed.');return}
 if(action==='export-xlsx'){
  const r=await api(`/api/export.xlsx?year=${year}&version=${S.version}`,'GET',null,{raw:true});const blob=await r.blob(),url=URL.createObjectURL(blob);
  const link=document.createElement('a');link.href=url;link.download=`RMGT_${year}_${S.version}.xlsx`;document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);toast('Excel workbook exported.');return;
 }
 if(action==='export'){
  const r=await api(`/api/export.csv?year=${year}&version=${S.version}`,'GET',null,{raw:true});const blob=await r.blob(),url=URL.createObjectURL(blob);
  const link=document.createElement('a');link.href=url;link.download=`RMGT_${year}_${S.version}.csv`;document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);toast('Excel-compatible CSV generated.');return;
 }
}
document.addEventListener('click',e=>{
 const nav=e.target.closest('[data-view]');if(nav){e.preventDefault();S.view=nav.dataset.view;S.forecast=null;
  if(S.view==='manage'){guarded(async()=>{await window.loadTownUsers?.();render()})}else if(S.view==='audit'){guarded(async()=>{S.audit=await api('/api/audit?limit=100');render()})}else render();return;}
 const month=e.target.closest('[data-month]');if(month){S.month=+month.dataset.month;render();return;}
 const button=e.target.closest('[data-action]');if(button){e.preventDefault();guarded(()=>actions(button.dataset.action,button));}
});
document.addEventListener('submit',e=>{
 const form=e.target;e.preventDefault();
 guarded(async()=>{
  if(form.id==='login-form'){
   $('login-error').textContent='';const start=$('start-budgeting');start.disabled=true;start.textContent='Opening your workspace…';try{await startBudgeting();toast('Welcome to RMGT Budget Planner.');}catch(error){$('login-error').textContent=error.message;showLogin();}finally{start.disabled=false;start.textContent='Start Budgeting ▶';}return;
  }
  const root=`/api/sbus/${S.sbu}/plans/${S.year}`;
  if(window.handleTownForm && await window.handleTownForm(form))return;
  if(form.id==='sbu-form'){
   const result=await api('/api/sbus','POST',{code:form.elements.code.value,name:form.elements.name.value,business_type:form.elements.business_type.value});
   await api('/api/plans','POST',{sbu_id:result.id,year:S.year});S.sbu=result.id;S.view='setup';await mutated('Business unit registered with a new plan.');return;
  }
  if(form.id==='setup-form'){
   const fields=['current_period','inflation','wage_increase','utilities_increase','discount','retirement','fee_rate','tax_rate','profit_target'];
   const values=formNumbers(form,fields);values.assumptions_confirmed=form.elements.assumptions_confirmed.checked;values.expected_version=S.detail.plan.version;
   await api(root+'/setup','PUT',values);await mutated('Approved planning assumptions saved.');return;
  }
  if(form.id==='driver-form'){
   const fields=inputsForType(S.detail.unit.business_type).map(x=>x[0]);const values=formNumbers(form,fields);
   const drv=S.detail.drivers.find(x=>x.month===S.month);
   await api(root+'/drivers','PUT',{month:S.month,values,expected_version:drv?.version||0});await mutated('Revenue and COS recalculated from operational drivers.');return;
  }
  if(form.id==='manpower-form'){
   const vals=formNumbers(form,['headcount','avg_wage','benefit_pct']);const mp=S.detail.manpower.find(x=>x.month===S.month);
   await api(root+'/manpower','PUT',{month:S.month,...vals,expected_version:mp?.version||0});await mutated('Monthly manpower and direct payroll recalculated.');return;
  }
  if(form.id==='capex-form'){
   const vals=formNumbers(form,['month','amount']);await api(root+'/capex','POST',{...vals,description:form.elements.description.value});await mutated('CapEx item added. Reconfirm the schedule before review.');return;
  }
  if(form.id==='import-form'){
   const file=form.elements.file.files[0];if(!file)throw Error('Choose a CSV file to import.');
   const csv_text=await file.text();const version_type=form.elements.version_type.value;
   const data=await api('/api/import','POST',{sbu_id:+S.sbu,year:S.year-1,version_type,csv_text});await mutated(`Import successful: ${data.rows} records across ${data.months} periods.`);return;
  }
  if(form.id==='note-form'){
   await api(root+'/note','PUT',{month:S.month,note:form.elements.note.value});await mutated('Variance explanation saved.');return;
  }
  if(form.id==='transfer-form'){
   const values=formNumbers(form,['seller_sbu_id','buyer_sbu_id','month','amount']);
   await api('/api/transfers','POST',{...values,year:S.year,description:form.elements.description.value});await mutated('Intercompany transfer recorded.');return;
  }
 });
});
document.addEventListener('change',e=>{
 if(e.target.id==='sbu-select'){S.sbu=+e.target.value;S.forecast=null;guarded(()=>refresh(true));}
 if(e.target.id==='year-select'){S.year=+e.target.value;S.forecast=null;guarded(()=>refresh(true));}
 if(e.target.id==='month-select'){S.month=+e.target.value;render()}
 if(e.target.id==='version-select'){S.version=e.target.value;guarded(()=>refresh(true))}
});
document.addEventListener('input',e=>{
 if(e.target.closest('#driver-form')){
  const f=$('driver-form'),typ=S.detail.unit.business_type,vals={};
  inputsForType(typ).forEach(([key])=>vals[key]=+f.elements[key].value||0);
  const preview=previewCalc(typ,vals);
  if($('driver-preview-revenue'))$('driver-preview-revenue').textContent=compact(preview.revenue);
  if($('driver-preview-cos'))$('driver-preview-cos').textContent=compact(preview.cos);
 }
});
$('menu-toggle').addEventListener('click',()=>document.querySelector('.sidebar').classList.toggle('open'));
$('logout').addEventListener('click',()=>{showLogin();toast('Back to welcome screen. Your current practice workspace can be resumed.');});
$('login-form').addEventListener('submit',()=>{});
(async()=>{
 if(S.token&&!S.token.startsWith('guest_')){S.token='';sessionStorage.removeItem('rmgt_token');}
 showLogin();
})();
