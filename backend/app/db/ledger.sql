begin;
create table marketprism.demo_predictions(
 id bigint generated always as identity primary key,
 isin text not null, exchange text not null, horizon text not null,
 source_timestamp timestamptz not null, received_timestamp timestamptz not null,
 recorded_at timestamptz not null default now(), model_version text not null,
 decision text not null, payload jsonb not null,
 unique(isin,exchange,horizon,source_timestamp,model_version,decision),
 foreign key(isin,exchange) references marketprism.exchange_listings);
create table marketprism.demo_results(
 prediction_id bigint primary key references marketprism.demo_predictions,
 observed_at timestamptz not null, actual numeric not null check(actual>0),
 source text not null, recorded_at timestamptz not null default now());
create trigger immutable before update or delete or truncate on marketprism.demo_predictions for each statement execute function marketprism.deny_change();
create trigger immutable before update or delete or truncate on marketprism.demo_results for each statement execute function marketprism.deny_change();
commit;
