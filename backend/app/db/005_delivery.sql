create table marketprism.delivery_events(
 user_id uuid not null, event_id uuid not null, kind text not null,
 status text not null check(status in ('blocked','dry_run')), cost numeric not null check(cost=0),
 created_at timestamptz not null default now(),primary key(user_id,event_id));
alter table marketprism.delivery_events enable row level security;
alter table marketprism.delivery_events force row level security;
create policy own_delivery on marketprism.delivery_events
 using(user_id=nullif(current_setting('marketprism.uid',true),'')::uuid)
 with check(user_id=nullif(current_setting('marketprism.uid',true),'')::uuid);
create trigger immutable before update or delete or truncate on marketprism.delivery_events for each statement execute function marketprism.deny_change();
