"""Run with: python -m unittest discover -s tests -v
Creates a disposable test DB; never uses your real RMGT data.
"""
import os,sys,io,zipfile,unittest,tempfile
from pathlib import Path
TESTDIR=tempfile.TemporaryDirectory(prefix='rmgt_test_')
os.environ['RMGT_DB_PATH']=str(Path(TESTDIR.name)/'test.sqlite3')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
import server

class RMGTAppTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.client=TestClient(server.app)
  def login(username):
   r=cls.client.post('/api/login',json={'username':username,'password':'RMGT2026!'})
   assert r.status_code==200,r.text
   return {'Authorization':'Bearer '+r.json()['token']}
  cls.admin=login('admin');cls.gm=login('gm_rest');cls.head=login('head_cafe')
 def call(self,method,path,body=None,role='admin',status=200):
  headers=getattr(self,role)
  result=self.client.request(method,path,json=body,headers=headers)
  self.assertEqual(result.status_code,status,result.text)
  return result.json() if 'application/json' in result.headers.get('content-type','') else result
 def test_a_business_units_and_qc(self):
  units=self.call('GET','/api/bootstrap?year=2027')['units']
  self.assertEqual(len(units),6)
  for unit in units:
   data=self.call('GET',f"/api/sbus/{unit['id']}/plans/2027")
   self.assertEqual(len(data['drivers']),12)
   self.assertEqual(len(data['manpower']),12)
   self.assertEqual(len(data['capex']),2)
   self.assertTrue(data['qc']['pass'],data['qc']['issues'])
 def test_b_formula_and_consolidation(self):
  d={'capacity':100,'occupancy':80,'adr':3000}
  self.assertEqual(server.driver_revenue('HOTEL',2027,6,d),7200000)
  self.assertEqual(server.driver_revenue('CAFE',2027,6,{'seats':50,'turnover':2,'avg_check':150}),450000)
  self.assertEqual(server.driver_revenue('LAUNDRY',2027,6,{'volume':1500,'rate':60}),90000)
  self.assertEqual(server.driver_revenue('COMMISSARY',2027,6,{'volume':1000,'rate':35}),35000)
  r=self.call('GET','/api/reports?year=2027')
  self.assertEqual(r['eliminations'],204000)
  c=r['consolidated'];self.assertAlmostEqual(c['gross_profit'],c['revenue']-c['cos'],places=2)
  self.assertAlmostEqual(c['ebitda'],sum(x['finance']['ebitda'] for x in r['units']),places=2)
 def test_c_role_isolation_and_concurrency(self):
  self.call('GET','/api/sbus/1/plans/2027',role='gm',status=403)
  payload={'month':6,'values':{'seats':57},'expected_version':0}
  self.call('PUT','/api/sbus/3/plans/2027/drivers',payload,'head')
  self.call('PUT','/api/sbus/3/plans/2027/drivers',payload,'head',409)
  self.call('PUT','/api/sbus/3/plans/2027/entry',{'month':6,'account_code':'6200','amount':1,'expected_version':0},'head',403)
 def test_d_import_rejects_bad_mapping(self):
  body={'sbu_id':2,'year':2026,'version_type':'ACTUAL','csv_text':'period_month,account_code,amount\n1,99999,250\n'}
  self.call('POST','/api/import',body,'admin',400)
  body['csv_text']='period_month,account_code,amount\n1,4020,250\n1,4020,300\n'
  self.call('POST','/api/import',body,'admin',400)
 def test_e_forecast_and_excel(self):
  pre=self.call('POST','/api/forecast',{'sbu_id':2,'year':2027,'method':'last3','apply':False})
  self.assertFalse(pre['applied'])
  self.assertEqual(len(pre['rows'])%12,0)
  self.call('POST','/api/forecast',{'sbu_id':2,'year':2027,'method':'last3','apply':True})
  self.call('POST','/api/macro',{'year':2027,'sbu_ids':[2],'wage_increase':3,'utilities_increase':4.5,'apply':True})
  report=self.call('GET','/api/reports?year=2027&version=LE_FORECAST')
  self.assertGreater(report['units'][1]['finance']['revenue'],0)
  r=self.call('GET','/api/export.xlsx?year=2027')
  z=zipfile.ZipFile(io.BytesIO(r.content))
  self.assertIsNone(z.testzip())
  self.assertEqual(len([f for f in z.namelist() if f.startswith('xl/worksheets/sheet')]),5)
 def test_f_full_five_stage_workflow(self):
  self.call('POST','/api/plans',{'sbu_id':2,'year':2026})
  self.call('POST','/api/sbus/2/plans/2026/advance',role='admin',status=409)
  setup={'current_period':6,'inflation':3,'wage_increase':3,'utilities_increase':4.5,'discount':0,'retirement':0,'fee_rate':2,'tax_rate':25,'profit_target':5,'assumptions_confirmed':True,'expected_version':0}
  self.call('PUT','/api/sbus/2/plans/2026/setup',setup)
  self.assertEqual(self.call('POST','/api/sbus/2/plans/2026/advance')['stage'],'REFRESH')
  self.assertEqual(self.call('POST','/api/sbus/2/plans/2026/advance')['stage'],'BUILD')
  for month in range(1,13):
   self.call('PUT','/api/sbus/2/plans/2026/drivers',{'month':month,'values':{'seats':95,'turnover':2.1,'avg_check':430,'variable_cost_pct':39},'expected_version':0})
   self.call('PUT','/api/sbus/2/plans/2026/manpower',{'month':month,'headcount':16,'avg_wage':20000,'benefit_pct':7.5,'expected_version':0})
  self.call('POST','/api/sbus/2/plans/2026/capex-review')
  qc=self.call('GET','/api/sbus/2/plans/2026')['qc']
  self.assertTrue(qc['pass'],qc['issues'])
  self.assertEqual(self.call('POST','/api/sbus/2/plans/2026/advance')['stage'],'REVIEW')
  self.call('POST','/api/sbus/2/plans/2026/release',role='admin',status=409)
  self.call('POST','/api/sbus/2/plans/2026/signoff',role='gm')
  self.call('POST','/api/sbus/2/plans/2026/release',role='admin')
  data=self.call('GET','/api/sbus/2/plans/2026')
  self.assertEqual(data['plan']['stage'],'RELEASED')
  self.call('PUT','/api/sbus/2/plans/2026/drivers',{'month':6,'values':{'seats':99},'expected_version':1},'admin',409)

if __name__=='__main__':unittest.main()
