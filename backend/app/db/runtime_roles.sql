-- One-time bootstrap in an isolated database. Fail on pre-existing names.
-- Run in one transaction as the owner after migrations.
create role marketprism_api nologin nosuperuser nobypassrls;
create role marketprism_worker nologin nosuperuser nobypassrls;
grant usage on schema marketprism to marketprism_api,marketprism_worker;
grant select on marketprism.migrations,marketprism.securities,marketprism.exchange_listings,
 marketprism.price_bars,marketprism.demo_predictions,marketprism.demo_results,
 marketprism.worker_runs to marketprism_api,marketprism_worker;
grant insert on marketprism.demo_predictions to marketprism_api,marketprism_worker;
grant usage on sequence marketprism.demo_predictions_id_seq to marketprism_api,marketprism_worker;
grant select,insert,delete on marketprism.watchlists to marketprism_api;
grant select,insert,update on marketprism.notification_preferences to marketprism_api;
grant select,insert on marketprism.delivery_events to marketprism_api;
grant insert on marketprism.audit_events to marketprism_api;
grant usage on sequence marketprism.audit_events_id_seq to marketprism_api;
grant insert on marketprism.price_bars,marketprism.worker_runs,marketprism.demo_results to marketprism_worker;
grant select,insert on marketprism.demo_indicators to marketprism_worker;
