-- Optional append-only selection history. Install once after intelligence.sql.
create table marketprism_quant.releases (
 id bigint generated always as identity primary key,
 series text not null, horizon int not null, version text not null,
 origin date, action text not null check(action in ('promote','rollback')),
 created timestamptz not null default now(),
 foreign key(series,origin,horizon,version) references marketprism_quant.registry
);
create index quant_release_latest on marketprism_quant.releases(series,version,horizon,id desc);
alter table marketprism_quant.releases enable row level security;
revoke all on marketprism_quant.releases from public;
grant select on marketprism_quant.releases to marketprism_api,marketprism_worker;
grant insert on marketprism_quant.releases to marketprism_worker;
create policy release_read on marketprism_quant.releases for select to marketprism_api,marketprism_worker using(true);
create policy release_append on marketprism_quant.releases for insert to marketprism_worker with check(action='rollback' or origin is not null);
