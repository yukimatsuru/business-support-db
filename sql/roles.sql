-- Групповые роли NOLOGIN. Пароли назначают персональным LOGIN вне исходников.
DO $$ BEGIN
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='support_analyst') THEN CREATE ROLE support_analyst NOLOGIN; END IF;
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='support_operator') THEN CREATE ROLE support_operator NOLOGIN; END IF;
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='support_auditor') THEN CREATE ROLE support_auditor NOLOGIN; END IF;
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='support_admin') THEN CREATE ROLE support_admin NOLOGIN; END IF;
END $$;
REVOKE ALL ON ALL TABLES IN SCHEMA model,history,ingest,security,mart FROM PUBLIC;
GRANT USAGE ON SCHEMA mart TO support_analyst;
GRANT SELECT ON ALL TABLES IN SCHEMA mart TO support_analyst;
GRANT USAGE ON SCHEMA model,mart,history TO support_operator;
GRANT SELECT ON ALL TABLES IN SCHEMA model,mart,history TO support_operator;
GRANT INSERT,UPDATE ON model.loan,model.financial,model.guarantor,model.loan_collateral,model.loan_guarantor TO support_operator;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA model TO support_operator;
GRANT USAGE ON SCHEMA security,mart TO support_auditor;
GRANT SELECT ON security.audit_event TO support_auditor;
GRANT SELECT ON ALL TABLES IN SCHEMA mart TO support_auditor;
GRANT USAGE ON SCHEMA model,history,ingest,mart,security TO support_admin;
GRANT SELECT,INSERT,UPDATE,DELETE ON ALL TABLES IN SCHEMA model,history,ingest TO support_admin;
GRANT SELECT ON ALL TABLES IN SCHEMA mart,security TO support_admin;
GRANT USAGE,SELECT ON ALL SEQUENCES IN SCHEMA history,ingest TO support_admin;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA model TO support_admin;
-- Даже администратор прикладных данных не может менять аудит. SUPERUSER вне модели угроз.
