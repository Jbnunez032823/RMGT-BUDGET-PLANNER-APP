"""RMGT Budget Planner — FastAPI + SQLite collaborative blank-start workspace.
Framework: six SBU types, 5 stages, USALI P&L, driver forecasts, RLS-style RBAC.
"""
from __future__ import annotations
import csv, io, json, math, calendar, hashlib, hmac, secrets, sqlite3, threading, os, statistics, zipfile
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Depends, Header, HTTPException, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn
import time
import re, contextvars
from urllib.parse import parse_qs
from collections import deque

ROOT=Path(__file__).resolve().parent
DB=Path(os.getenv('RMGT_DB_PATH',str(ROOT/'rmgt_data.sqlite3')))
PRIVATE_LOGIN=os.getenv('RMGT_PRIVATE_LOGIN')=='1'
DATABASE_URL=os.getenv('DATABASE_URL','').strip() if PRIVATE_LOGIN else ''
GUEST_ROOT=Path(os.getenv('RMGT_GUEST_DIR',str(DB.parent/'rmgt_guest_workspaces')))
GUEST_TTL=86400
GUEST_LIMIT=100
GUEST_PATH=contextvars.ContextVar('guest_path',default=None)
GUEST_RE=re.compile(r'guest_[A-Za-z0-9_-]{43}')
PG=None
if DATABASE_URL:
 from pgstore import Store
 PG=Store(DATABASE_URL)
PASSWORD=os.getenv('RMGT_DEMO_PASSWORD','RMGT2026!')
CLOUD=os.getenv('RMGT_CLOUD')=='1'
ACCOUNT_NAMES=('admin','gm_hotel','gm_rest','gm_cafe','gm_laundry','gm_comm','gm_dorm','head_cafe')
ACCOUNT_PASSWORDS={name:os.getenv('RMGT_PASS_'+name.upper(),'') for name in ACCOUNT_NAMES} if CLOUD else {}
if PRIVATE_LOGIN and CLOUD and (any(len(v)<16 or v=='RMGT2026!' for v in ACCOUNT_PASSWORDS.values()) or len(set(ACCOUNT_PASSWORDS.values()))!=len(ACCOUNT_NAMES)):
 raise RuntimeError('Cloud requires eight distinct account passwords, each at least 16 characters.')
LOGIN_ATTEMPTS=defaultdict(deque)

app=FastAPI(title='RMGT Budget Planner')
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
LOCK=threading.RLock(); SOCKETS={}
TYPES=['HOTEL','RESTAURANT','CAFE','LAUNDRY','COMMISSARY','DORMTEL']
REV={'HOTEL':'4010','DORMTEL':'4010','RESTAURANT':'4020','CAFE':'4020','LAUNDRY':'4050','COMMISSARY':'4060'}
COS={'HOTEL':'5030','DORMTEL':'5030','RESTAURANT':'5000','CAFE':'5000','LAUNDRY':'5010','COMMISSARY':'5020'}
FIELDS=['capacity','occupancy','adr','seats','turnover','avg_check','beverage_ratio','banquet_volume','volume','rate','variable_cost_pct']
ACCOUNT_DATA=[
 ('4010','Rooms & dormtel revenue','REVENUE','ROOMS'),('4020','Food & beverage revenue','REVENUE','F&B'),('4030','Banquet & events revenue','REVENUE','F&B'),('4040','Other operating revenue','REVENUE','OTHER'),('4050','Laundry revenue','REVENUE','LAUNDRY'),('4060','Commissary revenue','REVENUE','COMMISSARY'),('4070','Non-operating income','REVENUE','NON-OP'),
 ('5000','F&B cost of sales','COS','F&B'),('5010','Laundry direct materials','COS','LAUNDRY'),('5020','Commissary production costs','COS','COMMISSARY'),('5030','Other direct cost of sales','COS','ROOMS'),
 ('6000','Direct labor & wages','PAYROLL','DIRECT'),('6010','Incentives & retirement','PAYROLL','DIRECT'),('6100','Operating supplies','OPEX','DIRECT'),('6110','Linen replacement','OPEX','ROOMS'),('6200','Administrative & general','OPEX','A&G'),('6210','Information technology','OPEX','IT'),('6220','Sales & marketing','OPEX','SALES'),('6230','Property operations & maintenance','OPEX','POM'),('6240','Energy & utilities','OPEX','UTILITIES'),
 ('7000','Rent & lease','FIXED','FIXED'),('7010','Insurance','FIXED','FIXED'),('7020','Property taxes','FIXED','FIXED'),('7030','Management fees','FIXED','FIXED'),('7100','Depreciation & amortization','DEPRECIATION','NON-OP'),('7200','Interest expense','INTEREST','NON-OP'),('7300','Income taxes','TAX','NON-OP')]
ACCOUNT={a[0]:{'code':a[0],'name':a[1],'category':a[2],'usali_group':a[3]} for a in ACCOUNT_DATA}

def utc():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def db():
 path=GUEST_PATH.get()
 if not path and PG:return PG.connect()
 path=path or DB
 path.parent.mkdir(parents=True,exist_ok=True)
 c=sqlite3.connect(str(path),timeout=10,check_same_thread=False);c.row_factory=sqlite3.Row
 c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA journal_mode=WAL');return c

def query(sql,params=(),one=False):
 with LOCK:
  c=db()
  try:
   rows=[dict(r) for r in c.execute(sql,params).fetchall()]
   return (rows[0] if rows else None) if one else rows
  finally:c.close()

def passhash(p,s):return hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(s),150000).hex()
def audit(c,u,entity,key,field,before,after):
 prev=c.execute('SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1').fetchone()
 prev=prev['entry_hash'] if prev else 'GENESIS'; timestamp=utc()
 payload=json.dumps([timestamp,u,entity,str(key),field,before,after,prev],default=str)
 digest=hashlib.sha256(payload.encode()).hexdigest()
 c.execute('INSERT INTO audit_log(ts,user_id,entity,entity_key,field_name,old_value,new_value,prev_hash,entry_hash) VALUES(?,?,?,?,?,?,?,?,?)',(timestamp,u,entity,str(key),field,json.dumps(before),json.dumps(after),prev,digest))

def driver_revenue(typ,year,month,d):
 days=calendar.monthrange(year,month)[1]
 if typ in ('HOTEL','DORMTEL'):v=d['capacity']*days*d['occupancy']/100*d['adr']
 elif typ in ('CAFE','RESTAURANT'):v=d['seats']*d['turnover']*days*d['avg_check']
 else:v=d['volume']*d['rate']
 return round(v,2)

def put(c,sid,year,month,kind,code,amount,user=0,source='MANUAL',expected=None):
 amount=round(float(amount),2)
 if not math.isfinite(amount) or amount<0:raise HTTPException(400,'Amount must be a non-negative finite number.')
 old=c.execute('SELECT amount,version FROM budget_entries WHERE sbu_id=? AND year=? AND month=? AND version_type=? AND account_code=?',(sid,year,month,kind,code)).fetchone()
 rev=old['version'] if old else -1
 if expected is not None and expected!=rev:raise HTTPException(409,'This cell changed elsewhere. Reload before editing.')
 if old:
  if old['amount']!=amount:
   c.execute('UPDATE budget_entries SET amount=?,version=version+1,updated_by=?,source=?,updated_at=? WHERE sbu_id=? AND year=? AND month=? AND version_type=? AND account_code=?',(amount,user,source,utc(),sid,year,month,kind,code))
   audit(c,user,'entry',f'{sid}:{year}:{month}:{kind}:{code}','amount',old['amount'],amount)
  return rev+(old['amount']!=amount)
 c.execute('INSERT INTO budget_entries(sbu_id,year,month,version_type,account_code,amount,updated_by,source,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',(sid,year,month,kind,code,amount,user,source,utc()))
 audit(c,user,'entry',f'{sid}:{year}:{month}:{kind}:{code}','amount',None,amount)
 return 0

def init():
 with LOCK:
  c=db()
  try:
   c.executescript('''
   CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT UNIQUE,password_salt TEXT,password_hash TEXT,role TEXT,sbu_id INTEGER,cost_center TEXT);
   CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER NOT NULL,expires_at INTEGER NOT NULL DEFAULT 0);
   CREATE TABLE IF NOT EXISTS sbus(id INTEGER PRIMARY KEY,code TEXT UNIQUE NOT NULL,name TEXT NOT NULL,business_type TEXT NOT NULL,currency TEXT DEFAULT 'PHP',is_active INTEGER DEFAULT 1);
   CREATE TABLE IF NOT EXISTS accounts(code TEXT PRIMARY KEY,name TEXT,category TEXT,usali_group TEXT);
   CREATE TABLE IF NOT EXISTS plans(id INTEGER PRIMARY KEY,sbu_id INTEGER,year INTEGER,stage TEXT DEFAULT 'SET_UP',current_period INTEGER DEFAULT 1,inflation REAL DEFAULT 0,wage_increase REAL DEFAULT 0,utilities_increase REAL DEFAULT 0,discount REAL DEFAULT 0,retirement REAL DEFAULT 0,fee_rate REAL DEFAULT 0,tax_rate REAL DEFAULT 0,profit_target REAL DEFAULT 0,assumptions_confirmed INTEGER DEFAULT 0,review_note TEXT DEFAULT '',signed_by INTEGER,signed_at TEXT,released_by INTEGER,released_at TEXT,version INTEGER DEFAULT 0,UNIQUE(sbu_id,year));
   CREATE TABLE IF NOT EXISTS drivers(id INTEGER PRIMARY KEY,sbu_id INTEGER,year INTEGER,month INTEGER,capacity REAL DEFAULT 0,occupancy REAL DEFAULT 0,adr REAL DEFAULT 0,seats REAL DEFAULT 0,turnover REAL DEFAULT 0,avg_check REAL DEFAULT 0,beverage_ratio REAL DEFAULT 0,banquet_volume REAL DEFAULT 0,volume REAL DEFAULT 0,rate REAL DEFAULT 0,variable_cost_pct REAL DEFAULT 0,version INTEGER DEFAULT 0,updated_at TEXT,UNIQUE(sbu_id,year,month));
   CREATE TABLE IF NOT EXISTS budget_entries(id INTEGER PRIMARY KEY,sbu_id INTEGER,year INTEGER,month INTEGER,version_type TEXT,account_code TEXT REFERENCES accounts(code),amount REAL DEFAULT 0,version INTEGER DEFAULT 0,source TEXT DEFAULT 'MANUAL',updated_by INTEGER,updated_at TEXT,UNIQUE(sbu_id,year,month,version_type,account_code));
   CREATE TABLE IF NOT EXISTS hr_headcount(id INTEGER PRIMARY KEY,sbu_id INTEGER,year INTEGER,month INTEGER,headcount INTEGER,UNIQUE(sbu_id,year,month));
   CREATE TABLE IF NOT EXISTS variance_notes(id INTEGER PRIMARY KEY,sbu_id INTEGER,year INTEGER,month INTEGER,note TEXT,UNIQUE(sbu_id,year,month));
   CREATE TABLE IF NOT EXISTS transfers(id INTEGER PRIMARY KEY,seller_sbu_id INTEGER,buyer_sbu_id INTEGER,year INTEGER,month INTEGER,amount REAL,description TEXT,created_by INTEGER);
   CREATE TABLE IF NOT EXISTS audit_log(id INTEGER PRIMARY KEY,ts TEXT,user_id INTEGER,entity TEXT,entity_key TEXT,field_name TEXT,old_value TEXT,new_value TEXT,prev_hash TEXT,entry_hash TEXT);
   CREATE TABLE IF NOT EXISTS manpower_plans(id INTEGER PRIMARY KEY,sbu_id INTEGER,year INTEGER,month INTEGER,headcount INTEGER DEFAULT 0,avg_wage REAL DEFAULT 0,benefit_pct REAL DEFAULT 0,version INTEGER DEFAULT 0,UNIQUE(sbu_id,year,month));
   CREATE TABLE IF NOT EXISTS capex_items(id INTEGER PRIMARY KEY,sbu_id INTEGER,year INTEGER,month INTEGER,description TEXT,amount REAL,created_by INTEGER);
   CREATE INDEX IF NOT EXISTS ix_entry ON budget_entries(sbu_id,year,version_type);
   ''')
   if not any(x['name']=='capex_reviewed' for x in c.execute('PRAGMA table_info(plans)').fetchall()):c.execute('ALTER TABLE plans ADD COLUMN capex_reviewed INTEGER DEFAULT 0')
   for a in ACCOUNT_DATA:c.execute('INSERT OR IGNORE INTO accounts VALUES(?,?,?,?)',a)
   if not c.execute('SELECT 1 FROM sbus LIMIT 1').fetchone():
    units=[('RMGT-HOTEL','RMGT Grand Hotel','HOTEL'),('RMGT-REST','RMGT Bistro','RESTAURANT'),('RMGT-CAFE','RMGT Coffee House','CAFE'),('RMGT-LAUND','RMGT Laundry Hub','LAUNDRY'),('RMGT-COMM','RMGT Central Commissary','COMMISSARY'),('RMGT-DORM','RMGT Dormtel','DORMTEL')]
    for code,name,typ in units:
     sid=c.execute('INSERT INTO sbus(code,name,business_type) VALUES(?,?,?)',(code,name,typ)).lastrowid
     # New workspace: structure only. No financial records, historical imports,
     # staffing, assets, internal transfers or approvals are populated automatically.
     c.execute("INSERT INTO plans(sbu_id,year,stage) VALUES(?,2027,'SET_UP')",(sid,))
    def mkuser(name,role,sid=None,center=None):
     salt=secrets.token_hex(16);c.execute('INSERT INTO users(username,password_salt,password_hash,role,sbu_id,cost_center) VALUES(?,?,?,?,?,?)',(name,salt,passhash(ACCOUNT_PASSWORDS.get(name,PASSWORD),salt),role,sid,center))
    if GUEST_PATH.get():
     salt=secrets.token_hex(16);c.execute('INSERT INTO users(username,password_salt,password_hash,role) VALUES(?,?,?,?)',('visitor',salt,passhash(secrets.token_urlsafe(32),salt),'ADMIN'))
    else:
     mkuser('admin','ADMIN');mkuser('gm_hotel','GM',1);mkuser('gm_rest','GM',2);mkuser('gm_cafe','GM',3);mkuser('gm_laundry','GM',4);mkuser('gm_comm','GM',5);mkuser('gm_dorm','GM',6);mkuser('head_cafe','HEAD',3,'F&B')
   if 'expires_at' not in {row['name'] for row in c.execute('PRAGMA table_info(sessions)')}:
    c.execute('ALTER TABLE sessions ADD COLUMN expires_at INTEGER NOT NULL DEFAULT 0')
   if not any(x['name']=='is_enabled' for x in c.execute('PRAGMA table_info(users)').fetchall()):c.execute('ALTER TABLE users ADD COLUMN is_enabled INTEGER NOT NULL DEFAULT 1')
   c.executescript('''CREATE TABLE IF NOT EXISTS player_scores(user_id INTEGER NOT NULL,game TEXT NOT NULL,score INTEGER NOT NULL,played_at TEXT NOT NULL,PRIMARY KEY(user_id,game));''')
   c.execute('DELETE FROM sessions WHERE expires_at<=?',(int(time.time()),))
   if CLOUD and not GUEST_PATH.get():
    # Synchronize only changed passwords; preserve budgets and revoke affected sessions.
    for name,password in ACCOUNT_PASSWORDS.items():
     row=c.execute('SELECT * FROM users WHERE username=?',(name,)).fetchone()
     if row is None:raise RuntimeError('Missing configured account: '+name)
     if not hmac.compare_digest(passhash(password,row['password_salt']),row['password_hash']):
      salt=secrets.token_hex(16)
      c.execute('UPDATE users SET password_salt=?,password_hash=? WHERE id=?',(salt,passhash(password,salt),row['id']))
      c.execute('DELETE FROM sessions WHERE user_id=?',(row['id'],))
   c.commit()
  finally:c.close()
if PRIVATE_LOGIN:init()

class Login(BaseModel):username:str;password:str
class NewSBU(BaseModel):code:str;name:str;business_type:str
class NewPlan(BaseModel):sbu_id:int;year:int
class Setup(BaseModel):current_period:int;inflation:float;wage_increase:float;utilities_increase:float;discount:float;retirement:float;fee_rate:float;tax_rate:float;profit_target:float;assumptions_confirmed:bool;expected_version:int
class Driver(BaseModel):month:int;values:dict[str,float];expected_version:int
class Entry(BaseModel):month:int;account_code:str;amount:float;expected_version:int
class Upload(BaseModel):sbu_id:int;year:int;version_type:str;csv_text:str
class Note(BaseModel):month:int;note:str
class Forecast(BaseModel):sbu_id:int;year:int;method:str='last3';apply:bool=False
class Macro(BaseModel):year:int;sbu_ids:list[int];wage_increase:float;utilities_increase:float;apply:bool=False
class Transfer(BaseModel):seller_sbu_id:int;buyer_sbu_id:int;year:int;month:int;amount:float;description:str
class Manpower(BaseModel):month:int;headcount:int;avg_wage:float;benefit_pct:float;expected_version:int
class Capex(BaseModel):month:int;description:str;amount:float

def user(authorization:Optional[str]=Header(None)):
 if not authorization or not authorization.startswith('Bearer '):raise HTTPException(401,'Start a budgeting session first.')
 if not GUEST_PATH.get() and not PRIVATE_LOGIN:raise HTTPException(401,'Start a new budgeting session.')
 row=query('SELECT u.id,u.username,u.role,u.sbu_id,u.cost_center FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=? AND s.expires_at>? AND u.is_enabled=1',(authorization[7:],int(time.time())),True)
 if not row:raise HTTPException(401,'Session expired; please sign in again.')
 if GUEST_PATH.get():row['guest']=True
 return row

def access(u,sid,role=None,account=None):
 if u['role']!='ADMIN' and int(u['sbu_id'] or 0)!=int(sid):raise HTTPException(403,'This SBU is outside your access scope.')
 if role and u['role'] not in role:raise HTTPException(403,'Your role cannot perform this action.')
 if account and u['role']=='HEAD' and ACCOUNT[account]['usali_group']!=u['cost_center']:raise HTTPException(403,'Account is outside your assigned cost center.')

def plan(sid,year):
 p=query('SELECT * FROM plans WHERE sbu_id=? AND year=?',(sid,year),True)
 if not p:raise HTTPException(404,'Plan not found: create a budget year first.')
 return p

def editable(u,sid,year,stages=('BUILD',),roles=('ADMIN','GM','HEAD')):
 access(u,sid,roles);p=plan(sid,year)
 if p['stage'] not in stages:raise HTTPException(409,f"Plan stage is {p['stage']}; this section is locked.")
 return p

async def broadcast(sid,year):
 for ws,u in list(SOCKETS.items()):
  if u.get('_realm')!=GUEST_PATH.get():continue
  if not query('SELECT token FROM sessions WHERE token=? AND expires_at>?',(u['_token'],int(time.time())),True):
   SOCKETS.pop(ws,None)
   try:await ws.close(code=1008)
   except Exception:pass
   continue
  if u['role']=='ADMIN' or u['sbu_id']==sid:
   try:await ws.send_json({'event':'changed','sbu_id':sid,'year':year})
   except Exception:SOCKETS.pop(ws,None)

@app.get('/')
def index():return FileResponse(ROOT/'static'/'index.html')
@app.get('/api/health')
def health():return {'ok':True,'app':'RMGT Budget Planner','storage':('postgresql' if PG else 'sqlite') if PRIVATE_LOGIN and not GUEST_PATH.get() else 'guest-sqlite-temporary','guest_mode':True}

# Guest tokens are high-entropy capabilities for a single isolated practice database.
def guest_file(token):
 if not GUEST_RE.fullmatch(token):return None
 return GUEST_ROOT/(hashlib.sha256(token.encode()).hexdigest()+'.sqlite3')

class GuestRouting:
 def __init__(self,app):self.app=app
 async def __call__(self,scope,receive,send):
  token=''
  if scope['type']=='http':
   auth=dict(scope.get('headers',[])).get(b'authorization',b'').decode('latin1')
   if auth.startswith('Bearer '):token=auth[7:]
  elif scope['type']=='websocket':token=parse_qs(scope.get('query_string',b'').decode('latin1')).get('token',[''])[0]
  path=guest_file(token)
  if path and not path.is_file():path=None
  marker=GUEST_PATH.set(path)
  try:await self.app(scope,receive,send)
  finally:GUEST_PATH.reset(marker)

app.add_middleware(GuestRouting)
GUEST_ATTEMPTS=defaultdict(deque)
GUEST_GLOBAL=deque()
@app.post('/api/guest')
def start_guest(request:Request):
 now=time.time();key=request.client.host if request.client else 'unknown'
 with LOCK:
  for k in list(GUEST_ATTEMPTS):
   if not GUEST_ATTEMPTS[k] or GUEST_ATTEMPTS[k][-1]<now-60:del GUEST_ATTEMPTS[k]
  attempts=GUEST_ATTEMPTS[key]
  while attempts and attempts[0]<now-60:attempts.popleft()
  while GUEST_GLOBAL and GUEST_GLOBAL[0]<now-60:GUEST_GLOBAL.popleft()
  if len(attempts)>=8 or len(GUEST_GLOBAL)>=30:raise HTTPException(429,'Too many new workspaces. Please try again in a minute.')
  attempts.append(now);GUEST_GLOBAL.append(now)
  GUEST_ROOT.mkdir(parents=True,exist_ok=True)
  for old in GUEST_ROOT.glob('*.sqlite3'):
   if old.stat().st_mtime<now-GUEST_TTL-3600 and old not in [v.get('_realm') for v in SOCKETS.values()]:
    for f in (old,Path(str(old)+'-wal'),Path(str(old)+'-shm')):f.unlink(missing_ok=True)
  if len(list(GUEST_ROOT.glob('*.sqlite3')))>=GUEST_LIMIT:raise HTTPException(503,'Practice workspace capacity reached. Please try again later.')
  token='guest_'+secrets.token_urlsafe(32);path=guest_file(token);marker=GUEST_PATH.set(path)
  try:
   init();c=db()
   try:
    r=c.execute("SELECT id FROM users WHERE username='visitor'").fetchone();c.execute('INSERT INTO sessions(token,user_id,expires_at) VALUES(?,?,?)',(token,r['id'],int(now)+GUEST_TTL));c.commit()
   finally:c.close()
  finally:GUEST_PATH.reset(marker)
 return {'token':token,'expires_in':GUEST_TTL}

@app.get('/favicon.ico',include_in_schema=False)
def favicon():return FileResponse(ROOT/'static'/'favicon.ico',media_type='image/x-icon')
@app.post('/api/login')
def login(body:Login,request:Request):
 if not PRIVATE_LOGIN or GUEST_PATH.get():raise HTTPException(403,'Password login is disabled in public practice mode.')
 if CLOUD:
  now=time.monotonic(); key=request.client.host if request.client else 'unknown'
  with LOCK:
   if len(LOGIN_ATTEMPTS)>4096:
    for k in list(LOGIN_ATTEMPTS):
     if not LOGIN_ATTEMPTS[k] or LOGIN_ATTEMPTS[k][-1]<now-60:del LOGIN_ATTEMPTS[k]
    if len(LOGIN_ATTEMPTS)>4096 and key not in LOGIN_ATTEMPTS:raise HTTPException(429,'Too many requests. Try again later.')
   attempts=LOGIN_ATTEMPTS[key]
   while attempts and attempts[0]<now-60:attempts.popleft()
   if len(attempts)>=20:raise HTTPException(429,'Too many login attempts. Try again in a minute.')
   attempts.append(now)
 r=query('SELECT * FROM users WHERE username=?',(body.username.strip(),),True)
 if not r or not r['is_enabled'] or not hmac.compare_digest(passhash(body.password,r['password_salt']),r['password_hash']):raise HTTPException(401,'Incorrect username or password.')
 token=secrets.token_urlsafe(32)
 with LOCK:
  c=db();c.execute('DELETE FROM sessions WHERE expires_at<=?',(int(time.time()),));c.execute('INSERT INTO sessions(token,user_id,expires_at) VALUES(?,?,?)',(token,r['id'],int(time.time())+43200));c.commit();c.close()
 return {'token':token,'user':{k:r[k] for k in ('id','username','role','sbu_id','cost_center')}}
@app.post('/api/logout')
def logout(authorization:Optional[str]=Header(None),u=Depends(user)):
 with LOCK:
  c=db();c.execute('DELETE FROM sessions WHERE token=?',(authorization[7:],));c.commit();c.close()
 return {'ok':True}
@app.get('/api/me')
def me(u=Depends(user)):return u
@app.websocket('/ws')
async def ws_connected(ws:WebSocket,token:str=''):
 if not GUEST_PATH.get() and not PRIVATE_LOGIN:await ws.close(code=1008);return
 u=query('SELECT u.id,u.role,u.sbu_id FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=? AND s.expires_at>? AND u.is_enabled=1',(token,int(time.time())),True)
 if not u:await ws.close(code=1008);return
 await ws.accept();SOCKETS[ws]={**u,'_token':token,'_realm':GUEST_PATH.get()}
 try:
  while True:await ws.receive_text()
 except WebSocketDisconnect:pass
 finally:SOCKETS.pop(ws,None)
@app.get('/api/bootstrap')
def bootstrap(year:int=2027,u=Depends(user)):
 units=query('SELECT * FROM sbus WHERE is_active=1 ORDER BY id')
 if u['role']!='ADMIN':units=[s for s in units if s['id']==u['sbu_id']]
 p=query('SELECT * FROM plans WHERE year=?',(year,))
 return {'user':u,'year':year,'units':units,'plans':[x for x in p if x['sbu_id'] in {s['id'] for s in units}],'accounts':list(ACCOUNT.values()),'types':TYPES}
@app.post('/api/sbus')
async def create_sbu(body:NewSBU,u=Depends(user)):
 if u['role']!='ADMIN':raise HTTPException(403,'Admin required.')
 typ=body.business_type.strip().upper()
 if typ not in TYPES or not body.code.strip() or not body.name.strip():raise HTTPException(400,'Valid code, name, and business type required.')
 with LOCK:
  c=db()
  try:
   sid=c.execute('INSERT INTO sbus(code,name,business_type) VALUES(?,?,?)',(body.code.strip().upper(),body.name.strip(),typ)).lastrowid;c.commit()
  except sqlite3.IntegrityError:raise HTTPException(409,'SBU code already in use.')
  finally:c.close()
 return {'ok':True,'id':sid}
@app.post('/api/plans')
async def create_plan(body:NewPlan,u=Depends(user)):
 access(u,body.sbu_id,('ADMIN','GM'))
 if not 2020<=body.year<=2100:raise HTTPException(400,'Year must be 2020–2100.')
 if not query('SELECT id FROM sbus WHERE id=?',(body.sbu_id,),True):raise HTTPException(404,'SBU not found.')
 with LOCK:
  c=db()
  try:
   c.execute("INSERT INTO plans(sbu_id,year,stage) VALUES(?,?,'SET_UP')",(body.sbu_id,body.year));c.commit()
  except sqlite3.IntegrityError:raise HTTPException(409,'This plan already exists.')
  finally:c.close()
 await broadcast(body.sbu_id,body.year);return {'ok':True}

def financial(rows):
 a=defaultdict(float)
 for r in rows:
  acc=ACCOUNT.get(r['account_code']);
  if acc:a[acc['category']]+=float(r['amount'])
 revenue=a['REVENUE'];cos=a['COS'];pay=a['PAYROLL'];op=a['OPEX'];fixed=a['FIXED']
 gp=revenue-cos;ebitda=gp-pay-op-fixed;ebit=ebitda-a['DEPRECIATION'];ebt=ebit-a['INTEREST']
 result=dict(revenue=revenue,cos=cos,gross_profit=gp,payroll=pay,opex=op,fixed=fixed,total_opex=pay+op+fixed,ebitda=ebitda,ebitda_pct=ebitda/revenue*100 if revenue else 0,depreciation=a['DEPRECIATION'],interest=a['INTEREST'],tax=a['TAX'],ebit=ebit,ebt=ebt,eat=ebt-a['TAX'])
 return {k:round(v,2) for k,v in result.items()}

def finance_for(sid,year,kind='ORIGINAL_BUDGET',to_month=12):
 result=financial(query('SELECT account_code,amount FROM budget_entries WHERE sbu_id=? AND year=? AND month<=? AND version_type=?',(sid,year,to_month,kind)))
 # If no tax provision was booked manually, use the plan's approved tax assumption.
 p=query('SELECT tax_rate FROM plans WHERE sbu_id=? AND year=?',(sid,year),True)
 if p and result['tax']==0 and result['ebt']>0:
  result['tax']=round(result['ebt']*p['tax_rate']/100,2)
  result['eat']=round(result['ebt']-result['tax'],2)
 return result

def quality(sid,year):
 p=plan(sid,year);issues=[]
 if not p['assumptions_confirmed']:issues.append('Confirm approved setup assumptions.')
 for kind,label in [('ACTUAL','Actuals'),('ORIGINAL_BUDGET','Prior budget')]:
  n=query('SELECT COUNT(DISTINCT month) AS n FROM budget_entries WHERE sbu_id=? AND year=? AND version_type=?',(sid,year-1,kind),True)['n']
  if n<12:issues.append(f'{label} mapped for {n}/12 historical months.')
 n=query('SELECT COUNT(*) AS n FROM hr_headcount WHERE sbu_id=? AND year=?',(sid,year-1),True)['n']
 if n<12:issues.append(f'HR headcount mapped for {n}/12 historical months.')
 typ=query('SELECT business_type FROM sbus WHERE id=?',(sid,),True)['business_type']
 complete=0
 for d in query('SELECT * FROM drivers WHERE sbu_id=? AND year=?',(sid,year)):
  keys=['capacity','occupancy','adr'] if typ in ('HOTEL','DORMTEL') else (['seats','turnover','avg_check'] if typ in ('RESTAURANT','CAFE') else ['volume','rate'])
  if all(d[k]>0 for k in keys):complete+=1
 if complete<12:issues.append(f'Operational drivers complete for {complete}/12 months.')
 mp=query('SELECT COUNT(*) AS n FROM manpower_plans WHERE sbu_id=? AND year=? AND headcount>0 AND avg_wage>0',(sid,year),True)['n']
 if mp<12:issues.append(f'Manpower schedules complete for {mp}/12 months.')
 if not p['capex_reviewed']:issues.append('CapEx schedule has not been confirmed as complete (including nil spending).')
 f=finance_for(sid,year)
 if f['revenue']<=0:issues.append('Annual revenue must be positive.')
 if f['ebitda_pct']<p['profit_target']:issues.append(f"EBITDA {f['ebitda_pct']:.1f}% is below target {p['profit_target']:.1f}%.")
 notes={x['month']:x['note'] for x in query('SELECT * FROM variance_notes WHERE sbu_id=? AND year=?',(sid,year))}
 for m in range(1,13):
  new=query("SELECT COALESCE(SUM(e.amount),0) a FROM budget_entries e JOIN accounts a ON e.account_code=a.code WHERE e.sbu_id=? AND e.year=? AND e.month=? AND e.version_type='ORIGINAL_BUDGET' AND a.category='REVENUE'",(sid,year,m),True)['a']
  old=query("SELECT COALESCE(SUM(e.amount),0) a FROM budget_entries e JOIN accounts a ON e.account_code=a.code WHERE e.sbu_id=? AND e.year=? AND e.month=? AND e.version_type='ACTUAL' AND a.category='REVENUE'",(sid,year-1,m),True)['a']
  if old>0 and abs(new/old-1)>.25 and not notes.get(m,'').strip():issues.append(f'Month {m}: >25% revenue variance needs justification.')
 return {'pass':not issues,'issues':issues,'driver_months':complete,'annual':f}

@app.get('/api/sbus/{sid}/plans/{year}')
def detail(sid:int,year:int,u=Depends(user)):
 access(u,sid)
 unit=query('SELECT * FROM sbus WHERE id=?',(sid,),True)
 if not unit:raise HTTPException(404,'SBU not found.')
 return {'unit':unit,'plan':plan(sid,year),'drivers':query('SELECT * FROM drivers WHERE sbu_id=? AND year=? ORDER BY month',(sid,year)),
 'entries':query('SELECT e.*,a.name,a.category,a.usali_group FROM budget_entries e JOIN accounts a ON e.account_code=a.code WHERE e.sbu_id=? AND e.year IN (?,?) ORDER BY year,month,account_code',(sid,year,year-1)),
 'prior_prior_actual':query("SELECT * FROM budget_entries WHERE sbu_id=? AND year=? AND version_type='ACTUAL'",(sid,year-2)),
 'hr':query('SELECT * FROM hr_headcount WHERE sbu_id=? AND year=? ORDER BY month',(sid,year-1)),
 'manpower':query('SELECT * FROM manpower_plans WHERE sbu_id=? AND year=? ORDER BY month',(sid,year)),
 'capex':query('SELECT * FROM capex_items WHERE sbu_id=? AND year=? ORDER BY month,id',(sid,year)),
 'notes':query('SELECT * FROM variance_notes WHERE sbu_id=? AND year=?',(sid,year)),
 'transfers':query('SELECT t.*,s.name seller,b.name buyer FROM transfers t JOIN sbus s ON s.id=t.seller_sbu_id JOIN sbus b ON b.id=t.buyer_sbu_id WHERE t.year=? AND (t.seller_sbu_id=? OR t.buyer_sbu_id=?)',(year,sid,sid)),
 'qc':quality(sid,year)}

@app.put('/api/sbus/{sid}/plans/{year}/setup')
async def setup(sid:int,year:int,body:Setup,u=Depends(user)):
 p=editable(u,sid,year,('SET_UP','REFRESH','BUILD'),('ADMIN','GM'))
 if p['version']!=body.expected_version:raise HTTPException(409,'Setup was changed in another session. Reload.')
 vals=body.model_dump(exclude={'expected_version'});vals['assumptions_confirmed']=int(vals['assumptions_confirmed'])
 for k,v in vals.items():
  if not math.isfinite(v) or k=='current_period' and not 1<=v<=12 or k!='current_period' and k!='assumptions_confirmed' and not -50<=v<=100:
   raise HTTPException(400,'Invalid setup assumption '+k)
 with LOCK:
  c=db()
  try:
   for k,v in vals.items():
    if p[k]!=v:audit(c,u['id'],'setup',f'{sid}:{year}',k,p[k],v)
   c.execute('UPDATE plans SET '+','.join(f'{x}=?' for x in vals)+',version=version+1 WHERE sbu_id=? AND year=?',(*vals.values(),sid,year));c.commit()
  except:c.rollback();raise
  finally:c.close()
 await broadcast(sid,year);return {'ok':True}

@app.put('/api/sbus/{sid}/plans/{year}/drivers')
async def save_driver(sid:int,year:int,body:Driver,u=Depends(user)):
 editable(u,sid,year)
 typ=query('SELECT business_type FROM sbus WHERE id=?',(sid,),True)['business_type']
 if u['role']=='HEAD' and u['cost_center'] not in {'F&B','ROOMS','LAUNDRY','COMMISSARY'}:raise HTTPException(403,'Department does not own driver schedule.')
 if not 1<=body.month<=12 or set(body.values)-set(FIELDS):raise HTTPException(400,'Invalid driver month or field.')
 if not body.values:raise HTTPException(400,'No driver values.')
 for k,v in body.values.items():
  if not math.isfinite(v) or v<0 or k in ('occupancy','beverage_ratio','variable_cost_pct') and v>100:raise HTTPException(400,'Invalid driver value for '+k)
 with LOCK:
  c=db()
  try:
   row=c.execute('SELECT * FROM drivers WHERE sbu_id=? AND year=? AND month=?',(sid,year,body.month)).fetchone()
   old=dict(row) if row else {f:0 for f in FIELDS}
   if (row['version'] if row else 0)!=body.expected_version:raise HTTPException(409,'Driver changed elsewhere. Reload.')
   vals={f:body.values.get(f,old[f]) for f in FIELDS}
   if row:c.execute('UPDATE drivers SET '+','.join(f'{k}=?' for k in FIELDS)+',version=version+1,updated_at=? WHERE id=?',(*vals.values(),utc(),row['id']))
   else:c.execute('INSERT INTO drivers(sbu_id,year,month,'+','.join(FIELDS)+',updated_at) VALUES('+','.join('?' for _ in range(len(FIELDS)+4))+')',(sid,year,body.month,*vals.values(),utc()))
   for k in FIELDS:
    if old[k]!=vals[k]:audit(c,u['id'],'driver',f'{sid}:{year}:{body.month}',k,old[k],vals[k])
   rev=driver_revenue(typ,year,body.month,vals);cost=round(rev*vals['variable_cost_pct']/100,2)
   put(c,sid,year,body.month,'ORIGINAL_BUDGET',REV[typ],rev,u['id'],'DRIVER')
   put(c,sid,year,body.month,'ORIGINAL_BUDGET',COS[typ],cost,u['id'],'DRIVER')
   c.commit()
  except:c.rollback();raise
  finally:c.close()
 await broadcast(sid,year);return {'ok':True,'revenue':rev,'cos':cost}

@app.put('/api/sbus/{sid}/plans/{year}/entry')
async def save_entry(sid:int,year:int,body:Entry,u=Depends(user)):
 editable(u,sid,year)
 if body.account_code not in ACCOUNT or not 1<=body.month<=12:raise HTTPException(400,'Unknown GL account or invalid month.')
 access(u,sid,account=body.account_code)
 typ=query('SELECT business_type FROM sbus WHERE id=?',(sid,),True)['business_type']
 if body.account_code in (REV[typ],COS[typ]):raise HTTPException(400,'This cell is generated from the operational driver schedule.')
 with LOCK:
  c=db()
  try:
   version=put(c,sid,year,body.month,'ORIGINAL_BUDGET',body.account_code,body.amount,u['id'],expected=body.expected_version);c.commit()
  except:c.rollback();raise
  finally:c.close()
 await broadcast(sid,year);return {'ok':True,'version':version}

@app.post('/api/import')
async def import_data(body:Upload,u=Depends(user)):
 access(u,body.sbu_id,('ADMIN','GM'))
 editable(u,body.sbu_id,body.year+1,('REFRESH','BUILD'),('ADMIN','GM'))
 kind=body.version_type
 if kind not in ('ACTUAL','ORIGINAL_BUDGET','HR'):raise HTTPException(400,'Use ACTUAL, ORIGINAL_BUDGET or HR.')
 reader=csv.DictReader(io.StringIO(body.csv_text.lstrip('\ufeff')))
 required={'period_month','headcount'} if kind=='HR' else {'period_month','account_code','amount'}
 if not reader.fieldnames or not required.issubset(reader.fieldnames):raise HTTPException(400,'Required CSV columns: '+', '.join(sorted(required)))
 rows=[];seen=set()
 for lineno,r in enumerate(reader,2):
  try:
   month=int(r['period_month']);acc='HR' if kind=='HR' else r['account_code'].strip();value=int(r['headcount']) if kind=='HR' else float(r['amount'])
  except (TypeError,ValueError,AttributeError):raise HTTPException(400,f'Malformed CSV line {lineno}')
  if not 1<=month<=12 or not math.isfinite(value) or value<0:raise HTTPException(400,f'Invalid month/amount line {lineno}')
  if kind!='HR' and acc not in ACCOUNT:raise HTTPException(400,f'Unmapped GL code {acc} on line {lineno}')
  if (month,acc) in seen:raise HTTPException(400,f'Duplicate mapping key on line {lineno}: month {month}, {acc}')
  seen.add((month,acc));rows.append((month,acc,value))
 if not rows:raise HTTPException(400,'CSV has no records.')
 with LOCK:
  c=db()
  try:
   for month,acc,value in rows:
    if kind=='HR':
     before=c.execute('SELECT headcount FROM hr_headcount WHERE sbu_id=? AND year=? AND month=?',(body.sbu_id,body.year,month)).fetchone()
     c.execute('INSERT INTO hr_headcount(sbu_id,year,month,headcount) VALUES(?,?,?,?) ON CONFLICT(sbu_id,year,month) DO UPDATE SET headcount=excluded.headcount',(body.sbu_id,body.year,month,value))
     audit(c,u['id'],'hr',f'{body.sbu_id}:{body.year}:{month}','headcount',before['headcount'] if before else None,value)
    else:put(c,body.sbu_id,body.year,month,kind,acc,value,u['id'],'IMPORT')
   c.commit()
  except:c.rollback();raise
  finally:c.close()
 await broadcast(body.sbu_id,body.year+1)
 return {'ok':True,'rows':len(rows),'months':len({r[0] for r in rows})}

@app.put('/api/sbus/{sid}/plans/{year}/note')
async def note(sid:int,year:int,body:Note,u=Depends(user)):
 editable(u,sid,year,('BUILD','REVIEW'))
 if not 1<=body.month<=12:raise HTTPException(400,'Month must be 1–12.')
 with LOCK:
  c=db()
  try:
   old=c.execute('SELECT note FROM variance_notes WHERE sbu_id=? AND year=? AND month=?',(sid,year,body.month)).fetchone()
   c.execute('INSERT INTO variance_notes(sbu_id,year,month,note) VALUES(?,?,?,?) ON CONFLICT(sbu_id,year,month) DO UPDATE SET note=excluded.note',(sid,year,body.month,body.note.strip()))
   audit(c,u['id'],'variance',f'{sid}:{year}:{body.month}','note',old['note'] if old else None,body.note.strip());c.commit()
  finally:c.close()
 await broadcast(sid,year);return {'ok':True}

@app.post('/api/sbus/{sid}/plans/{year}/advance')
async def advance(sid:int,year:int,u=Depends(user)):
 access(u,sid,('ADMIN','GM'));p=plan(sid,year)
 transitions={'SET_UP':'REFRESH','REFRESH':'BUILD','BUILD':'REVIEW'}
 if p['stage'] not in transitions:raise HTTPException(409,'REVIEW needs GM sign-off, then corporate release.')
 qc=quality(sid,year)
 if p['stage']=='SET_UP' and not p['assumptions_confirmed']:raise HTTPException(409,'Setup gate: confirm assumptions first.')
 if p['stage']=='REFRESH':
  failed=[x for x in qc['issues'] if 'historical months' in x]
  if failed:raise HTTPException(409,'Refresh gate: '+' '.join(failed))
 if p['stage']=='BUILD':
  failed=[x for x in qc['issues'] if 'drivers' in x or 'Annual revenue' in x or 'Manpower' in x or 'CapEx' in x]
  if failed:raise HTTPException(409,'Build gate: '+' '.join(failed))
 nxt=transitions[p['stage']]
 with LOCK:
  c=db();c.execute('UPDATE plans SET stage=?,version=version+1 WHERE sbu_id=? AND year=?',(nxt,sid,year))
  audit(c,u['id'],'workflow',f'{sid}:{year}','stage',p['stage'],nxt);c.commit();c.close()
 await broadcast(sid,year);return {'ok':True,'stage':nxt}

@app.post('/api/sbus/{sid}/plans/{year}/signoff')
async def signoff(sid:int,year:int,u=Depends(user)):
 access(u,sid,('ADMIN','GM') if u.get('guest') else ('GM',));p=plan(sid,year)
 if p['stage']!='REVIEW':raise HTTPException(409,'Review stage is required.')
 qc=quality(sid,year)
 if not qc['pass']:raise HTTPException(409,'QC failed: '+' '.join(qc['issues']))
 with LOCK:
  c=db();c.execute('UPDATE plans SET signed_by=?,signed_at=?,version=version+1 WHERE sbu_id=? AND year=?',(u['id'],utc(),sid,year))
  audit(c,u['id'],'approval',f'{sid}:{year}','practice_gm_signoff' if u.get('guest') else 'gm_signoff',None,u['username']);c.commit();c.close()
 await broadcast(sid,year);return {'ok':True}

@app.post('/api/sbus/{sid}/plans/{year}/release')
async def release(sid:int,year:int,u=Depends(user)):
 if u['role']!='ADMIN':raise HTTPException(403,'Corporate FP&A role required to release.')
 p=plan(sid,year)
 if p['stage']!='REVIEW' or not p['signed_by']:raise HTTPException(409,'GM sign-off and review are required.')
 qc=quality(sid,year)
 if not qc['pass']:raise HTTPException(409,'QC failed: '+' '.join(qc['issues']))
 with LOCK:
  c=db();c.execute("UPDATE plans SET stage='RELEASED',released_by=?,released_at=?,version=version+1 WHERE sbu_id=? AND year=?",(u['id'],utc(),sid,year))
  audit(c,u['id'],'workflow',f'{sid}:{year}','stage','REVIEW','RELEASED');c.commit();c.close()
 await broadcast(sid,year);return {'ok':True}

@app.put('/api/sbus/{sid}/plans/{year}/manpower')
async def save_manpower(sid:int,year:int,body:Manpower,u=Depends(user)):
 editable(u,sid,year)
 if u['role']=='HEAD' and u['cost_center'] not in ('F&B','ROOMS','LAUNDRY','COMMISSARY','DIRECT'):
  raise HTTPException(403,'This cost center does not own manpower plans.')
 if not 1<=body.month<=12 or not 0<=body.headcount<=100000 or not 0<=body.avg_wage<=1e8 or not 0<=body.benefit_pct<=100:
  raise HTTPException(400,'Invalid manpower data.')
 with LOCK:
  c=db()
  try:
   old=c.execute('SELECT * FROM manpower_plans WHERE sbu_id=? AND year=? AND month=?',(sid,year,body.month)).fetchone()
   v=old['version'] if old else 0
   if v!=body.expected_version:raise HTTPException(409,'Manpower revision conflict. Reload.')
   c.execute('INSERT INTO manpower_plans(sbu_id,year,month,headcount,avg_wage,benefit_pct,version) VALUES(?,?,?,?,?,?,0) ON CONFLICT(sbu_id,year,month) DO UPDATE SET headcount=excluded.headcount,avg_wage=excluded.avg_wage,benefit_pct=excluded.benefit_pct,version=manpower_plans.version+1',(sid,year,body.month,body.headcount,body.avg_wage,body.benefit_pct))
   audit(c,u['id'],'manpower',f'{sid}:{year}:{body.month}','plan',dict(old) if old else None,body.model_dump())
   monthly=round(body.headcount*body.avg_wage,2)
   put(c,sid,year,body.month,'ORIGINAL_BUDGET','6000',monthly,u['id'],'MANPOWER')
   put(c,sid,year,body.month,'ORIGINAL_BUDGET','6010',monthly*body.benefit_pct/100,u['id'],'MANPOWER')
   c.commit()
  except:c.rollback();raise
  finally:c.close()
 await broadcast(sid,year);return {'ok':True,'monthly_payroll':monthly}

@app.post('/api/sbus/{sid}/plans/{year}/capex')
async def add_capex(sid:int,year:int,body:Capex,u=Depends(user)):
 editable(u,sid,year)
 if not 1<=body.month<=12 or not body.description.strip() or not math.isfinite(body.amount) or body.amount<0:raise HTTPException(400,'CapEx requires a valid month, description and amount.')
 with LOCK:
  c=db()
  try:
   ident=c.execute('INSERT INTO capex_items(sbu_id,year,month,description,amount,created_by) VALUES(?,?,?,?,?,?)',(sid,year,body.month,body.description.strip(),body.amount,u['id'])).lastrowid
   audit(c,u['id'],'capex',f'{sid}:{year}:{ident}','amount',None,body.amount);c.execute('UPDATE plans SET capex_reviewed=0 WHERE sbu_id=? AND year=?',(sid,year));c.commit()
  finally:c.close()
 await broadcast(sid,year);return {'ok':True,'id':ident}

@app.delete('/api/sbus/{sid}/plans/{year}/capex/{ident}')
async def delete_capex(sid:int,year:int,ident:int,u=Depends(user)):
 editable(u,sid,year)
 with LOCK:
  c=db()
  try:
   old=c.execute('SELECT amount FROM capex_items WHERE id=? AND sbu_id=? AND year=?',(ident,sid,year)).fetchone()
   if not old:raise HTTPException(404,'CapEx item not found.')
   c.execute('DELETE FROM capex_items WHERE id=?',(ident,));audit(c,u['id'],'capex',f'{sid}:{year}:{ident}','amount',old['amount'],None)
   c.execute('UPDATE plans SET capex_reviewed=0 WHERE sbu_id=? AND year=?',(sid,year));c.commit()
  except:c.rollback();raise
  finally:c.close()
 await broadcast(sid,year);return {'ok':True}

@app.post('/api/sbus/{sid}/plans/{year}/capex-review')
async def capex_review(sid:int,year:int,u=Depends(user)):
 editable(u,sid,year,('BUILD','REVIEW'),('ADMIN','GM'))
 with LOCK:
  c=db();c.execute('UPDATE plans SET capex_reviewed=1 WHERE sbu_id=? AND year=?',(sid,year));audit(c,u['id'],'capex',f'{sid}:{year}','schedule_confirmed',False,True);c.commit();c.close()
 await broadcast(sid,year);return {'ok':True}

@app.get('/api/reports')
def reports(year:int=2027,version:str='ORIGINAL_BUDGET',month:int=12,u=Depends(user)):
 if version not in ('ORIGINAL_BUDGET','LE_FORECAST','ACTUAL') or not 1<=month<=12:raise HTTPException(400,'Invalid version or period.')
 units=query('SELECT * FROM sbus WHERE is_active=1 ORDER BY id')
 if u['role']!='ADMIN':units=[s for s in units if s['id']==u['sbu_id']]
 result=[]
 for s in units:
  f=finance_for(s['id'],year,version,month);past=finance_for(s['id'],year-1,'ACTUAL',month)
  dr=query('SELECT * FROM drivers WHERE sbu_id=? AND year=? AND month<=?',(s['id'],year,month))
  nights=sum(d['capacity']*calendar.monthrange(year,d['month'])[1]*d['occupancy']/100 for d in dr) if s['business_type'] in ('HOTEL','DORMTEL') else 0
  arn=sum(d['capacity']*calendar.monthrange(year,d['month'])[1] for d in dr) if s['business_type'] in ('HOTEL','DORMTEL') else 0
  covers=sum(d['seats']*d['turnover']*calendar.monthrange(year,d['month'])[1] for d in dr) if s['business_type'] in ('CAFE','RESTAURANT') else 0
  capex_total=query('SELECT COALESCE(SUM(amount),0) a FROM capex_items WHERE sbu_id=? AND year=? AND month<=?',(s['id'],year,month),True)['a']
  room_revenue=query("SELECT COALESCE(SUM(amount),0) a FROM budget_entries WHERE sbu_id=? AND year=? AND month<=? AND version_type=? AND account_code='4010'",(s['id'],year,month,version),True)['a']
  metrics={'capex':round(capex_total,2),'occupancy':round(nights/arn*100,2) if arn else 0,'adr':round(room_revenue/nights,2) if nights else 0,'revpar':round(room_revenue/arn,2) if arn else 0,'cost_per_occupied_room':round((f['cos']+f['payroll']+f['opex'])/nights,2) if nights else 0,'room_nights':round(nights,2),'available_room_nights':round(arn,2),'covers':round(covers,2)}
  p=query('SELECT stage,profit_target FROM plans WHERE sbu_id=? AND year=?',(s['id'],year),True)
  result.append({'unit':s,'finance':f,'prior':past,'variance_revenue':round(f['revenue']-past['revenue'],2),'variance_pct':round((f['revenue']/past['revenue']-1)*100,2) if past['revenue'] else 0,'metrics':metrics,'stage':p['stage'] if p else 'NO PLAN','profit_target':p['profit_target'] if p else 0})
 transfers=query('SELECT t.*,s.name seller,b.name buyer FROM transfers t JOIN sbus s ON s.id=t.seller_sbu_id JOIN sbus b ON b.id=t.buyer_sbu_id WHERE t.year=? AND t.month<=? ORDER BY t.month',(year,month)) if u['role']=='ADMIN' and version=='ORIGINAL_BUDGET' else []
 # Transfers are already booked as seller revenue & buyer COS. Do not add them twice.
 eliminated=round(sum(t['amount'] for t in transfers),2)
 total={k:round(sum(row['finance'][k] for row in result),2) for k in ('revenue','cos','gross_profit','payroll','opex','fixed','total_opex','ebitda','depreciation','interest','tax','ebit','ebt','eat')}
 total['revenue']=round(total['revenue']-eliminated,2);total['cos']=round(total['cos']-eliminated,2)
 total['gross_profit']=round(total['revenue']-total['cos'],2)
 total['ebitda_pct']=round(total['ebitda']/total['revenue']*100,2) if total['revenue'] else 0
 monthly=[]
 for m in range(1,13):
  f=financial([r for s in units for r in query('SELECT account_code,amount FROM budget_entries WHERE sbu_id=? AND year=? AND month=? AND version_type=?',(s['id'],year,m,version))])
  elim=sum(t['amount'] for t in transfers if t['month']==m)
  monthly.append({'month':m,'revenue':round(f['revenue']-elim,2),'cos':round(f['cos']-elim,2),'ebitda':f['ebitda']})
 return {'year':year,'month':month,'version':version,'units':result,'consolidated':total,'eliminations':eliminated,'transfers':transfers,'monthly':monthly}

@app.post('/api/forecast')
async def forecast(body:Forecast,u=Depends(user)):
 access(u,body.sbu_id,('ADMIN','GM') if body.apply else None)
 if body.method not in ('last3','last12','yoy'):raise HTTPException(400,'Choose last3, last12 or yoy.')
 p=plan(body.sbu_id,body.year)
 if body.apply:editable(u,body.sbu_id,body.year,('BUILD','REVIEW'),('ADMIN','GM'))
 raw=query('SELECT account_code,year,month,version_type,amount FROM budget_entries WHERE sbu_id=? AND year IN (?,?,?)',(body.sbu_id,body.year-2,body.year-1,body.year))
 lut={(r['account_code'],r['year'],r['month'],r['version_type']):r['amount'] for r in raw}
 accounts=sorted({r['account_code'] for r in raw if r['year'] in (body.year-1,body.year)})
 rows=[]
 for code in accounts:
  actual=[lut.get((code,body.year,m,'ACTUAL')) for m in range(1,p['current_period']+1)]
  actual=[v for v in actual if v is not None]
  prior=[lut.get((code,body.year-1,m,'ACTUAL'),0) for m in range(1,13)]
  prior2=[lut.get((code,body.year-2,m,'ACTUAL'),0) for m in range(1,13)]
  growth=sum(prior)/sum(prior2)-1 if sum(prior2)>0 else p['inflation']/100
  for m in range(1,13):
   existing=lut.get((code,body.year,m,'ACTUAL'))
   if m<=p['current_period'] and existing is not None:value=existing;origin='ACTUAL'
   elif body.method in ('last3','last12'):
    series=actual or prior;window=3 if body.method=='last3' else 12
    value=statistics.mean(series[-window:]) if series else 0;origin=body.method.upper()
   else:value=prior[m-1]*(1+growth);origin='YOY'
   rows.append({'account_code':code,'month':m,'amount':round(max(0,value),2),'origin':origin})
 if body.apply:
  with LOCK:
   c=db()
   try:
    for r in rows:put(c,body.sbu_id,body.year,r['month'],'LE_FORECAST',r['account_code'],r['amount'],u['id'],'FORECAST')
    c.commit()
   except:c.rollback();raise
   finally:c.close()
  await broadcast(body.sbu_id,body.year)
 return {'ok':True,'rows':rows,'finance':financial(rows),'applied':body.apply,'method':body.method,'current_period':p['current_period']}

@app.post('/api/macro')
async def macro(body:Macro,u=Depends(user)):
 if u['role']!='ADMIN':raise HTTPException(403,'Corporate FP&A required.')
 if not body.sbu_ids:raise HTTPException(400,'Select business units.')
 for n in (body.wage_increase,body.utilities_increase):
  if not math.isfinite(n) or not -50<=n<=100:raise HTTPException(400,'Adjustment must be between -50% and 100%.')
 changes=[]
 for sid in sorted(set(body.sbu_ids)):
  p=plan(sid,body.year)
  if p['stage']=='RELEASED':raise HTTPException(409,'Released scenario is locked.')
  rows=query("SELECT * FROM budget_entries WHERE sbu_id=? AND year=? AND version_type='LE_FORECAST' AND account_code IN ('6000','6010','6240')",(sid,body.year))
  if not rows:raise HTTPException(409,'First apply a LE forecast for each chosen SBU.')
  for r in rows:
   pct=body.utilities_increase if r['account_code']=='6240' else body.wage_increase
   changes.append({'sbu_id':sid,'year':body.year,'month':r['month'],'account_code':r['account_code'],'old':r['amount'],'new':round(r['amount']*(1+pct/100),2)})
 if body.apply:
  with LOCK:
   c=db()
   try:
    for r in changes:put(c,r['sbu_id'],r['year'],r['month'],'LE_FORECAST',r['account_code'],r['new'],u['id'],'MACRO')
    c.commit()
   except:c.rollback();raise
   finally:c.close()
  for sid in set(body.sbu_ids):await broadcast(sid,body.year)
 return {'ok':True,'applied':body.apply,'changes':changes}

@app.post('/api/transfers')
async def transfer(body:Transfer,u=Depends(user)):
 if u['role']!='ADMIN':raise HTTPException(403,'Corporate FP&A required.')
 if not 1<=body.month<=12 or body.amount<=0 or not math.isfinite(body.amount) or body.seller_sbu_id==body.buyer_sbu_id or not body.description.strip():raise HTTPException(400,'Invalid transfer.')
 for sid in (body.seller_sbu_id,body.buyer_sbu_id):
  if plan(sid,body.year)['stage']=='RELEASED':raise HTTPException(409,'Cannot change released transfer.')
 # Validate against the referenced monthly ledger, not an annual total.
 def month_amount(sid,cat):
  r=query('SELECT COALESCE(SUM(e.amount),0) amt FROM budget_entries e JOIN accounts a ON a.code=e.account_code WHERE e.sbu_id=? AND e.year=? AND e.month=? AND e.version_type=? AND a.category=?',(sid,body.year,body.month,'ORIGINAL_BUDGET',cat),True)
  return r['amt']
 if body.amount>month_amount(body.seller_sbu_id,'REVENUE') or body.amount>month_amount(body.buyer_sbu_id,'COS'):
  raise HTTPException(400,'Transfer must already be included in monthly seller revenue and buyer cost of sales.')
 with LOCK:
  c=db()
  try:
   ident=c.execute('INSERT INTO transfers(seller_sbu_id,buyer_sbu_id,year,month,amount,description,created_by) VALUES(?,?,?,?,?,?,?)',(body.seller_sbu_id,body.buyer_sbu_id,body.year,body.month,body.amount,body.description.strip(),u['id'])).lastrowid
   audit(c,u['id'],'transfer',ident,'amount',None,body.amount);c.commit()
  finally:c.close()
 await broadcast(body.seller_sbu_id,body.year);await broadcast(body.buyer_sbu_id,body.year)
 return {'ok':True,'id':ident}
@app.delete('/api/transfers/{ident}')
async def delete_transfer(ident:int,u=Depends(user)):
 if u['role']!='ADMIN':raise HTTPException(403,'Corporate FP&A required.')
 row=query('SELECT * FROM transfers WHERE id=?',(ident,),True)
 if not row:raise HTTPException(404,'No transfer found.')
 for sid in (row['seller_sbu_id'],row['buyer_sbu_id']):
  if plan(sid,row['year'])['stage']=='RELEASED':raise HTTPException(409,'Released transfer is locked.')
 with LOCK:
  c=db()
  try:c.execute('DELETE FROM transfers WHERE id=?',(ident,));audit(c,u['id'],'transfer',ident,'amount',row['amount'],None);c.commit()
  finally:c.close()
 await broadcast(row['seller_sbu_id'],row['year']);return {'ok':True}

@app.get('/api/audit')
def audit_history(sbu_id:Optional[int]=None,limit:int=100,u=Depends(user)):
 if u['role']!='ADMIN':sbu_id=u['sbu_id']
 rows=query("SELECT a.*,COALESCE(u.username,'system') username FROM audit_log a LEFT JOIN users u ON u.id=a.user_id ORDER BY a.id DESC LIMIT 1500")
 if sbu_id:rows=[r for r in rows if r['entity_key'].split(':')[0]==str(sbu_id)]
 return {'rows':rows[:max(1,min(200,limit))]}
@app.get('/api/export.csv')
def export(year:int=2027,version:str='ORIGINAL_BUDGET',u=Depends(user)):
 if version not in ('ORIGINAL_BUDGET','ACTUAL','LE_FORECAST'):raise HTTPException(400,'Invalid version.')
 rows=query('SELECT b.year,b.month,b.version_type,s.code sbu_code,s.name sbu_name,a.code account_code,a.name account_name,a.category,a.usali_group,b.amount,b.source FROM budget_entries b JOIN sbus s ON s.id=b.sbu_id JOIN accounts a ON a.code=b.account_code WHERE b.year=? AND b.version_type=? ORDER BY s.id,b.month,a.code',(year,version))
 if u['role']!='ADMIN':
  code=query('SELECT code FROM sbus WHERE id=?',(u['sbu_id'],),True)['code'];rows=[r for r in rows if r['sbu_code']==code]
 cols=['year','month','version_type','sbu_code','sbu_name','account_code','account_name','category','usali_group','amount','source']
 out=io.StringIO();w=csv.DictWriter(out,fieldnames=cols);w.writeheader();w.writerows(rows)
 data=io.BytesIO(('\ufeff'+out.getvalue()).encode('utf-8'))
 return StreamingResponse(data,media_type='text/csv',headers={'Content-Disposition':f'attachment; filename="RMGT_{year}_{version}.csv"'})


# Minimal standards-compliant XLSX writer (Office Open XML, stdlib only).
# The application exports workbooks without an external spreadsheet runtime.
def make_xlsx(sheets):
 from xml.sax.saxutils import escape,quoteattr
 def cell(v,col,row,header=False):
  ref=f'{col}{row}';sty=' s="1"' if header else ''
  if isinstance(v,(int,float)) and not isinstance(v,bool):return f'<c r="{ref}"{sty} t="n"><v>{v}</v></c>'
  return f'<c r="{ref}"{sty} t="inlineStr"><is><t>{escape(str(v if v is not None else ""))}</t></is></c>'
 def colletter(n):
  result=''
  while n:n,rem=divmod(n-1,26);result=chr(65+rem)+result
  return result
 def worksheet(rows):
  out=['<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">','<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>','<sheetFormatPr defaultRowHeight="17"/><cols><col min="1" max="1" width="20" customWidth="1"/><col min="2" max="20" width="19" customWidth="1"/></cols><sheetData>']
  for i,row in enumerate(rows,1):out.append(f'<row r="{i}">'+''.join(cell(v,colletter(j),i,i==1) for j,v in enumerate(row,1))+'</row>')
  out.append('</sheetData></worksheet>');return ''.join(out)
 output=io.BytesIO()
 with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as z:
  z.writestr('[Content_Types].xml','<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'+''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1,len(sheets)+1))+'</Types>')
  z.writestr('_rels/.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
  z.writestr('xl/workbook.xml','<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'+''.join(f'<sheet name={quoteattr(name[:31])} sheetId="{i}" r:id="rId{i}"/>' for i,(name,rows) in enumerate(sheets,1))+'</sheets></workbook>')
  z.writestr('xl/_rels/workbook.xml.rels','<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1,len(sheets)+1))+f'<Relationship Id="rId{len(sheets)+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
  z.writestr('xl/styles.xml','<?xml version="1.0"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Arial"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Arial"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF172F58"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFill="1" applyFont="1"/></cellXfs></styleSheet>')
  for i,(name,rows) in enumerate(sheets,1):z.writestr(f'xl/worksheets/sheet{i}.xml',worksheet(rows))
 output.seek(0);return output

@app.get('/api/export.xlsx')
def export_excel(year:int=2027,version:str='ORIGINAL_BUDGET',u=Depends(user)):
 if version not in ('ORIGINAL_BUDGET','LE_FORECAST','ACTUAL'):raise HTTPException(400,'Invalid version.')
 r=reports(year=year,version=version,month=12,u=u)
 summary=[['SBU code','SBU name','Business type','Revenue','Cost of sales','Gross profit','Total OpEx','EBITDA','EBITDA %','EBIT','EBT','EAT']]
 for x in r['units']:
  f=x['finance'];unit=x['unit'];summary.append([unit['code'],unit['name'],unit['business_type'],f['revenue'],f['cos'],f['gross_profit'],f['total_opex'],f['ebitda'],f['ebitda_pct'],f['ebit'],f['ebt'],f['eat']])
 total=r['consolidated'];summary.append(['CONSO','GRAND TOTAL','GROUP',*[total[k] for k in ('revenue','cos','gross_profit','total_opex','ebitda','ebitda_pct','ebit','ebt','eat')]])
 accessible={x['unit']['id'] for x in r['units']}
 entries=query('SELECT e.sbu_id,s.code,s.name,e.year,e.month,e.account_code,a.name account_name,a.category,a.usali_group,e.version_type,e.amount FROM budget_entries e JOIN accounts a ON a.code=e.account_code JOIN sbus s ON s.id=e.sbu_id WHERE e.year=? AND e.version_type=? ORDER BY s.id,e.month,e.account_code',(year,version))
 ledger=[['SBU','SBU name','Year','Month','GL code','GL name','Category','USALI group','Version','Amount']]+[[x['code'],x['name'],x['year'],x['month'],x['account_code'],x['account_name'],x['category'],x['usali_group'],x['version_type'],x['amount']] for x in entries if x['sbu_id'] in accessible]
 monthly=[['Month','Revenue (net)','COS (net)','EBITDA']]+[[x['month'],x['revenue'],x['cos'],x['ebitda']] for x in r['monthly']]
 transfers=[['Month','Seller','Buyer','Description','Eliminated amount']]+[[x['month'],x['seller'],x['buyer'],x['description'],x['amount']] for x in r['transfers']]
 drivers=[['SBU','Year','Month',*FIELDS]]
 for s in r['units']:
  for d in query('SELECT * FROM drivers WHERE sbu_id=? AND year=? ORDER BY month',(s['unit']['id'],year)):
   drivers.append([s['unit']['code'],year,d['month'],*[d[f] for f in FIELDS]])
 data=make_xlsx([('Executive P&L',summary),('Detailed Ledger',ledger),('Monthly Trends',monthly),('Operational Drivers',drivers),('Intercompany',transfers)])
 return StreamingResponse(data,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':f'attachment; filename="RMGT_{year}_{version}.xlsx"'})

# Peso Town additions. Administrative changes are separate from approved plan amounts.
class RenameUnit(BaseModel):name:str
class UserEdit(BaseModel):username:str;role:str;sbu_id:Optional[int]=None;cost_center:Optional[str]=None;password:str='';enabled:bool=True
class Score(BaseModel):game:str;score:int
GAME_NAMES={'boss','shop','detect','cafe','crisis','hotel','restaurant','cashier','laundry','tycoon'}

def require_admin(u):
 if u['role']!='ADMIN':raise HTTPException(403,'Administrator required.')

@app.put('/api/town/units/{sid}')
async def rename_unit(sid:int,body:RenameUnit,u=Depends(user)):
 require_admin(u);name=body.name.strip()
 if not 1<=len(name)<=100:raise HTTPException(400,'Enter a name of 1–100 characters.')
 with LOCK:
  c=db()
  try:
   old=c.execute('SELECT name FROM sbus WHERE id=?',(sid,)).fetchone()
   if not old:raise HTTPException(404,'Business not found.')
   c.execute('UPDATE sbus SET name=? WHERE id=?',(name,sid));audit(c,u['id'],'sbu',sid,'name',old['name'],name);c.commit()
  finally:c.close()
 for p in query('SELECT year FROM plans WHERE sbu_id=?',(sid,)):await broadcast(sid,p['year'])
 return {'ok':True}

@app.get('/api/town/users')
def town_users(u=Depends(user)):
 if u.get('guest'):raise HTTPException(403,'Account management is not available in public practice mode.')
 require_admin(u)
 return {'users':query('SELECT id,username,role,sbu_id,cost_center,is_enabled FROM users ORDER BY id'),'managed':list(ACCOUNT_NAMES) if CLOUD else ['admin']}

@app.post('/api/town/users')
@app.put('/api/town/users')
def edit_user(body:UserEdit,u=Depends(user)):
 if u.get('guest'):raise HTTPException(403,'Account management is not available in public practice mode.')
 require_admin(u);name=body.username.strip().lower();role=body.role
 import re
 if not re.fullmatch(r'[a-z0-9_]{3,40}',name) or role not in ('ADMIN','GM','HEAD'):raise HTTPException(400,'Use 3–40 letters, digits or underscores and a valid role.')
 if name in (ACCOUNT_NAMES if CLOUD else ('admin',)):raise HTTPException(400,'This bootstrap account is managed in hosting settings.')
 if role!='ADMIN' and not query('SELECT id FROM sbus WHERE id=? AND is_active=1',(body.sbu_id,),True):raise HTTPException(400,'Choose an existing business.')
 if role=='HEAD' and body.cost_center not in {a['usali_group'] for a in ACCOUNT.values()}:raise HTTPException(400,'Choose a valid cost center.')
 if body.password and (len(body.password)<16 or len(body.password)>256 or body.password in ACCOUNT_PASSWORDS.values()):raise HTTPException(400,'Use a new password of 16–256 characters, not a bootstrap password.')
 with LOCK:
  c=db()
  try:
   old=c.execute('SELECT * FROM users WHERE username=?',(name,)).fetchone()
   if old and old['id']==u['id']:raise HTTPException(400,'You cannot change your own role or disable yourself here.')
   if not old and not body.password:raise HTTPException(400,'New accounts need a password.')
   salt=secrets.token_hex(16) if body.password else old['password_salt'];ph=passhash(body.password,salt) if body.password else old['password_hash']
   sid=body.sbu_id if role!='ADMIN' else None;center=body.cost_center if role=='HEAD' else None
   if old:
    c.execute('UPDATE users SET role=?,sbu_id=?,cost_center=?,password_salt=?,password_hash=?,is_enabled=? WHERE id=?',(role,sid,center,salt,ph,int(body.enabled),old['id']));c.execute('DELETE FROM sessions WHERE user_id=?',(old['id'],))
   else:c.execute('INSERT INTO users(username,role,sbu_id,cost_center,password_salt,password_hash,is_enabled) VALUES(?,?,?,?,?,?,?)',(name,role,sid,center,salt,ph,int(body.enabled)))
   audit(c,u['id'],'user',name,'account configuration',None,{'role':role,'enabled':body.enabled});c.commit()
  finally:c.close()
 return {'ok':True}

def guest_scores_db():
 GUEST_ROOT.mkdir(parents=True,exist_ok=True)
 c=sqlite3.connect(str(GUEST_ROOT/'leaderboard.db'));c.row_factory=sqlite3.Row
 c.execute('CREATE TABLE IF NOT EXISTS scores(visitor TEXT,username TEXT,game TEXT,score INTEGER,played_at TEXT,PRIMARY KEY(visitor,game))')
 c.execute('DELETE FROM scores WHERE played_at<?',(datetime.fromtimestamp(time.time()-7*86400,timezone.utc).isoformat(timespec='seconds'),));c.commit();return c

@app.get('/api/town/scores')
def scores(u=Depends(user)):
 if u.get('guest'):
  with LOCK:
   c=guest_scores_db()
   try:
    return {'scores':[dict(r) for r in c.execute('SELECT game,score,played_at,username FROM scores ORDER BY score DESC LIMIT 100')],'mine':[dict(r) for r in c.execute('SELECT game,score FROM scores WHERE visitor=?',(GUEST_PATH.get().stem,))]}
   finally:c.close()
 return {'scores':query('SELECT p.game,p.score,p.played_at,u.username FROM player_scores p JOIN users u ON u.id=p.user_id WHERE u.is_enabled=1 ORDER BY p.score DESC LIMIT 100'),'mine':query('SELECT game,score FROM player_scores WHERE user_id=?',(u['id'],))}

@app.post('/api/town/scores')
def score(body:Score,u=Depends(user)):
 if body.game not in GAME_NAMES or not 0<=body.score<=100:raise HTTPException(400,'Invalid practice score.')
 if u.get('guest'):
  visitor=GUEST_PATH.get().stem
  with LOCK:
   c=guest_scores_db()
   try:
    c.execute('INSERT INTO scores(visitor,username,game,score,played_at) VALUES(?,?,?,?,?) ON CONFLICT(visitor,game) DO UPDATE SET score=excluded.score,played_at=excluded.played_at WHERE excluded.score>scores.score',(visitor,'Player '+visitor[:6],body.game,body.score,utc()));c.commit()
   finally:c.close()
  return {'ok':True}
 with LOCK:
  c=db()
  try:
   old=c.execute('SELECT score FROM player_scores WHERE user_id=? AND game=?',(u['id'],body.game)).fetchone()
   if old is None or body.score>old['score']:
    c.execute('INSERT INTO player_scores(user_id,game,score,played_at) VALUES(?,?,?,?) ON CONFLICT(user_id,game) DO UPDATE SET score=excluded.score,played_at=excluded.played_at',(u['id'],body.game,body.score,utc()))
   c.commit()
  finally:c.close()
 return {'ok':True}

if __name__=='__main__':
 port=int(os.getenv('RMGT_PORT','8765'))
 print(f'\nRMGT Budget Planner: http://127.0.0.1:{port}\nPublic practice mode\n')
 uvicorn.run(app,host='127.0.0.1',port=port)

