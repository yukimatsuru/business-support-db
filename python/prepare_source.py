"""Скачивание фиксированного среза PPP без имён и адресов получателей."""
from pathlib import Path
import csv,gzip,io,json,hashlib,urllib.request
from datetime import datetime
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[1]
URL='https://data.sba.gov/sites/default/files/distribution/SBA-OCA-2022-07-001/public_150k_plus_240930.csv'
URLS=[URL,URL.replace('public_150k_plus','public_up_to_150k_1')]
FIELDS=['source_id','approved_on','state','industry','initial_amount','current_amount','status','jobs','lender']
def main():
 dest=ROOT/'data/ppp_sample.csv.gz';dest.parent.mkdir(exist_ok=True)
 if dest.exists():raise SystemExit('Файл уже существует. Удалите только его, если действительно нужна повторная загрузка.')
 tmp=dest.with_suffix('.partial');n=0;seen=set();skipped=0
 try:
  counts=[]
  with gzip.open(tmp,'wt',encoding='utf8',newline='') as out:
   writer=csv.writer(out);writer.writerow(FIELDS)
   for url in URLS:
    start=n;req=urllib.request.Request(url,headers={'User-Agent':'BusinessSupportStudy/1.0'})
    with urllib.request.urlopen(req,timeout=120) as response:
     rows=csv.DictReader(io.TextIOWrapper(response,encoding='latin-1',newline=''))
     for row in rows:
      try:
       key=row['LoanNumber'].strip();date=datetime.strptime(row['DateApproved'],'%m/%d/%Y').date().isoformat()
       initial=Decimal(row['InitialApprovalAmount']);current=Decimal(row['CurrentApprovalAmount'])
       if not key or key in seen or initial<0 or current<0:raise ValueError('key/amount')
       jobs=row['JobsReported'].strip();jobs=str(int(Decimal(jobs))) if jobs else ''
       if jobs and int(jobs)<0:jobs=''
      except (ValueError,KeyError,ArithmeticError):skipped+=1;continue
      seen.add(key);writer.writerow([key,date,row['BorrowerState'] or 'NA',row['NAICSCode'] or 'NA',initial,current,row['LoanStatus'],jobs,row['ServicingLenderName'] or 'UNKNOWN'])
      n+=1
      if n%100000==0:print(n,flush=True)
      if n==1000000:break
    counts.append({'url':url,'rows':n-start})
    if n==1000000:break
  if n!=1000000:raise RuntimeError(f'Получено только {n} строк')
  tmp.replace(dest)
  with gzip.open(dest,'rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
  (ROOT/'data/source.json').write_text(json.dumps({'source':'https://data.sba.gov/dataset/ppp-foia','files':counts,'catalog':'https://data.sba.gov/dataset/ppp-foia','release':'2024-09-30','selection':'Файл 150k_plus, затем начало up_to_150k_1 до 1 000 000 корректных уникальных записей; это не случайная и не репрезентативная выборка.','encoding':'ISO-8859-1','rows':n,'skipped':skipped,'csv_sha256':digest,'license':'U.S. Government Works','excluded':['BorrowerName','BorrowerAddress','BorrowerCity','BorrowerZip','Race','Gender','Ethnicity'],'scope':'Сумма current_amount — одобренная сумма, НЕ остаток долга. PPP не требовала залога. Сценарный портфель в схеме model независим от PPP.','prepared_on':'2026-11-25'},ensure_ascii=False,indent=2),encoding='utf8')
  print('READY',n,digest,flush=True)
 except BaseException:
  if tmp.exists():tmp.unlink()
  raise
if __name__=='__main__':main()

