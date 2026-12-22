-- Полностью вымышленные организации и показатели; с реальными получателями PPP не связаны.
INSERT INTO model.sector VALUES(1,'Переработка зерна'),(2,'Молочное производство'),(3,'Овощные хозяйства'),(4,'Хранение продукции'),(5,'Агрологистика'),(6,'Теплицы');
INSERT INTO model.region VALUES('RU-TUL','Тульская область'),('RU-RYA','Рязанская область'),('RU-MOS','Московская область'),('RU-TVE','Тверская область');
INSERT INTO model.borrower SELECT i,'Учебное предприятие '||lpad(i::text,4,'0'),1+(i%6),(ARRAY['RU-TUL','RU-RYA','RU-MOS','RU-TVE'])[1+i%4],true FROM generate_series(1,6000) i;
INSERT INTO model.financial SELECT i,2025,1000000+(i%200)*50000,round((1000000+(i%200)*50000)*(0.03+(i%17)*0.01),2) FROM generate_series(1,6000) i;
INSERT INTO model.loan
 SELECT (b.borrower_id-1)*4+j,b.borrower_id,DATE '2026-01-01'+((b.borrower_id+j)%300),
 round(f.revenue*(0.12+(b.borrower_id%4)*0.10),2),
 CASE WHEN (b.borrower_id+j)%11=0 THEN 0 ELSE round(f.revenue*(0.12+(b.borrower_id%4)*0.10)*(0.5+(b.borrower_id%5)*0.1),2) END,
 CASE WHEN (b.borrower_id+j)%11=0 THEN 'CLOSED' ELSE 'ACTIVE' END
 FROM model.borrower b JOIN model.financial f USING(borrower_id) CROSS JOIN generate_series(1,4) j;
INSERT INTO model.collateral SELECT loan_id,CASE loan_id%3 WHEN 0 THEN 'EQUIPMENT' WHEN 1 THEN 'STOCK' ELSE 'PROPERTY' END,principal*(0.4+(loan_id%7)*0.15) FROM model.loan WHERE loan_id%9<>0;
INSERT INTO model.loan_collateral SELECT c.collateral_id,c.collateral_id,c.appraised_value FROM model.collateral c;
INSERT INTO model.guarantor SELECT i,'Учебный поручитель '||i,'guarantor'||i||'@example.invalid' FROM generate_series(1,2000)i;
INSERT INTO model.loan_guarantor SELECT loan_id,1+(loan_id%2000) FROM model.loan WHERE loan_id%3=0;
CREATE MATERIALIZED VIEW mart.borrower_risk AS
 WITH debt AS(SELECT borrower_id,sum(outstanding) AS outstanding,count(*) AS loan_count FROM model.loan GROUP BY borrower_id)
 SELECT b.borrower_id,b.name,s.name AS sector,b.region_code,f.report_year,f.revenue,f.net_profit,
 coalesce(d.outstanding,0)::numeric(18,2) AS outstanding,coalesce(d.loan_count,0) AS loan_count,
 round(coalesce(d.outstanding,0)/f.revenue,4) AS debt_ratio,model.risk(b.borrower_id,f.report_year) AS risk
 FROM model.borrower b JOIN model.sector s USING(sector_id) JOIN model.financial f USING(borrower_id) LEFT JOIN debt d USING(borrower_id);
CREATE UNIQUE INDEX borrower_risk_key ON mart.borrower_risk(borrower_id,report_year);
