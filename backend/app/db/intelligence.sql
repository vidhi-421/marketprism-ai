-- Optional, one-time installation after coverage.sql and runtime_roles.sql.
create schema marketprism_quant;
revoke all on schema marketprism_quant from public;
create table marketprism_quant.observations (
 series text not null, day date not null, payload jsonb not null,
 digest text not null check(length(digest)=64), received timestamptz not null default now(),
 primary key(series,day)
);
create table marketprism_quant.registry (
 series text not null, origin date not null, horizon int not null check(horizon in (1,5,20,60)),
 version text not null, dataset text not null, report jsonb not null, artifact_sha text,
 created timestamptz not null default now(), primary key(series,origin,horizon,version)
);
create table marketprism_quant.outcomes (
 series text not null, origin date not null, horizon int not null, version text not null,
 target date not null check(target>origin), realized float8 not null, correct boolean not null,
 primary key(series,origin,horizon,version),
 foreign key(series,origin,horizon,version) references marketprism_quant.registry
);
create index quant_recent on marketprism_quant.registry(series,origin desc,created desc);
grant usage on schema marketprism_quant,marketprism_coverage to marketprism_worker;
grant usage on schema marketprism_quant to marketprism_api;
grant select on marketprism_coverage.daily to marketprism_worker;
create policy quant_archive on marketprism_coverage.daily for select to marketprism_worker using(true);
do $$
declare t text;
begin
 foreach t in array array['observations','registry','outcomes'] loop
  execute format('alter table marketprism_quant.%I enable row level security',t);
  execute format('revoke all on marketprism_quant.%I from public',t);
  execute format('grant select on marketprism_quant.%I to marketprism_api,marketprism_worker',t);
  execute format('grant insert on marketprism_quant.%I to marketprism_worker',t);
  execute format('create policy quant_read on marketprism_quant.%I for select to marketprism_api,marketprism_worker using(true)',t);
  execute format('create policy quant_append on marketprism_quant.%I for insert to marketprism_worker with check(true)',t);
 end loop;
end $$;
