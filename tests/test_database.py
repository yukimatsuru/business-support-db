"""Интеграционные проверки на отдельной учебной базе. Изменения откатываются."""
from pathlib import Path
import sys,json,unittest,tempfile,gzip,hashlib
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import psycopg
from db_access import connect,borrower,quality,transaction_example,export,ROOT
from load_data import load
class DatabaseTests(unittest.TestCase):
 def setUp(self):self.c=connect();self.c.execute('BEGIN')
 def tearDown(self):self.c.rollback();self.c.close()
 def denied(self,role,sql,exc=psycopg.errors.InsufficientPrivilege):
  self.c.execute('SET LOCAL ROLE '+role)
  with self.assertRaises(exc):
   with self.c.transaction():self.c.execute(sql)
 def invalid(self,sql,exc=psycopg.errors.CheckViolation):
  with self.assertRaises(exc):
   with self.c.transaction():self.c.execute(sql)
 def test_01_real_rows(self):self.assertEqual(quality()['rows'],1000000)
 def test_02_quality(self):q=quality();self.assertEqual((q['duplicates'],q['missing_required']),(0,0))
 def test_03_6000_scenarios(self):self.assertEqual(self.c.execute('SELECT count(*) FROM mart.borrower_risk').fetchone()[0],6000)
 def test_04_foreign_key(self):self.invalid("INSERT INTO model.borrower VALUES(7001,'FK test',99,'CA',true)",psycopg.errors.ForeignKeyViolation)
 def test_05_not_null(self):self.invalid('UPDATE model.borrower SET name=NULL WHERE borrower_id=1',psycopg.errors.NotNullViolation)
 def test_06_unique(self):self.invalid('INSERT INTO model.guarantor SELECT * FROM model.guarantor LIMIT 1',psycopg.errors.UniqueViolation)
 def test_07_negative_debt(self):self.invalid('UPDATE model.loan SET outstanding=-1 WHERE loan_id=1')
 def test_08_boundary_50(self):self.c.execute("INSERT INTO model.loan VALUES(990001,1,'2026-04-01',525000,0,'CLOSED')")
 def test_09_above_50(self):self.invalid("INSERT INTO model.loan VALUES(990001,1,'2026-04-01',525000.01,0,'CLOSED')")
 def test_10_missing_year(self):self.invalid("INSERT INTO model.loan VALUES(990001,1,'2027-04-01',1,0,'CLOSED')")
 def test_11_update_limit(self):self.invalid('UPDATE model.loan SET principal=99999999 WHERE loan_id=1')
 def test_12_lower_revenue(self):self.invalid('UPDATE model.financial SET revenue=1,net_profit=0 WHERE borrower_id=1')
 def test_13_delete_revenue(self):self.invalid('DELETE FROM model.financial WHERE borrower_id=1')
 def test_14_closed_has_no_debt(self):self.invalid("UPDATE model.loan SET status='CLOSED' WHERE loan_id=1")
 def test_15_collateral_overallocated(self):self.invalid('UPDATE model.loan_collateral SET assigned_value=99999999 WHERE loan_id=1')
 def test_16_analyst_view(self):self.c.execute('SET LOCAL ROLE support_analyst');self.assertEqual(self.c.execute('SELECT count(*) FROM mart.borrower_risk').fetchone()[0],6000)
 def test_17_analyst_no_contacts(self):self.denied('support_analyst','SELECT * FROM model.guarantor')
 def test_18_analyst_no_write(self):self.denied('support_analyst','UPDATE model.loan SET outstanding=0 WHERE loan_id=1')
 def test_19_operator_no_audit(self):self.denied('support_operator','SELECT * FROM security.audit_event')
 def test_20_auditor_read(self):self.c.execute('SET LOCAL ROLE support_auditor');self.assertIsNotNone(self.c.execute('SELECT event_id FROM security.audit_event LIMIT 1').fetchone())
 def test_21_admin_no_audit_change(self):self.denied('support_admin','DELETE FROM security.audit_event')
 def test_22_operator_audited(self):
  self.c.execute('SET LOCAL ROLE support_operator');self.c.execute('UPDATE model.loan SET outstanding=outstanding-1 WHERE loan_id=1');self.c.execute('RESET ROLE')
  r=self.c.execute("SELECT actor_role,operation,(old_row->>'outstanding')::numeric-(new_row->>'outstanding')::numeric FROM security.audit_event WHERE transaction_id=txid_current() ORDER BY event_id DESC LIMIT 1").fetchone()
  self.assertEqual(r[0:2],('support_operator','UPDATE'));self.assertEqual(r[2],1)
 def test_23_transaction_rollback(self):r=transaction_example();self.assertTrue(r['rollback']);self.assertEqual(r['before'],r['after']);self.assertEqual(r['temporary_rows'],0)
 def test_24_parameter_lookup(self):self.assertEqual(borrower(1)['borrower_id'],1);self.assertIsNone(borrower(999999))
 def test_25_export(self):
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'risk.csv';self.assertEqual(export(f),6000)
   self.assertNotIn('email',f.read_text(encoding='utf-8-sig').splitlines()[0])
 def test_26_idempotent(self):
  count=self.c.execute('SELECT count(*) FROM ingest.batch').fetchone()[0];self.assertTrue(load()['already_loaded'])
  self.assertEqual(self.c.execute('SELECT count(*) FROM ingest.batch').fetchone()[0],count)
 def test_27_bad_hash_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'bad.json';m=json.loads((ROOT/'data/source.json').read_text());m['csv_sha256']='0'*64;p.write_text(json.dumps(m))
   with self.assertRaises(ValueError):load(manifest=p)
 def test_28_all_queries(self):
  clean='\n'.join(line for line in (ROOT/'sql/queries.sql').read_text(encoding='utf8').splitlines() if not line.lstrip().startswith('--'))
  for sql in clean.split(';'):
   if sql.strip():self.c.execute(sql)
 def test_29_risk_matches(self):
  n=self.c.execute("SELECT count(*) FROM mart.borrower_risk WHERE risk<>CASE WHEN debt_ratio>1.2 THEN 'HIGH' WHEN debt_ratio>0.6 THEN 'MEDIUM' ELSE 'LOW' END").fetchone()[0];self.assertEqual(n,0)
 def test_30_no_real_names(self):
  cols=[r[0] for r in self.c.execute("SELECT column_name FROM information_schema.columns WHERE table_schema='history' AND table_name='ppp_loan'")]
  self.assertNotIn('BorrowerName',cols)
 def test_31_atomic_failure(self):
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'bad.csv.gz';text='source_id,approved_on,state,industry,initial_amount,current_amount,status,jobs,lender\n1,2020-01-01,CA,11,1,1,TEST,1,Bank\n1,2020-01-01,CA,11,1,1,TEST,1,Bank\n'
   with gzip.open(f,'wt',encoding='utf8',newline='') as z:z.write(text)
   manifest=Path(d)/'m.json';manifest.write_text(json.dumps({'csv_sha256':hashlib.sha256(text.encode()).hexdigest(),'rows':2,'source':'test','release':'2024-09-30'}))
   with self.assertRaises(ValueError):load(f,manifest)
   self.assertEqual(quality()['rows'],1000000)
 def test_32_audit_insert_delete(self):
  self.c.execute("INSERT INTO model.guarantor VALUES(990002,'Test','test@example.invalid')")
  self.c.execute('DELETE FROM model.guarantor WHERE guarantor_id=990002')
  ops=[r[0] for r in self.c.execute("SELECT operation FROM security.audit_event WHERE transaction_id=txid_current() ORDER BY event_id")]
  self.assertEqual(ops,['INSERT','DELETE'])
  for sql in ['UPDATE model.borrower SET name=name WHERE borrower_id=1','UPDATE model.collateral SET kind=kind WHERE collateral_id=1','UPDATE model.loan_collateral SET assigned_value=assigned_value WHERE collateral_id=1','UPDATE model.loan_guarantor SET guarantor_id=guarantor_id WHERE loan_id=(SELECT min(loan_id) FROM model.loan_guarantor)']:
   self.c.execute(sql)
  names={r[0] for r in self.c.execute("SELECT table_name FROM security.audit_event WHERE transaction_id=txid_current() AND operation='UPDATE'")}
  self.assertEqual(names,{'model.borrower','model.collateral','model.loan_collateral','model.loan_guarantor'})
 def test_33_appraisal_protected(self):self.invalid('UPDATE model.collateral SET appraised_value=1 WHERE collateral_id=1')
if __name__=='__main__':unittest.main(verbosity=2)
