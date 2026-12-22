-- Q1. Пять учебных заемщиков с наибольшей прибылью за предыдущий год и их непогашенный долг.
WITH top_profit AS(SELECT borrower_id,net_profit FROM model.financial WHERE report_year=2025 ORDER BY net_profit DESC,borrower_id LIMIT 5),
 debt AS(SELECT borrower_id,sum(outstanding) AS debt FROM model.loan GROUP BY borrower_id)
SELECT b.name,t.net_profit,coalesce(d.debt,0) AS outstanding FROM top_profit t JOIN model.borrower b USING(borrower_id) LEFT JOIN debt d USING(borrower_id) ORDER BY t.net_profit DESC,b.borrower_id;
-- Q2. Недостаточно обеспеченные кредиты. Сначала суммируем назначенный залог, чтобы JOIN не умножал долг.
WITH coverage AS(SELECT l.loan_id,l.principal,coalesce(sum(c.assigned_value),0) AS collateral FROM model.loan l LEFT JOIN model.loan_collateral c USING(loan_id) GROUP BY l.loan_id),
 ranked AS(SELECT *,round(collateral/principal*100,2) AS coverage_pct,rank() OVER(ORDER BY collateral/principal) AS deficit_rank FROM coverage)
SELECT * FROM ranked WHERE collateral<0.8*principal ORDER BY coverage_pct,loan_id;
-- Q3. Фактические суммы одобрения PPP по регионам. Это не задолженность и не выплаты по кредитам.
SELECT r.code,count(*) AS loans,sum(l.current_amount) AS approved_amount FROM mart.ppp_current l JOIN history.region r ON r.code=l.region_code GROUP BY r.code ORDER BY approved_amount DESC;
-- Q4. Витрина сценарного риска с выручкой, прибылью и долгом.
SELECT * FROM mart.borrower_risk ORDER BY debt_ratio DESC,borrower_id;
-- Обновление владельцем после фиксации транзакции: REFRESH MATERIALIZED VIEW mart.borrower_risk;
-- Q5. Три крупнейших кредитора в каждом регионе; оконная функция.
WITH v AS(SELECT region_code,lender_id,sum(current_amount) AS approved FROM mart.ppp_current GROUP BY region_code,lender_id),
 r AS(SELECT *,dense_rank() OVER(PARTITION BY region_code ORDER BY approved DESC) AS position FROM v)
SELECT r.region_code,l.name,r.approved,r.position FROM r JOIN history.lender l USING(lender_id) WHERE position<=3 ORDER BY region_code,position;
-- Q6. Распределение учебных заемщиков по отрасли и категории риска.
SELECT sector,risk,count(*) AS borrowers,sum(outstanding) AS debt FROM mart.borrower_risk GROUP BY sector,risk ORDER BY sector,risk;
-- Q7. Динамика числа одобрений PPP по месяцам и изменение относительно предыдущего месяца.
WITH m AS(SELECT date_trunc('month',approved_on)::date AS month,count(*) AS n FROM mart.ppp_current GROUP BY 1)
SELECT month,n,n-lag(n) OVER(ORDER BY month) AS change FROM m ORDER BY month;
-- Q8. Контроль пропусков занятости по отраслям; NULL не подменяется нулем.
SELECT industry_code,count(*) AS loans,count(*) FILTER(WHERE jobs IS NULL) AS unknown_jobs,avg(jobs) AS average_reported_jobs FROM mart.ppp_current GROUP BY industry_code ORDER BY unknown_jobs DESC,industry_code;
