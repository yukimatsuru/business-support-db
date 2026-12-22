CREATE INDEX ppp_date ON history.ppp_loan(approved_on) INCLUDE(current_amount);
CREATE INDEX ppp_lender ON history.ppp_loan(lender_id) INCLUDE(current_amount);
CREATE INDEX ppp_region_industry ON history.ppp_loan(region_code,industry_code) INCLUDE(current_amount);
CREATE INDEX ppp_amount ON history.ppp_loan(current_amount DESC);
CREATE INDEX ppp_jobs ON history.ppp_loan(jobs) WHERE jobs>=400;
CREATE INDEX loan_borrower ON model.loan(borrower_id) INCLUDE(outstanding,principal,issued_on);
CREATE INDEX finance_profit ON model.financial(report_year,net_profit DESC) INCLUDE(borrower_id);
