-- Два независимых контура: фактическая история PPP и учебный кредитный портфель.
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
CREATE SCHEMA ingest;
CREATE SCHEMA history;
CREATE SCHEMA model;
CREATE SCHEMA mart;
CREATE SCHEMA security;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE TABLE ingest.batch (
 batch_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 csv_sha256 text NOT NULL UNIQUE CHECK(length(csv_sha256)=64),
 source_url text NOT NULL, source_date date NOT NULL,
 loaded_at timestamptz NOT NULL DEFAULT now(), row_count bigint NOT NULL CHECK(row_count>0),
 is_active boolean NOT NULL DEFAULT false
);
CREATE UNIQUE INDEX one_active_batch ON ingest.batch(is_active) WHERE is_active;
CREATE TABLE history.region (code text PRIMARY KEY CHECK(length(code)=2));
CREATE TABLE history.industry (code text PRIMARY KEY);
CREATE TABLE history.lender (lender_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY, name text NOT NULL UNIQUE);
CREATE TABLE history.ppp_loan (
 batch_id bigint NOT NULL REFERENCES ingest.batch,
 source_id bigint NOT NULL, approved_on date NOT NULL,
 region_code text NOT NULL REFERENCES history.region,
 industry_code text NOT NULL REFERENCES history.industry,
 lender_id integer NOT NULL REFERENCES history.lender,
 initial_amount numeric(16,2) NOT NULL CHECK(initial_amount>=0),
 current_amount numeric(16,2) NOT NULL CHECK(current_amount>=0),
 status text NOT NULL, jobs integer CHECK(jobs>=0),
 PRIMARY KEY(batch_id,source_id)
);
CREATE TABLE model.sector (sector_id smallint PRIMARY KEY, name text NOT NULL UNIQUE);
CREATE TABLE model.region (code text PRIMARY KEY, name text NOT NULL UNIQUE);
CREATE TABLE model.borrower (
 borrower_id integer PRIMARY KEY, name text NOT NULL UNIQUE,
 sector_id smallint NOT NULL REFERENCES model.sector,
 region_code text NOT NULL REFERENCES model.region,
 scenario boolean NOT NULL DEFAULT true CHECK(scenario)
);
CREATE TABLE model.financial (
 borrower_id integer NOT NULL REFERENCES model.borrower,
 report_year smallint NOT NULL CHECK(report_year BETWEEN 2000 AND 2100),
 revenue numeric(16,2) NOT NULL CHECK(revenue>0),
 net_profit numeric(16,2) NOT NULL CHECK(net_profit<=revenue),
 PRIMARY KEY(borrower_id,report_year)
);
CREATE TABLE model.loan (
 loan_id integer PRIMARY KEY, borrower_id integer NOT NULL REFERENCES model.borrower,
 issued_on date NOT NULL, principal numeric(16,2) NOT NULL CHECK(principal>0),
 outstanding numeric(16,2) NOT NULL CHECK(outstanding>=0 AND outstanding<=principal),
 status text NOT NULL CHECK(status IN ('ACTIVE','CLOSED')),
 CHECK(status<>'CLOSED' OR outstanding=0)
);
CREATE TABLE model.collateral (
 collateral_id integer PRIMARY KEY, kind text NOT NULL CHECK(kind IN ('EQUIPMENT','STOCK','PROPERTY')),
 appraised_value numeric(16,2) NOT NULL CHECK(appraised_value>0)
);
CREATE TABLE model.loan_collateral (
 loan_id integer NOT NULL REFERENCES model.loan,
 collateral_id integer NOT NULL REFERENCES model.collateral,
 assigned_value numeric(16,2) NOT NULL CHECK(assigned_value>0),
 PRIMARY KEY(loan_id,collateral_id)
);
CREATE TABLE model.guarantor (
 guarantor_id integer PRIMARY KEY, full_name text NOT NULL,
 email text NOT NULL UNIQUE CHECK(position('@' in email)>1)
);
CREATE TABLE model.loan_guarantor (
 loan_id integer NOT NULL REFERENCES model.loan,
 guarantor_id integer NOT NULL REFERENCES model.guarantor,
 PRIMARY KEY(loan_id,guarantor_id)
);
CREATE TABLE security.audit_event (
 event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 happened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 login_name text NOT NULL, actor_role text NOT NULL,
 table_name text NOT NULL, operation text NOT NULL CHECK(operation IN ('INSERT','UPDATE','DELETE')),
 old_row jsonb, new_row jsonb, transaction_id bigint NOT NULL DEFAULT txid_current()
);
CREATE VIEW mart.ppp_current AS
 SELECT l.* FROM history.ppp_loan l JOIN ingest.batch b USING(batch_id) WHERE b.is_active;
CREATE VIEW mart.borrower_public AS
 SELECT b.borrower_id,b.name,s.name AS sector,b.region_code FROM model.borrower b JOIN model.sector s USING(sector_id);
