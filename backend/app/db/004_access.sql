alter table marketprism.watchlists force row level security;
alter table marketprism.notification_preferences force row level security;
create policy own_watchlist on marketprism.watchlists
 using(user_id=nullif(current_setting('marketprism.uid',true),'')::uuid)
 with check(user_id=nullif(current_setting('marketprism.uid',true),'')::uuid);
create policy own_preferences on marketprism.notification_preferences
 using(user_id=nullif(current_setting('marketprism.uid',true),'')::uuid)
 with check(user_id=nullif(current_setting('marketprism.uid',true),'')::uuid);
