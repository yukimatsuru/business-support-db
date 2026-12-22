"""Замеры SELECT после перезапуска отдельного тестового кластера PostgreSQL 16.

Кластер должен быть копией, созданной специально для опыта. Перед каждым
измерением сервер перезапускается, а пользовательские буферы проверяются.
debug_io_direct=data уменьшает влияние файлового кэша ОС. Кэш накопителя
этот опыт не контролирует. Прежние результаты после прогрева не заменяются.
"""
from pathlib import Path
import argparse,datetime,hashlib,json,platform,statistics,subprocess,sys
import psycopg
from psycopg import sql

ROOT=Path(__file__).resolve().parents[1]
MARKER='COURSEWORK_BENCHMARK_ONLY'

def validate_cluster(folder,project):
    path=Path(folder).resolve()
    if not (path/'PG_VERSION').is_file() or (path/'PG_VERSION').read_text().strip()!='16':
        raise ValueError('Нужна отдельная копия кластера PostgreSQL 16')
    if not (path/MARKER).is_file() or (path/MARKER).read_text('utf8').strip()!=project:
        raise ValueError('Нет отметки отдельного тестового кластера')
    if path.name not in ['benchmark-cluster-credit','benchmark-cluster-support']:
        raise ValueError('Имя каталога не соответствует выделенному стенду')
    return path

def scans(node):
    found=[]
    if 'Scan' in node['Node Type']:
        found.append(node['Node Type']+' '+node.get('Index Name',node.get('Relation Name','')))
    for child in node.get('Plans',[]):found.extend(scans(child))
    return sorted(set(found))

class Lab:
    def __init__(self,args):
        self.args=args;self.data=validate_cluster(args.pgdata,args.project)
        self.ctl=Path(args.pg_bin).resolve()/'pg_ctl.exe'
        if not self.ctl.is_file():raise ValueError('Не найден pg_ctl.exe')
        self.output=Path(args.output).resolve();self.output.mkdir(parents=True,exist_ok=True)
        self.dsn=f'postgresql://postgres@127.0.0.1:{args.port}/{args.database}'
        self.started=False
    def ctl_run(self,*args):
        # On Windows the server inherits pipe handles from pg_ctl. A real file
        # avoids waiting for those handles until the server itself exits.
        with (self.output/'control.log').open('ab') as log:
            r=subprocess.run([str(self.ctl),'-D',str(self.data),*args],stdin=subprocess.DEVNULL,
                             stdout=log,stderr=log,timeout=60,
                             creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if r.returncode:raise RuntimeError(f'pg_ctl {args[0]}: {r.returncode}; журнал: {self.output/"postgres.log"}')
        return r
    def start(self):
        if (self.data/'postmaster.pid').exists():raise RuntimeError('Тестовый кластер уже запущен; автоматическая остановка чужого процесса запрещена')
        options=(f'-p {self.args.port} -h 127.0.0.1 -c debug_io_direct=data '
                 '-c autovacuum=off -c jit=off -c max_parallel_workers_per_gather=0 '
                 '-c shared_buffers=256MB -c track_io_timing=on')
        self.started=True
        self.ctl_run('-l',str(self.output/'postgres.log'),'-o',options,'-w','start')
    def stop(self):
        if self.started:
            if (self.data/'postmaster.pid').exists():self.ctl_run('-m','fast','-w','stop')
            self.started=False
    def connect(self):
        c=psycopg.connect(self.dsn,autocommit=True,prepare_threshold=None)
        actual=Path(c.execute('SHOW data_directory').fetchone()[0]).resolve()
        if actual!=self.data:
            c.close();raise RuntimeError('Подключение ведёт не к выделенной копии')
        if c.execute('SHOW debug_io_direct').fetchone()[0]!='data':
            c.close();raise RuntimeError('Прямое чтение данных не включено')
        c.execute("SET statement_timeout='180s'")
        return c
    def cached_user_blocks(self,c):
        return c.execute('''SELECT count(*) FROM pg_buffercache b
          JOIN pg_class r ON b.relfilenode=pg_relation_filenode(r.oid)
          JOIN pg_namespace n ON n.oid=r.relnamespace
          WHERE b.reldatabase=(SELECT oid FROM pg_database WHERE datname=current_database())
          AND n.nspname NOT IN ('pg_catalog','information_schema','public')
          AND n.nspname NOT LIKE 'pg_toast%' AND n.nspname NOT LIKE 'pg_temp%' ''').fetchone()[0]

def load_queries(root,project):
    old=json.loads((root/'results/benchmark.json').read_text('utf8'))
    if project=='credit':
        return [{'id':k,'sql':v['sql'],'params':[]} for k,v in old.items()]
    return [{k:q[k] for k in ['id','sql','params']} for q in old['queries']]

def run(args):
    root=Path(args.project_root).resolve();lab=Lab(args);queries=load_queries(root,args.project)
    indexes=([('credit',x) for x in ['idx_loan_borrower','idx_loan_approval','idx_loan_lender','idx_borrower_region']]+[('private','idx_financial_year_profit')]
             if args.project=='credit' else [('history',x) for x in ['ppp_date','ppp_lender','ppp_region_industry','ppp_amount','ppp_jobs']])
    index_sql=(root/'sql/indexes.sql').read_text('utf8')
    if args.project=='support':index_sql=';'.join(index_sql.split(';')[:5])+';'
    summary={'date':datetime.date.today().isoformat(),'project':args.project,'platform':platform.platform(),
             'method':f'Restart before every measured SELECT; debug_io_direct=data; 0 user relation buffers checked before each query; no warmup; {args.repeats} repeats; median Execution Time; same data and planner settings in both phases',
             'scope':'PostgreSQL user buffers reset. Direct I/O minimizes OS relation-file caching. Controller/SSD cache is not reset; this is not a completely uncached physical-disk measurement.',
             'queries':[],'runs':[],'source_script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    try:
        lab.start()
        with lab.connect() as c:
            c.execute('CREATE EXTENSION IF NOT EXISTS pg_buffercache')
            summary['server']=c.execute('SELECT version()').fetchone()[0]
            summary['rows']=c.execute('SELECT count(*) FROM '+('credit.loan_contract' if args.project=='credit' else 'history.ppp_loan')).fetchone()[0]
            summary['settings']={k:c.execute('SHOW '+k).fetchone()[0] for k in ['shared_buffers','debug_io_direct','jit','max_parallel_workers_per_gather','track_io_timing','autovacuum']}
            for schema,name in indexes:c.execute(sql.SQL('DROP INDEX IF EXISTS {}.{}').format(sql.Identifier(schema),sql.Identifier(name)))
            c.execute('VACUUM (ANALYZE)')
        lab.stop()
        for phase in ['before','after']:
            if phase=='after':
                lab.start()
                with lab.connect() as c:c.execute(index_sql);c.execute('VACUUM (ANALYZE)')
                lab.stop()
            for q in queries:
                runs=[]
                for rep in range(1,args.repeats+1):
                    lab.start()
                    with lab.connect() as c:
                        start=c.execute('SELECT pg_postmaster_start_time()').fetchone()[0].isoformat()
                        cached=lab.cached_user_blocks(c)
                        if cached!=0:raise RuntimeError(f'Перед запросом найдено {cached} буферов пользовательских объектов')
                        plan=c.execute('EXPLAIN (ANALYZE,BUFFERS,SETTINGS,FORMAT JSON) '+q['sql'],q['params'] or None).fetchone()[0][0]
                        row={'query':q['id'],'phase':phase,'repeat':rep,'server_start':start,'cached_user_blocks_before':cached,'plan':plan}
                        (lab.output/f'{q["id"]}_{phase}_{rep}.json').write_text(json.dumps(row,ensure_ascii=False,indent=2),'utf8')
                        runs.append(row);summary['runs'].append({k:v for k,v in row.items() if k!='plan'})
                    lab.stop()
                    print(args.project,phase,q['id'],rep,plan['Execution Time'],'ms',flush=True)
                median=statistics.median(r['plan']['Execution Time'] for r in runs)
                chosen=min(runs,key=lambda r:abs(r['plan']['Execution Time']-median))['plan'];node=chosen['Plan']
                item=next((x for x in summary['queries'] if x['id']==q['id']),None)
                if item is None:item=dict(q);summary['queries'].append(item)
                item[phase]={'median_ms':median,'runs_ms':[r['plan']['Execution Time'] for r in runs],
                             'shared_hit':node.get('Shared Hit Blocks',0),'shared_read':node.get('Shared Read Blocks',0),
                             'io_read_ms':node.get('I/O Read Time',0),'rows':node['Actual Rows'],'scans':scans(node)}
                (lab.output/'summary.partial.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),'utf8')
        starts=[r['server_start'] for r in summary['runs']]
        assert len(starts)==len(set(starts))==len(queries)*2*args.repeats
        for q in summary['queries']:
            assert q['before']['rows']==q['after']['rows']
            q['speedup']=q['before']['median_ms']/q['after']['median_ms']
        summary['completed']=True
        (lab.output/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),'utf8')
        return summary
    finally:lab.stop()

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project',choices=['credit','support'],required=True)
    p.add_argument('--project-root',default=str(ROOT))
    p.add_argument('--pgdata',required=True);p.add_argument('--pg-bin',required=True)
    p.add_argument('--database',required=True);p.add_argument('--port',type=int,required=True)
    p.add_argument('--output',required=True);p.add_argument('--repeats',type=int,default=3)
    return p

if __name__=='__main__':
    args=parser().parse_args()
    if not 1024<=args.port<=65535 or args.repeats<1:raise SystemExit('Некорректные параметры опыта')
    run(args)
