"""Результаты SQL для автономного просмотра; без контактов и вымышленных онлайн-операций."""
import json
from db_access import connect,ROOT,quality
from psycopg.rows import dict_row
def snapshot():
 with connect(row_factory=dict_row) as c:
  c.execute('SET LOCAL ROLE support_analyst')
  borrowers=c.execute('SELECT * FROM mart.borrower_risk ORDER BY borrower_id').fetchall()
  regions=c.execute('SELECT region_code,count(*) AS loans,sum(current_amount) AS approved FROM mart.ppp_current GROUP BY region_code ORDER BY approved DESC').fetchall()
  months=c.execute("SELECT to_char(approved_on,'YYYY-MM') AS month,count(*) AS loans FROM mart.ppp_current GROUP BY 1 ORDER BY 1").fetchall()
  summary=c.execute('SELECT count(*) AS loans,sum(current_amount) AS approved,count(*) FILTER(WHERE jobs IS NULL) AS missing_jobs,min(approved_on) AS first_day,max(approved_on) AS last_day FROM mart.ppp_current').fetchone()
 return {'borrowers':borrowers,'regions':regions,'months':months,'summary':summary}
def main():
 old=ROOT/'web/data.js'
 previous={}
 if old.exists():
  text=old.read_text(encoding='utf8');previous=json.loads(text[text.index('=')+1:].rstrip(';\r\n '))
 result={**previous,**snapshot()};result['benchmark']=json.loads((ROOT/'results/benchmark.json').read_text(encoding='utf8'))
 result['queries']=(ROOT/'sql/queries.sql').read_text(encoding='utf8')
 result['trigger']=(ROOT/'sql/triggers_functions.sql').read_text(encoding='utf8')
 result['python']=(ROOT/'python/db_access.py').read_text(encoding='utf8')
 result['source']=json.loads((ROOT/'data/source.json').read_text(encoding='utf8'))
 (ROOT/'web/data.js').write_text('window.PROJECT_DATA='+json.dumps(result,ensure_ascii=False,default=str)+';',encoding='utf8')
 (ROOT/'results/snapshot.json').write_text(json.dumps(result['summary'],ensure_ascii=False,default=str,indent=2),encoding='utf8')
 print('Автономные данные обновлены: '+str(len(result['borrowers'])))
if __name__=='__main__':main()
