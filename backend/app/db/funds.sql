-- Optional owner-installed snapshot. No personal details or user portfolio tables.
create schema marketprism_funds;
revoke all on schema marketprism_funds from public;
create table marketprism_funds.schemes (
 scheme_id text primary key,
 source_timestamp timestamptz not null,
 received timestamptz not null default clock_timestamp(),
 digest text not null check(digest ~ '^[a-f0-9]{64}$'),
 payload jsonb not null check (payload->>'scheme_id'=scheme_id)
);
alter table marketprism_funds.schemes enable row level security;
revoke all on marketprism_funds.schemes from public;
grant usage on schema marketprism_funds to marketprism_api;
grant select on marketprism_funds.schemes to marketprism_api;
create policy private_view on marketprism_funds.schemes for select to marketprism_api using(true);
