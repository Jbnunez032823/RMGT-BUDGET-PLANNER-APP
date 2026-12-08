"""Blank-start regression tests. Disposable database; never use a live workspace."""
import os,sys,io,zipfile,unittest,tempfile
from pathlib import Path
TESTDIR=tempfile.TemporaryDirectory(prefix='rmgt_blank_test_')
os.environ['RMGT_DB_PATH']=str(Path(TESTDIR.name)/'test.sqlite3')
os.environ.pop('RMGT_CLOUD',None)
os.environ['RMGT_DEMO_PASSWORD']='RMGT2026!'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import server

class BlankStartTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.client=TestClient(server.app)
  cls.headers={}
  for name in server.ACCOUNT_NAMES:
   r=cls.client.post('/api/login',json={'username':name,'password':'RMGT2026!'})
   assert r.status_code==200,r.text
   cls.headers[name]={'Authorization':'Bearer '+r.json()['token']}
 def call(self,method,path,body=None,role='admin',status=200):
  r=self.client.request(method,path,json=body,headers=self.headers[role]);self.assertEqual(r.status_code,status,r.text)
  return r.json() if 'application/json' in r.headers.get('content-type','') else r
 def setup_unit(self,sid):
  root=f'/api/sbus/{sid}/plans/2027'
  setup={'current_period':1,'inflation':0,'wage_increase':0,'utilities_increase':0,'discount':0,'retirement':0,'fee_rate':0,'tax_rate':0,'profit_target':0,'assumptions_confirmed':True,'expected_version':0}
  self.call('PUT',root+'/setup',setup)
  self.assertEqual(self.call('POST',root+'/advance')['stage'],'REFRESH')
  self.call('POST',root+'/advance',status=409)
  # Synthetic inputs exist ONLY in this disposable test. Zero balances for a new business.
  for kind in ('ACTUAL','ORIGINAL_BUDGET','HR'):
   text='period_month,headcount\n'+''.join(f'{m},0\n' for m in range(1,13)) if kind=='HR' else 'period_month,account_code,amount\n'+''.join(f'{m},{code},0\n' for m in range(1,13) for code in server.ACCOUNT)
   self.call('POST','/api/import',{'sbu_id':sid,'year':2026,'version_type':kind,'csv_text':text})
  self.assertEqual(self.call('POST',root+'/advance')['stage'],'BUILD')
  return root
 def test_a_blank_initialization(self):
  b=self.call('GET','/api/bootstrap?year=2027');self.assertEqual(len(b['units']),6);self.assertEqual(len(b['plans']),6)
  for u in b['units']:
   d=self.call('GET',f"/api/sbus/{u['id']}/plans/2027")
   self.assertEqual(d['plan']['stage'],'SET_UP');self.assertEqual(d['plan']['assumptions_confirmed'],0);self.assertEqual(d['plan']['capex_reviewed'],0)
   for key in ('drivers','entries','prior_prior_actual','hr','manpower','capex','notes','transfers'):self.assertEqual(d[key],[],key)
   self.assertFalse(d['qc']['pass'])
   self.call('POST',f"/api/sbus/{u['id']}/plans/2027/advance",status=409)
  for year in (2025,2026,2027):
   for version in ('ACTUAL','ORIGINAL_BUDGET','LE_FORECAST'):
    r=self.call('GET',f'/api/reports?year={year}&version={version}')
    self.assertTrue(all(v==0 for v in r['consolidated'].values()));self.assertEqual(r['eliminations'],0)
    self.assertTrue(all(m['revenue']==m['cos']==m['ebitda']==0 for m in r['monthly']))
  f=self.call('POST','/api/forecast',{'sbu_id':3,'year':2027,'method':'last3','apply':False});self.assertEqual(f['rows'],[])
  r=self.call('GET','/api/export.xlsx?year=2027');z=zipfile.ZipFile(io.BytesIO(r.content));self.assertIsNone(z.testzip());self.assertEqual(len([x for x in z.namelist() if x.startswith('xl/worksheets/sheet')]),5)
  self.assertEqual(self.call('GET','/api/audit')['rows'],[])
 def test_b_formulas(self):
  for typ,d,amt in [('HOTEL',{'capacity':100,'occupancy':80,'adr':3000},7200000),('DORMTEL',{'capacity':100,'occupancy':80,'adr':3000},7200000),('CAFE',{'seats':50,'turnover':2,'avg_check':150},450000),('RESTAURANT',{'seats':50,'turnover':2,'avg_check':150},450000),('LAUNDRY',{'volume':1500,'rate':60},90000),('COMMISSARY',{'volume':1000,'rate':35},35000)]:
   self.assertEqual(server.driver_revenue(typ,2027,6,d),amt)
 def test_c_import_and_permissions(self):
  self.call('GET','/api/sbus/1/plans/2027',role='gm_rest',status=403)
  root=self.setup_unit(3)
  for csv in ('period_month,account_code,amount\n1,99999,250\n','period_month,account_code,amount\n1,4020,250\n1,4020,300\n'):
   self.call('POST','/api/import',{'sbu_id':3,'year':2026,'version_type':'ACTUAL','csv_text':csv},status=400)
  body={'month':6,'values':{'seats':50,'turnover':2,'avg_check':150,'variable_cost_pct':40},'expected_version':0}
  r=self.call('PUT',root+'/drivers',body,role='head_cafe');self.assertEqual(r['revenue'],450000);self.assertEqual(r['cos'],180000)
  body['expected_version']=0;self.call('PUT',root+'/drivers',body,role='head_cafe');self.call('PUT',root+'/drivers',body,role='head_cafe',status=409)
  self.call('PUT',root+'/entry',{'month':6,'account_code':'6200','amount':1,'expected_version':-1},role='head_cafe',status=403)
  r=self.call('GET','/api/reports?year=2027');self.assertEqual(r['consolidated']['revenue'],450000);self.assertEqual(r['consolidated']['ebitda'],270000)
 def test_d_full_workflow_and_forecast(self):
  root=self.setup_unit(2)
  # Populate test inputs, not production data.
  for m in range(1,13):
   self.call('PUT',root+'/drivers',{'month':m,'values':{'seats':50,'turnover':2,'avg_check':150,'variable_cost_pct':40},'expected_version':0})
   self.call('PUT',root+'/manpower',{'month':m,'headcount':2,'avg_wage':10000,'benefit_pct':5,'expected_version':0})
  self.call('POST',root+'/capex-review')
  text='period_month,account_code,amount\n'+''.join(f'{m},4020,450000\n{m},6000,20000\n{m},6240,1000\n' for m in range(1,13))
  self.call('POST','/api/import',{'sbu_id':2,'year':2026,'version_type':'ACTUAL','csv_text':text})
  self.call('POST','/api/forecast',{'sbu_id':2,'year':2027,'method':'last3','apply':True})
  self.call('POST','/api/macro',{'year':2027,'sbu_ids':[2],'wage_increase':3,'utilities_increase':4.5,'apply':True})
  r=self.call('GET','/api/reports?year=2027&version=LE_FORECAST');self.assertGreater(r['consolidated']['revenue'],0)
  d=self.call('GET',root);self.assertTrue(d['qc']['pass'],d['qc']['issues'])
  self.assertEqual(self.call('POST',root+'/advance')['stage'],'REVIEW')
  self.call('POST',root+'/release',status=409);self.call('POST',root+'/signoff',role='gm_rest');self.call('POST',root+'/release')
  self.assertEqual(self.call('GET',root)['plan']['stage'],'RELEASED');self.call('PUT',root+'/drivers',{'month':6,'values':{'seats':99},'expected_version':0},status=409)
 def test_e_restart_preserves_entered_records(self):
  old=self.call('GET','/api/reports?year=2027')['consolidated'];self.assertGreater(old['revenue'],0)
  server.init();new=self.call('GET','/api/reports?year=2027')['consolidated'];self.assertEqual(old,new)

if __name__=='__main__':unittest.main()
