"""Пять реальных EXPLAIN ANALYZE: одинаковый прогрев, медиана трех запусков."""
import json,statistics,platform
from db_access import connect,ROOT
INDEXES=['ppp_date','ppp_lender','ppp_region_industry','ppp_amount','ppp_jobs']
def scans(node):
 found=[]
 if 'Scan' in node['Node Type']:found.append(node['Node Type']+' '+node.get('Index Name',node.get('Relation Name','')))
 for ch in node.get('Plans',[]):found+=scans(ch)
 return sorted(set(found))
def main():
 folder=ROOT/'results/explain';folder.mkdir(parents=True,exist_ok=True)
 with connect(autocommit=True) as c:
  rare=c.execute('SELECT lender_id FROM history.ppp_loan GROUP BY lender_id HAVING count(*)>=20 ORDER BY count(*),lender_id LIMIT 1').fetchone()[0]
  day=c.execute('SELECT approved_on FROM history.ppp_loan GROUP BY approved_on HAVING count(*) BETWEEN 20 AND 1000 ORDER BY approved_on LIMIT 1').fetchone()[0]
  pair=c.execute('SELECT region_code,industry_code FROM history.ppp_loan GROUP BY 1,2 HAVING count(*) BETWEEN 20 AND 100 ORDER BY 1,2 LIMIT 1').fetchone()
  # Все параметры отобраны до измерения, текст запросов одинаков в двух фазах.
  queries=[('B1','Одобрения за день','SELECT count(*),sum(current_amount) FROM history.ppp_loan WHERE approved_on=%s',(day,)),
   ('B2','Объем отдельного кредитора','SELECT count(*),sum(current_amount) FROM history.ppp_loan WHERE lender_id=%s',(rare,)),
   ('B3','Отрасль в регионе','SELECT count(*),sum(current_amount) FROM history.ppp_loan WHERE region_code=%s AND industry_code=%s',pair),
   ('B4','Крупнейшие одобренные суммы','SELECT source_id,current_amount FROM history.ppp_loan ORDER BY current_amount DESC LIMIT 30',()),
   ('B5','Заявки с 400 и более рабочими местами','SELECT jobs,count(*) FROM history.ppp_loan WHERE jobs>=400 GROUP BY jobs ORDER BY jobs',())]
  c.execute('SET jit=off');c.execute('SET max_parallel_workers_per_gather=0')
  output={'method':'Один прогрев + три измерения; медиана Execution Time. Теплый кэш; shared_buffers и кэш ОС не очищались. PK/UNIQUE сохранены. Index Scan не принуждается.','version':c.execute('SELECT version()').fetchone()[0],'platform':platform.platform(),'rows':c.execute('SELECT count(*) FROM history.ppp_loan').fetchone()[0],'queries':[]}
  statements=(ROOT/'sql/indexes.sql').read_text(encoding='utf8').split(';')[:5]
  original=c.execute('SELECT pg_total_relation_size(\'history.ppp_loan\')').fetchone()[0]
  try:
   for ix in INDEXES:c.execute(f'DROP INDEX IF EXISTS history.{ix}')
   c.execute('ANALYZE history.ppp_loan')
   for phase in ['before','after']:
    if phase=='after':
     for sql in statements:c.execute(sql)
     c.execute('ANALYZE history.ppp_loan')
    for i,(key,label,sql,params) in enumerate(queries):
     c.execute(sql,params).fetchall()
     plans=[c.execute('EXPLAIN (ANALYZE,BUFFERS,SETTINGS,FORMAT JSON) '+sql,params).fetchone()[0][0] for _ in range(3)]
     median=statistics.median(p['Execution Time'] for p in plans);p=min(plans,key=lambda p:abs(p['Execution Time']-median))
     (folder/f'{key}_{phase}.json').write_text(json.dumps(plans,ensure_ascii=False,indent=2),encoding='utf8')
     if phase=='before':output['queries'].append({'id':key,'title':label,'sql':sql,'params':list(params),'index':INDEXES[i]})
     output['queries'][i][phase]={'ms':median,'runs_ms':[p['Execution Time'] for p in plans],'scans':scans(p['Plan']),'shared_hit':p['Plan'].get('Shared Hit Blocks',0),'shared_read':p['Plan'].get('Shared Read Blocks',0)}
     print(key,phase,median,flush=True)
  finally:
   for sql in statements:c.execute(sql.replace('CREATE INDEX','CREATE INDEX IF NOT EXISTS'))
  output['total_size_with_indexes']=original
  output['added_index_bytes']=c.execute("SELECT sum(pg_relation_size(indexrelid)) FROM pg_stat_user_indexes WHERE indexrelname=ANY(%s)",(INDEXES,)).fetchone()[0]
 (ROOT/'results/benchmark.json').write_text(json.dumps(output,ensure_ascii=False,indent=2,default=str),encoding='utf8')
if __name__=='__main__':main()
