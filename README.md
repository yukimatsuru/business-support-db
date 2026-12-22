# Контур поддержки бизнеса

Групповой проект по базам данных. Олейник Валерия Витальевна, Токарева Дарья Геннадьевна. РГАУ–МСХА имени К. А. Тимирязева, ДЭ 18-25.

15 таблиц, 1 000 000 реальных записей PPP, независимый сценарный портфель 6 000 предприятий и 24 000 кредитов, 8 аналитических запросов, 4 роли, ограничения и аудит. Финансы, залоги и поручители вымышлены и не связаны с реальными получателями PPP. CurrentApprovalAmount не является остатком долга. Источник и точный отбор: data/source.json. Это не репрезентативная выборка всей программы.

[Открыть реестр](https://support--studlab26.sourcecraft.site/) · [Отчёт Word](report.docx) · [Отчёт PDF](report.pdf) · [Слайды](slides/presentation.pdf) · [Схема базы](docs/diagrams/er_diagram.png)

## Что можно проверить
1. При выручке 1 000 000 ₽ в разделе «Правила и код» введите 500 000 ₽. Договор укладывается в лимит. При 500 001 ₽ правило отклонит заявку.
2. В разделе «Запросы SQL» выберите Q7. Рядом с текстом запроса появится таблица по месяцам. [Восемь запросов](sql/queries.sql) можно выполнить в отдельной учебной базе.
3. [Сводка измерений](results/benchmark_restart/summary.json) содержит результаты после перезапуска. В [архиве](results/benchmark_restart/plans.zip) находятся 30 исходных планов.

## Просмотр
Открыть web/index.html или index.html в корне распакованного комплекта. Работает без сервера и интернета. Режим подписан как сохранённая копия результатов SQL. Фильтры, пагинация, CSV и калькулятор работают локально. SQL в браузере не исполняется.

## Полная установка в пустую БД
Нужны Python 3.12+, PostgreSQL 16, около 2 ГБ свободного места. Проверено на PostgreSQL 16.13 Windows. Для первого получения пакетов нужен интернет; набор данных и дамп уже в архиве. Docker — дополнительный способ получить сервер, локальная проверка проводилась на установленном PostgreSQL.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Заменить POSTGRES_PASSWORD в .env своим локальным паролем
docker compose up -d
$env:DATABASE_URL='host=127.0.0.1 port=55449 dbname=business_support user=postgres password=YOUR_PASSWORD'
.\.venv\Scripts\python.exe python/setup_database.py
.\.venv\Scripts\python.exe tests/test_database.py
.\.venv\Scripts\python.exe python/server.py
```

При использовании своего PostgreSQL создать отдельную пустую БД business_support. Настроить shared_preload_libraries='pg_stat_statements' и track_io_timing=on, перезапустить только учебный сервер. Не запускать setup на рабочей БД. При частичной неудачной установке создать новую пустую БД; скрипт не удаляет существующие схемы.

Сервер Python слушает только 127.0.0.1:8769. Точный адрес печатается в консоли. Остановка — Ctrl+C. Данные читаются под support_analyst. При недоступности API страница явно остаётся в автономном режиме. Для обычных пользователей выдавать отдельные LOGIN с членством в NOLOGIN-ролях; не раздавать пароль владельца.

## Команды
```powershell
python python/db_access.py borrower 1
python python/db_access.py quality
python python/db_access.py rollback
python python/db_access.py export
python python/load_data.py
python python/load_data.py --activate 1
python python/benchmark.py
python python/export_snapshot.py
```

Повторная загрузка того же SHA-256 не дублирует строки. --activate возвращает уже опубликованный снимок. prepare_source.py нужен только для повторного получения среза; он скачивает примерно 450 МБ первого файла и начало второго и не перезаписывает готовый CSV. Режим выбора и контрольная сумма зафиксированы в source.json.

После изменения учебных договоров владелец выполняет REFRESH MATERIALIZED VIEW mart.borrower_risk, затем export_snapshot.py обновляет автономную копию. benchmark.py временно снимает пять своих индексов и восстанавливает их в finally; выполнять только на учебной копии без конкурентной нагрузки.

## EXPLAIN ANALYZE
| Запрос | Индекс | До, мс | После, мс | План до | План после |
|---|---|---:|---:|---|---|
| B1 Одобрения за день | ppp_date | 36.659 | 0.044 | Seq Scan ppp_loan | Index Only Scan ppp_date |
| B2 Объем отдельного кредитора | ppp_lender | 48.837 | 0.020 | Seq Scan ppp_loan | Index Only Scan ppp_lender |
| B3 Отрасль в регионе | ppp_region_industry | 56.272 | 0.027 | Seq Scan ppp_loan | Index Only Scan ppp_region_industry |
| B4 Крупнейшие одобренные суммы | ppp_amount | 150.929 | 0.022 | Seq Scan ppp_loan | Index Scan ppp_amount |
| B5 Заявки с 400 и более рабочими местами | ppp_jobs | 64.582 | 0.870 | Seq Scan ppp_loan | Index Only Scan ppp_jobs |

Один прогрев, три измерения в каждой фазе, медиана. Тёплый кэш; кэш ОС и shared_buffers не очищались. JIT off, параллелизм 0, принудительного Index Scan нет. PK/UNIQUE сохранялись. Полные планы и все повторения: results/explain. Контрольные параметры: results/benchmark.json. Ускорение относится к этим селективным запросам, а не ко всем операциям. Пять дополнительных индексов занимают около 121 МиБ.

## Восстановление
```powershell
createdb -h 127.0.0.1 -p 55449 -U postgres business_support_restore
pg_restore -h 127.0.0.1 -p 55449 -U postgres -d business_support_restore --no-owner --no-acl --exit-on-error backups/business_support.dump
psql -h 127.0.0.1 -p 55449 -U postgres -d business_support_restore -v ON_ERROR_STOP=1 -f sql/roles.sql
```
Изменить dbname в DATABASE_URL и запустить tests/test_database.py. Дамп без владельца и ACL: роли и GRANT применяются отдельно. Восстановление в отдельную БД проверено, 33 теста прошли; столько же прошло после установки из CSV. Не использовать --clean против чужой базы.

## Состав
- sql: схема, начальные сценарии, восемь запросов, функции, триггеры, роли, индексы и статистика.
- python: загрузка, параметризованный доступ, экспорт, сервер, эксперимент.
- data: полный выбранный срез, манифест происхождения и CSV сценарной витрины.
- docs: карта данных, матрица доступа, ER-диаграмма, исходное задание.
- results: результаты SQL, исходные планы EXPLAIN, статистика и примеры аудита/отказов.
- tests: интеграционные тесты; изменяющие проверки откатываются.
- web: автономный интерфейс.
- backups: дамп для восстановления.

В исходном задании три участника; состав из двух требуется согласовать с преподавателем. Дополнительные методички по паттернам и чек-лист семинара 14 не предоставлены: точная сверка с ними остаётся открытой.

Параметр ?live=1 в адресе, напечатанном server.py, включает живое чтение. Без него интерфейс автономный. В первой строке с const repositoryUrl в web/links.js можно указать URL общего репозитория. Ссылка на историю изменений формируется автоматически. Изменения в GitHub не обновляют отдельный сайт на SourceCraft.
