-- Optional owner-only archive extension, installed after coverage.sql.
create table marketprism_coverage.nse_receipts (
 kind text not null check(kind in ('master','eod')),
 source_day date not null,
 source_url text not null,
 last_modified timestamptz,
 received timestamptz not null,
 sha256 text not null check(sha256 ~ '^[0-9a-f]{64}$'),
 accepted integer not null check(accepted>0),
 primary key(kind,source_day)
);
create table marketprism_coverage.nse_gate (
 singleton boolean primary key check(singleton),
 next_request timestamptz not null
);
insert into marketprism_coverage.nse_gate values(true,'-infinity');
alter table marketprism_coverage.nse_receipts enable row level security;
alter table marketprism_coverage.nse_gate enable row level security;
revoke all on marketprism_coverage.nse_receipts,marketprism_coverage.nse_gate from public;
