create table marketprism.worker_runs(
 slot bigint primary key,
 finished_at timestamptz not null default clock_timestamp(),
 summary jsonb not null
);
create table marketprism.demo_indicators(
 isin text not null,exchange text not null,source_timestamp timestamptz not null,
 model_version text not null,values_json jsonb not null,
 primary key(isin,exchange,source_timestamp,model_version),
 foreign key(isin,exchange) references marketprism.exchange_listings
);
