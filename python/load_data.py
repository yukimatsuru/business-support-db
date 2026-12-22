"""Версии снимков: COPY во временную таблицу, проверки, атомарная публикация."""
from pathlib import Path
import gzip,json,hashlib,argparse
from db_access import connect,ROOT
def load(file=None,manifest=None):
 file=Path(file or ROOT/'data/ppp_sample.csv.gz');manifest=Path(manifest or ROOT/'data/source.json')
 meta=json.loads(manifest.read_text(encoding='utf8'))
 with gzip.open(file,'rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
 if actual!=meta['csv_sha256']:raise ValueError('Контрольная сумма CSV не совпадает с манифестом')
 with connect() as c:
  c.execute('SELECT pg_advisory_xact_lock(7750,1)')
  exists=c.execute('SELECT batch_id,row_count FROM ingest.batch WHERE csv_sha256=%s',(actual,)).fetchone()
  if exists:return {'already_loaded':True,'batch':exists[0],'rows':exists[1]}
  c.execute('''CREATE TEMP TABLE stage(source_id bigint,approved_on date,state text,industry text,initial_amount numeric,current_amount numeric,status text,jobs integer,lender text) ON COMMIT DROP''')
  with c.cursor().copy('COPY stage FROM STDIN WITH (FORMAT CSV,HEADER TRUE)') as cp,gzip.open(file,'rb') as f:
   while chunk:=f.read(1024*1024):cp.write(chunk)
  n,unique,bad=c.execute("""SELECT count(*),count(DISTINCT source_id),count(*) FILTER(WHERE source_id IS NULL OR approved_on IS NULL OR current_amount IS NULL OR initial_amount IS NULL OR current_amount<0 OR initial_amount<0 OR length(state)<>2 OR state IS NULL OR industry IS NULL OR lender IS NULL OR status IS NULL OR jobs<0) FROM stage""").fetchone()
  if n!=meta['rows'] or n!=unique or bad:raise ValueError(f'Качество данных: rows={n}, unique={unique}, bad={bad}')
  c.execute('INSERT INTO history.region SELECT DISTINCT state FROM stage ON CONFLICT DO NOTHING')
  c.execute('INSERT INTO history.industry SELECT DISTINCT industry FROM stage ON CONFLICT DO NOTHING')
  c.execute('INSERT INTO history.lender(name) SELECT DISTINCT lender FROM stage ORDER BY lender ON CONFLICT DO NOTHING')
  batch=c.execute('INSERT INTO ingest.batch(csv_sha256,source_url,source_date,row_count) VALUES(%s,%s,%s,%s) RETURNING batch_id',(actual,meta['source'],meta['release'],n)).fetchone()[0]
  c.execute('''INSERT INTO history.ppp_loan SELECT %s,s.source_id,s.approved_on,s.state,s.industry,l.lender_id,s.initial_amount,s.current_amount,s.status,s.jobs FROM stage s JOIN history.lender l ON l.name=s.lender''',(batch,))
  c.execute('UPDATE ingest.batch SET is_active=false WHERE is_active')
  c.execute('UPDATE ingest.batch SET is_active=true WHERE batch_id=%s',(batch,))
 return {'already_loaded':False,'batch':batch,'rows':n}
def activate(batch_id):
 """Возврат к уже загруженной версии без повторного COPY."""
 with connect() as c:
  c.execute('SELECT pg_advisory_xact_lock(7750,1)')
  row=c.execute('SELECT row_count FROM ingest.batch WHERE batch_id=%s',(batch_id,)).fetchone()
  if not row:raise ValueError('Версия не найдена')
  actual=c.execute('SELECT count(*) FROM history.ppp_loan WHERE batch_id=%s',(batch_id,)).fetchone()[0]
  if actual!=row[0]:raise ValueError('Неполная версия; переключение запрещено')
  c.execute('UPDATE ingest.batch SET is_active=false WHERE is_active')
  c.execute('UPDATE ingest.batch SET is_active=true WHERE batch_id=%s',(batch_id,))
 return {'active_batch':batch_id,'rows':actual}
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--file');a.add_argument('--manifest');a.add_argument('--activate',type=int);args=a.parse_args()
 print(json.dumps(activate(args.activate) if args.activate else load(args.file,args.manifest),ensure_ascii=False))
