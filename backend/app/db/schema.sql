begin;
create schema marketprism;
set local search_path = marketprism;
create table securities(isin text primary key check(isin ~ '^[A-Z]{2}[A-Z0-9]{9}[0-9]$'), name text not null, sector text, cap_class text, status text);
create table exchange_listings(isin text references securities, exchange text check(exchange in ('NSE','BSE')), symbol text not null, primary key(isin,exchange),unique(exchange,symbol));
create table price_bars(
 isin text, exchange text, timeframe text, event_time timestamptz, source text, received_time timestamptz not null,
 adjusted boolean not null, open numeric not null, high numeric not null, low numeric not null, close numeric not null, volume bigint not null check(volume>=0),
 primary key(isin,exchange,timeframe,event_time,source,adjusted), foreign key(isin,exchange) references exchange_listings,
 check(low>0 and open between low and high and close between low and high));
create table evidence(id bigint generated always as identity primary key, isin text references securities, source_url text, publisher text, published_at timestamptz, fact_text text, evidence_type text, hash text unique not null);
create table fundamentals(isin text references securities, period date, metric text, value numeric, unit text, document bigint references evidence, filing_time timestamptz, primary key(isin,period,metric,document));
create table feature_snapshots(id bigint generated always as identity primary key, isin text not null, exchange text not null, as_of timestamptz not null, features jsonb not null, foreign key(isin,exchange) references exchange_listings);
create table forecasts(id bigint generated always as identity primary key, snapshot bigint references feature_snapshots, horizon text not null, generated_at timestamptz default now(), model_version text not null, current_price numeric, point numeric, lower_price numeric, upper_price numeric, probability_up numeric check(probability_up between 0 and 1), risk text, status text not null, reason text);
create table forecast_outcomes(forecast_id bigint references forecasts,evaluation_time timestamptz,actual_price numeric,direction_correct boolean,absolute_error numeric,interval_hit boolean,primary key(forecast_id,evaluation_time));
create table watchlists(user_id uuid,isin text references securities,primary key(user_id,isin));
create table notification_preferences(user_id uuid primary key, consent boolean not null default false, settings jsonb);
alter table watchlists enable row level security;
alter table notification_preferences enable row level security;
create table automation_jobs(idempotency_key text primary key,status text not null,attempts integer default 0);
create table audit_events(id bigint generated always as identity primary key,request_id uuid,event_time timestamptz default now(),details jsonb);
create function deny_change() returns trigger language plpgsql as $$
begin raise exception 'Append only'; end; $$;
create trigger immutable before update or delete or truncate on forecasts for each statement execute function deny_change();
create trigger immutable before update or delete or truncate on forecast_outcomes for each statement execute function deny_change();
create trigger immutable before update or delete or truncate on audit_events for each statement execute function deny_change();
commit;
