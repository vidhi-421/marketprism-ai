-- Optional extension after 009_notifications.sql and runtime_roles.sql.
-- Only the profile fields required by the mock preferences API.
revoke all on marketprism.notification_profiles, marketprism.notification_receipts from public;
grant select (user_id,consent,language,categories,preferred_time_ist,quiet_start_ist,quiet_end_ist,daily_cap,spend_limit_inr),
 insert (user_id,consent,language,categories,preferred_time_ist,quiet_start_ist,quiet_end_ist,daily_cap,spend_limit_inr,updated_at),
 update (consent,language,categories,preferred_time_ist,quiet_start_ist,quiet_end_ist,daily_cap,spend_limit_inr,updated_at)
 on marketprism.notification_profiles to marketprism_api;
