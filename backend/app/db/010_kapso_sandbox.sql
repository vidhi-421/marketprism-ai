-- Optional local sandbox only. Apply once as owner after 009 and runtime_roles.
create role marketprism_sandbox nologin nosuperuser nobypassrls;
grant usage on schema marketprism to marketprism_sandbox;
grant select(user_id,consent,phone_e164,phone_verified,language,categories,
    quiet_start_ist,quiet_end_ist,daily_cap), update(consent,updated_at)
    on marketprism.notification_profiles to marketprism_sandbox;
grant select(user_id),update(consent) on marketprism.notification_preferences to marketprism_sandbox;
create unique index kapso_verified_recipient on marketprism.notification_profiles(phone_e164) where phone_verified and phone_e164 is not null;

-- A reservation survives a crash or lost acknowledgement. Never store message text or phones.
create table marketprism.kapso_events(
    user_id uuid not null, event_key text not null, message_key text,
    status text not null check(status in ('reserved','accepted','unknown','failed','sent',
        'delivered','read','received','revoked','cancelled','mock_sent')),
    created_at timestamptz not null default clock_timestamp(),
    primary key(user_id,event_key,status)
);
create index kapso_daily on marketprism.kapso_events(user_id,created_at) where status='reserved';
create unique index kapso_message on marketprism.kapso_events(user_id,message_key) where status='accepted';
alter table marketprism.kapso_events enable row level security;
alter table marketprism.kapso_events force row level security;
revoke all on marketprism.kapso_events from public;
grant select,insert on marketprism.kapso_events to marketprism_sandbox;
create policy own_kapso_events on marketprism.kapso_events to marketprism_sandbox
 using(user_id=nullif(current_setting('marketprism.uid',true),'')::uuid)
 with check(user_id=nullif(current_setting('marketprism.uid',true),'')::uuid);
create trigger immutable_kapso before update or delete or truncate on marketprism.kapso_events
 for each statement execute function marketprism.deny_change();
