CREATE FUNCTION model.risk(p_borrower integer,p_year integer DEFAULT 2025) RETURNS text
LANGUAGE plpgsql STABLE SET search_path=pg_catalog AS $$
DECLARE revenue_value numeric; debt numeric;
BEGIN
 SELECT revenue INTO revenue_value FROM model.financial WHERE borrower_id=p_borrower AND report_year=p_year;
 IF NOT FOUND THEN RETURN 'UNKNOWN'; END IF;
 SELECT coalesce(sum(outstanding),0) INTO debt FROM model.loan WHERE borrower_id=p_borrower;
 RETURN CASE WHEN debt/revenue_value>1.2 THEN 'HIGH' WHEN debt/revenue_value>0.6 THEN 'MEDIUM' ELSE 'LOW' END;
END $$;
CREATE FUNCTION model.check_loan_limit() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE r numeric; y integer;
BEGIN
 -- Блокировка строки отчета сериализует изменение выручки и проверку кредита.
 y:=extract(year FROM NEW.issued_on)::integer-1;
 SELECT revenue INTO r FROM model.financial WHERE borrower_id=NEW.borrower_id AND report_year=y FOR UPDATE;
 IF r IS NULL THEN RAISE EXCEPTION 'Нет финансового отчета за % для заемщика %',y,NEW.borrower_id USING ERRCODE='23514'; END IF;
 IF NEW.principal>0.5*r THEN RAISE EXCEPTION 'Кредит % превышает 50 процентов выручки % за %',NEW.principal,r,y USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER loan_limit BEFORE INSERT OR UPDATE ON model.loan FOR EACH ROW EXECUTE FUNCTION model.check_loan_limit();
CREATE FUNCTION model.protect_financial() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
BEGIN
 IF TG_OP='DELETE' THEN
  IF EXISTS(SELECT FROM model.loan WHERE borrower_id=OLD.borrower_id AND extract(year FROM issued_on)-1=OLD.report_year) THEN
   RAISE EXCEPTION 'Отчет используется кредитами' USING ERRCODE='23514'; END IF;
  RETURN OLD;
 END IF;
 IF (NEW.borrower_id,NEW.report_year) IS DISTINCT FROM (OLD.borrower_id,OLD.report_year) THEN
  RAISE EXCEPTION 'Ключ опубликованного отчета менять нельзя' USING ERRCODE='23514'; END IF;
 IF EXISTS(SELECT FROM model.loan WHERE borrower_id=OLD.borrower_id AND extract(year FROM issued_on)-1=OLD.report_year AND principal>0.5*NEW.revenue) THEN
  RAISE EXCEPTION 'Снижение выручки нарушает лимит существующего кредита' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER financial_guard BEFORE UPDATE OR DELETE ON model.financial FOR EACH ROW EXECUTE FUNCTION model.protect_financial();
CREATE FUNCTION model.check_collateral() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE v numeric; used numeric;
BEGIN
 SELECT appraised_value INTO v FROM model.collateral WHERE collateral_id=NEW.collateral_id FOR UPDATE;
 SELECT coalesce(sum(assigned_value),0) INTO used FROM model.loan_collateral WHERE collateral_id=NEW.collateral_id AND (TG_OP='INSERT' OR (loan_id,collateral_id)<>(OLD.loan_id,OLD.collateral_id));
 IF used+NEW.assigned_value>v THEN RAISE EXCEPTION 'Сумма распределения залога превышает оценку' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER collateral_limit BEFORE INSERT OR UPDATE ON model.loan_collateral FOR EACH ROW EXECUTE FUNCTION model.check_collateral();
CREATE FUNCTION model.protect_appraisal() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
BEGIN
 IF NEW.appraised_value<(SELECT coalesce(sum(assigned_value),0) FROM model.loan_collateral WHERE collateral_id=OLD.collateral_id) THEN
 RAISE EXCEPTION 'Новая оценка ниже распределенного обеспечения' USING ERRCODE='23514'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER appraisal_guard BEFORE UPDATE ON model.collateral FOR EACH ROW EXECUTE FUNCTION model.protect_appraisal();
CREATE FUNCTION security.capture_change() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog AS $$
BEGIN
 INSERT INTO security.audit_event(login_name,actor_role,table_name,operation,old_row,new_row)
 VALUES(session_user,coalesce(nullif(current_setting('role',true),'none'),session_user),TG_TABLE_SCHEMA||'.'||TG_TABLE_NAME,TG_OP,
 CASE WHEN TG_OP<>'INSERT' THEN to_jsonb(OLD) END,CASE WHEN TG_OP<>'DELETE' THEN to_jsonb(NEW) END);
 RETURN NULL;
END $$;
CREATE TRIGGER loan_audit AFTER INSERT OR UPDATE OR DELETE ON model.loan FOR EACH ROW EXECUTE FUNCTION security.capture_change();
CREATE TRIGGER finance_audit AFTER INSERT OR UPDATE OR DELETE ON model.financial FOR EACH ROW EXECUTE FUNCTION security.capture_change();
CREATE TRIGGER guarantor_audit AFTER INSERT OR UPDATE OR DELETE ON model.guarantor FOR EACH ROW EXECUTE FUNCTION security.capture_change();
CREATE TRIGGER borrower_audit AFTER INSERT OR UPDATE OR DELETE ON model.borrower FOR EACH ROW EXECUTE FUNCTION security.capture_change();
CREATE TRIGGER collateral_audit AFTER INSERT OR UPDATE OR DELETE ON model.collateral FOR EACH ROW EXECUTE FUNCTION security.capture_change();
CREATE TRIGGER loan_collateral_audit AFTER INSERT OR UPDATE OR DELETE ON model.loan_collateral FOR EACH ROW EXECUTE FUNCTION security.capture_change();
CREATE TRIGGER loan_guarantor_audit AFTER INSERT OR UPDATE OR DELETE ON model.loan_guarantor FOR EACH ROW EXECUTE FUNCTION security.capture_change();
REVOKE ALL ON FUNCTION security.capture_change() FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA model FROM PUBLIC;
