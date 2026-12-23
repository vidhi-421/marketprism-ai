-- Runtime sessions SET LOCAL ROLE to the reviewed NOLOGIN groups.
-- No read or write policy is needed for reserved or future datasets.
do $$
declare t text;
begin
  foreach t in array array['migrations','securities','exchange_listings','price_bars',
      'demo_predictions','demo_results','worker_runs','demo_indicators','evidence',
      'fundamentals','feature_snapshots','forecasts','forecast_outcomes',
      'automation_jobs','audit_events','watchlists','notification_preferences','delivery_events']
  loop
    execute format('alter table marketprism.%I enable row level security',t);
  end loop;
  foreach t in array array['migrations','securities','exchange_listings','price_bars',
      'demo_predictions','demo_results','worker_runs']
  loop
    execute format('create policy runtime_read on marketprism.%I for select
      using (current_user in (''marketprism_api'',''marketprism_worker''))',t);
  end loop;
  foreach t in array array['price_bars','demo_results','worker_runs','demo_indicators']
  loop
    execute format('create policy worker_append on marketprism.%I for insert
      with check (current_user = ''marketprism_worker'')',t);
  end loop;
  foreach t in array array['anon','authenticated']
  loop
    if exists (select 1 from pg_roles where rolname=t) then
      execute format('revoke all on schema marketprism from %I',t);
      execute format('revoke all on all tables in schema marketprism from %I',t);
      execute format('revoke all on all sequences in schema marketprism from %I',t);
    end if;
  end loop;
end $$;
create policy worker_read on marketprism.demo_indicators for select
 using (current_user='marketprism_worker');
create policy runtime_append on marketprism.demo_predictions for insert
 with check (current_user in ('marketprism_api','marketprism_worker'));
create policy audit_append on marketprism.audit_events for insert
 with check (current_user='marketprism_api');
