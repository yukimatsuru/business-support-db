"""Интерфейс на 127.0.0.1:8769 с живыми данными PostgreSQL. Только чтение."""
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from urllib.parse import urlsplit
import json
from pathlib import Path
from db_access import ROOT
from export_snapshot import snapshot
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT),**kw)
 def send_head(self):
  path = Path(self.translate_path(self.path)).resolve()
  allowed = (ROOT / 'web', ROOT / 'slides', ROOT / 'docs' / 'diagrams')
  files = ('index.html', 'report.pdf', 'report.docx', 'README.md', 'sql/queries.sql', 'results/benchmark_restart/summary.json')
  if not any(path.is_relative_to(folder) for folder in allowed) and path not in {ROOT / name for name in files}:
   self.send_error(404)
   return None
  return super().send_head()
 def do_GET(self):
  if urlsplit(self.path).path=='/api/snapshot':
   try:
    body=json.dumps(snapshot(),ensure_ascii=False,default=str).encode();self.send_response(200)
   except Exception:
    body=json.dumps({'error':'Нет соединения с учебной БД. Проверьте DATABASE_URL и запуск PostgreSQL.'},ensure_ascii=False).encode();self.send_response(503)
   self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)
  else:super().do_GET()
if __name__=='__main__':
 print('Адрес программы: http://127.0.0.1:8769/web/index.html?live=1\nОстановка: Ctrl+C')
 ThreadingHTTPServer(('127.0.0.1',8769),Handler).serve_forever()
