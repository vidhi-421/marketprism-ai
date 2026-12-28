-- Optional hosted extension. Run once as owner after runtime_roles.sql.
-- Every row reserves one credit. No message, response, key or user data.
create schema marketprism_budget;
revoke all on schema marketprism_budget from public;
grant usage on schema marketprism_budget to marketprism_api;
create table marketprism_budget.reservations (
    slot smallint primary key check (slot between 1 and 100),
    utc_day date not null default (clock_timestamp() at time zone 'UTC')::date,
    day_slot smallint not null check (day_slot between 1 and 10),
    unique(utc_day,day_slot)
);
alter table marketprism_budget.reservations enable row level security;
alter table marketprism_budget.reservations force row level security;
revoke all on marketprism_budget.reservations from public;
grant select,insert(slot,day_slot) on marketprism_budget.reservations to marketprism_api;
create policy budget_read on marketprism_budget.reservations
    for select to marketprism_api using (true);
create policy budget_charge on marketprism_budget.reservations
    for insert to marketprism_api with check (utc_day=(clock_timestamp() at time zone 'UTC')::date);
create trigger immutable before update or delete or truncate on marketprism_budget.reservations
    for each statement execute function marketprism.deny_change();
