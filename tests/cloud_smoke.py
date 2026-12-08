"""Run: python tests/cloud_smoke.py. Tests real HTTP and WebSocket on loopback, not public hosting."""
import os, sys, tempfile, subprocess, time, secrets, socket
from pathlib import Path
import httpx
from websockets.sync.client import connect

ROOT=Path(__file__).resolve().parents[1]
NAMES=('admin','gm_hotel','gm_rest','gm_cafe','gm_laundry','gm_comm','gm_dorm','head_cafe')
with tempfile.TemporaryDirectory() as folder:
    env=dict(os.environ,RMGT_CLOUD='1',RMGT_DB_PATH=str(Path(folder)/'cloud.sqlite3'))
    passwords={n:secrets.token_urlsafe(24) for n in NAMES}
    env.update({'RMGT_PASS_'+n.upper():p for n,p in passwords.items()})
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    url=f'http://127.0.0.1:{port}'
    def start():
        p=subprocess.Popen([sys.executable,'-m','uvicorn','server:app','--host','127.0.0.1','--port',str(port),'--no-access-log'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(150):
            if p.poll() is not None: raise RuntimeError('Server exited during startup')
            try:
                if httpx.get(url+'/api/health',timeout=1).status_code==200:return p
            except httpx.HTTPError:pass
            time.sleep(.1)
        p.terminate();p.wait();raise RuntimeError('Server failed to start')
    def stop(p):p.terminate();p.wait(timeout=10)
    def login(c,n):
        r=c.post('/api/login',json={'username':n,'password':passwords[n]});r.raise_for_status();return r.json()['token']
    def auth(t):return {'Authorization':'Bearer '+t}
    p=start()
    try:
        with httpx.Client(base_url=url,timeout=10) as c:
            assert 'RMGT BUDGET PLANNER APP' in c.get('/').text
            assert c.get('/static/app.js').status_code==200
            assert c.post('/api/login',json={'username':'admin','password':'RMGT2026!'}).status_code==401
            tokens={n:login(c,n) for n in NAMES}
            assert c.get('/api/sbus/1/plans/2027',headers=auth(tokens['gm_cafe'])).status_code==403
            route='/api/sbus/3/plans/2027'
            initial=c.get(route,headers=auth(tokens['admin'])).json()
            assert initial['plan']['stage']=='SET_UP' and initial['drivers']==[] and initial['entries']==[]
            report=c.get('/api/reports?year=2027',headers=auth(tokens['admin'])).json()
            assert all(v==0 for v in report['consolidated'].values()) and len(report['units'])==6
            h=auth(tokens['gm_cafe'])
            setup={'current_period':1,'inflation':0,'wage_increase':0,'utilities_increase':0,'discount':0,'retirement':0,'fee_rate':0,'tax_rate':0,'profit_target':0,'assumptions_confirmed':True,'expected_version':0}
            c.put(route+'/setup',headers=h,json=setup).raise_for_status()
            c.post(route+'/advance',headers=h).raise_for_status()
            for kind in ('ACTUAL','ORIGINAL_BUDGET','HR'):
                csv='period_month,headcount\n'+''.join(f'{m},0\n' for m in range(1,13)) if kind=='HR' else 'period_month,account_code,amount\n'+''.join(f'{m},4020,0\n' for m in range(1,13))
                c.post('/api/import',headers=h,json={'sbu_id':3,'year':2026,'version_type':kind,'csv_text':csv}).raise_for_status()
            c.post(route+'/advance',headers=h).raise_for_status()
            with connect(f'ws://127.0.0.1:{port}/ws?token={tokens["admin"]}') as ws:
                r=c.put(route+'/drivers',headers=h,json={'month':6,'values':{'seats':73,'turnover':2,'avg_check':150,'variable_cost_pct':40},'expected_version':0});r.raise_for_status()
                assert r.json()['revenue']==657000
                import json
                msg=json.loads(ws.recv(timeout=5));assert msg['sbu_id']==3 and msg['year']==2027
            assert c.get(route,headers=auth(tokens['admin'])).json()['drivers'][0]['seats']==73
            assert c.get('/api/export.xlsx',headers=auth(tokens['admin'])).content[:2]==b'PK'
            print('PASS: actual HTTP, all eight cloud accounts, rejected demo password, role isolation, live WebSocket change, Excel download')
    finally:stop(p)
    p=start()
    try:
        with httpx.Client(base_url=url,timeout=10) as c:
            t=login(c,'admin')
            assert c.get('/api/sbus/3/plans/2027',headers=auth(t)).json()['drivers'][0]['seats']==73
            c.post('/api/logout',headers=auth(t)).raise_for_status()
            assert c.get('/api/me',headers=auth(t)).status_code==401
            print('PASS: budget survives server restart; logout invalidates session')
    finally:stop(p)
