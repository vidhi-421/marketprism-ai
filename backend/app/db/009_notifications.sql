-- Phase 3 additive multi-user notification preferences and delivery receipts.
-- Preserves existing marketprism.notification_preferences and delivery_events.
-- Live external delivery remains disabled by default (spend_limit_inr = 0).

create table if not exists marketprism.notification_profiles(
  user_id uuid primary key,
  phone_e164 text check(phone_e164 is null or phone_e164 ~ '^\+[1-9][0-9]{7,14}$'),
  phone_verified boolean not null default false,
  consent boolean not null default false,
  language text not null default 'english' check(language in ('english','hinglish')),
  categories jsonb not null default '[]'::jsonb,
  preferred_time_ist text not null default '09:00',
  quiet_start_ist text not null default '22:00',
  quiet_end_ist text not null default '07:00',
  daily_cap integer not null default 5 check(daily_cap between 0 and 20),
  spend_limit_inr numeric not null default 0 check(spend_limit_inr = 0),
  updated_at timestamptz not null default now()
);

alter table marketprism.notification_profiles enable row level security;
alter table marketprism.notification_profiles force row level security;

create policy own_notification_profile on marketprism.notification_profiles
  using (user_id = nullif(current_setting('marketprism.uid', true), '')::uuid)
  with check (user_id = nullif(current_setting('marketprism.uid', true), '')::uuid);

create table if not exists marketprism.notification_receipts(
  user_id uuid not null,
  event_id text not null,
  template text not null,
  language text not null check(language in ('english','hinglish')),
  status text not null check(status in ('mock_sent','dry_run','blocked','deferred','duplicate','failed')),
  cost_inr numeric not null default 0 check(cost_inr = 0),
  live_delivered boolean not null default false check(live_delivered = false),
  receipt_id text,
  created_at timestamptz not null default now(),
  primary key(user_id, event_id)
);

alter table marketprism.notification_receipts enable row level security;
alter table marketprism.notification_receipts force row level security;

create policy own_notification_receipt on marketprism.notification_receipts
  using (user_id = nullif(current_setting('marketprism.uid', true), '')::uuid)
  with check (user_id = nullif(current_setting('marketprism.uid', true), '')::uuid);

create trigger immutable_receipts
  before update or delete or truncate on marketprism.notification_receipts
  for each statement execute function marketprism.deny_change();
