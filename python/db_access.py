"""Параметризованный доступ, транзакции и выгрузка без личных контактов."""
from pathlib import Path
import os, argparse, json
import psycopg
from psycopg.rows import dict_row
ROOT=Path(__file__).resolve().parents[1]
def connect(**kwargs):
 url=os.environ.get('DATABASE_URL')
 if not url:raise RuntimeError('Задайте DATABASE_URL для отдельной учебной базы business_support.')
 return psycopg.connect(url,**kwargs)
def borrower(identifier):
 with connect(row_factory=dict_row) as c:
  return c.execute('SELECT * FROM mart.borrower_risk WHERE borrower_id=%s',(identifier,)).fetchone()
def transaction_example(identifier=1):
 """INSERT + UPDATE, затем намеренный CHECK и подтверждение отката всех изменений."""
 with connect() as c:
  before=c.execute('SELECT outstanding FROM model.loan WHERE loan_id=%s',(identifier,)).fetchone()[0]
  rolled_back=False
  try:
   with c.transaction():
    c.execute("INSERT INTO model.guarantor VALUES (%s,%s,%s)",(990001,'Учебный пример','rollback@example.invalid'))
    c.execute('UPDATE model.loan SET outstanding=outstanding-1 WHERE loan_id=%s',(identifier,))
    c.execute('UPDATE model.loan SET outstanding=-1 WHERE loan_id=%s',(identifier,))
  except psycopg.errors.CheckViolation:rolled_back=True
  after=c.execute('SELECT outstanding FROM model.loan WHERE loan_id=%s',(identifier,)).fetchone()[0]
  remaining=c.execute('SELECT count(*) FROM model.guarantor WHERE guarantor_id=990001').fetchone()[0]
  return {'rollback':rolled_back,'before':str(before),'after':str(after),'temporary_rows':remaining}
def quality():
 with connect(row_factory=dict_row) as c:
  return c.execute('''SELECT count(*) AS rows,count(*)-count(DISTINCT source_id) AS duplicates,
   count(*) FILTER(WHERE approved_on IS NULL OR current_amount IS NULL) AS missing_required,
   count(*) FILTER(WHERE jobs IS NULL) AS jobs_not_reported FROM mart.ppp_current''').fetchone()
def export(path):
 import pandas as pd
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 with connect() as c,c.cursor(name='risk_export') as cur:
  cur.execute('SELECT * FROM mart.borrower_risk ORDER BY borrower_id')
  first=True;n=0
  while rows:=cur.fetchmany(1000):
   frame=pd.DataFrame(rows,columns=[d.name for d in cur.description])
   frame.to_csv(path,index=False,mode='w' if first else 'a',header=first,encoding='utf-8-sig' if first else 'utf-8')
   n+=len(rows);first=False
 return n
def main():
 parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='cmd',required=True)
 b=sub.add_parser('borrower');b.add_argument('id',type=int)
 sub.add_parser('quality');sub.add_parser('rollback')
 e=sub.add_parser('export');e.add_argument('path',nargs='?',default=str(ROOT/'data/Риск заемщиков.csv'))
 a=parser.parse_args()
 result=borrower(a.id) if a.cmd=='borrower' else quality() if a.cmd=='quality' else transaction_example() if a.cmd=='rollback' else {'exported':export(a.path)}
 print(json.dumps(result,ensure_ascii=False,indent=2,default=str))
if __name__=='__main__':main()
