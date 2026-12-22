"""Развертывание только в пустой отдельной базе; существующие схемы не удаляются."""
from db_access import connect,ROOT
from load_data import load
def main():
 for name in ['ppp_sample.csv.gz','source.json']:
  if not (ROOT/'data'/name).exists():raise FileNotFoundError('Сначала приложите исходные данные или выполните prepare_source.py: '+name)
 with connect() as c:
  if c.execute("SELECT EXISTS(SELECT FROM pg_namespace WHERE nspname IN ('history','model','ingest'))").fetchone()[0]:
   raise RuntimeError('Схемы уже существуют. Для полной установки создайте отдельную пустую БД. Повтор загрузки: load_data.py.')
  c.execute((ROOT/'sql/schema.sql').read_text(encoding='utf8'))
  c.execute((ROOT/'sql/triggers_functions.sql').read_text(encoding='utf8'))
  c.execute((ROOT/'sql/indexes.sql').read_text(encoding='utf8'))
  c.execute('CREATE INDEX collateral_assigned ON model.loan_collateral(collateral_id)')
 print(load(),flush=True)
 with connect() as c:
  c.execute((ROOT/'sql/seed.sql').read_text(encoding='utf8'))
  c.execute((ROOT/'sql/roles.sql').read_text(encoding='utf8'))
 with connect(autocommit=True) as c:c.execute('VACUUM (ANALYZE)')
 print('Установка завершена',flush=True)
if __name__=='__main__':main()
