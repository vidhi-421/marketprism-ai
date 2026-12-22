create index worker_runs_latest on marketprism.worker_runs (finished_at desc);
create index replay_bars_source_time on marketprism.price_bars (source,event_time desc)
 where adjusted=false;
create index issued_by_model_horizon on marketprism.demo_predictions (model_version,horizon)
 where decision='issued';
revoke all on schema marketprism from public;
revoke all on all tables in schema marketprism from public;
revoke all on all sequences in schema marketprism from public;
