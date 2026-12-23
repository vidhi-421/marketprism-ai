-- Optional archive extension. Apply once, after coverage.sql and runtime_roles.sql.
create table marketprism_coverage.scans (
 isin text not null, exchange text not null check(exchange in ('NSE','BSE')),
 day date not null, received timestamptz not null, model text not null,
 calculated timestamptz not null default clock_timestamp(), summary jsonb not null,
 primary key(isin,exchange,day,received,model),
 foreign key (isin,exchange,day) references marketprism_coverage.daily
);
create table marketprism_coverage.disclosures (
 isin text not null, exchange text not null check(exchange in ('NSE','BSE')),
 kind text not null check(kind in ('news','action','fundamentals')),
 reference text not null, published timestamptz not null,
 received timestamptz not null default clock_timestamp(), payload jsonb not null,
 primary key(isin,exchange,kind,reference)
);
create index disclosures_latest on marketprism_coverage.disclosures(isin,exchange,kind,published desc);
grant usage on schema marketprism_coverage to marketprism_worker;
grant select on marketprism_coverage.listings,marketprism_coverage.daily to marketprism_worker;
create policy scan_listing on marketprism_coverage.listings for select to marketprism_worker using(true);
create policy scan_daily on marketprism_coverage.daily for select to marketprism_worker using(true);
do $$
declare t text;
begin
 foreach t in array array['scans','disclosures'] loop
  execute format('alter table marketprism_coverage.%I enable row level security',t);
  execute format('revoke all on marketprism_coverage.%I from public',t);
  execute format('grant select on marketprism_coverage.%I to marketprism_api,marketprism_worker',t);
  execute format('grant insert on marketprism_coverage.%I to marketprism_worker',t);
  execute format('create policy research_read on marketprism_coverage.%I for select to marketprism_api,marketprism_worker using(true)',t);
  execute format('create policy research_append on marketprism_coverage.%I for insert to marketprism_worker with check(true)',t);
 end loop;
end $$;
