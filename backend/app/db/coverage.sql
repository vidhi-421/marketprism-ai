-- Optional private archive. Install after runtime_roles.sql, independently of replay.
create schema marketprism_coverage;
revoke all on schema marketprism_coverage from public;

create table marketprism_coverage.listings (
 isin text not null, exchange text not null check(exchange in ('NSE','BSE')),
 symbol text not null, code text, name text not null, industry text, sector text,
 source text not null, as_of date not null, received timestamptz not null,
 primary key (isin,exchange), unique(exchange,symbol), unique(exchange,code),
 check(exchange <> 'BSE' or code ~ '^[0-9]{6}$' and code is not null)
);
create table marketprism_coverage.instruments (
 isin text not null, exchange text not null check(exchange in ('NSE','BSE')),
 instrument_key text unique not null, exchange_token text not null, trading_symbol text not null,
 as_of date not null, received timestamptz not null, primary key(isin,exchange)
);
create table marketprism_coverage.tags (
 isin text primary key, sector text, industry text, market_cap text, indices text[],
 liquidity text, source text not null, as_of date not null, received timestamptz not null
);
create table marketprism_coverage.daily (
 isin text not null, exchange text not null, day date not null, symbol text not null,
 prices jsonb not null, received timestamptz not null,
 primary key(isin,exchange,day)
);
-- Historical records survive security master replacement and renaming.
do $$
declare t text;
begin
 foreach t in array array['listings','tags','daily','instruments'] loop
  execute format('alter table marketprism_coverage.%I enable row level security',t);
  execute format('revoke all on marketprism_coverage.%I from public',t);
  execute format('create policy archive_read on marketprism_coverage.%I for select to marketprism_api using (true)',t);
 end loop;
end $$;
grant usage on schema marketprism_coverage to marketprism_api;
grant select on all tables in schema marketprism_coverage to marketprism_api;
