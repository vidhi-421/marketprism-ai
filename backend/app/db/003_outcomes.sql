alter table marketprism.demo_results
 add column direction_correct boolean,
 add column absolute_error numeric,
 add column percentage_error numeric,
 add column interval_hit boolean;
create function marketprism.score_result() returns trigger language plpgsql as $$
declare
 model jsonb;
 point numeric;
 initial numeric;
begin
 select payload into strict model from marketprism.demo_predictions where id=new.prediction_id and decision='issued';
 point := (model#>>'{base,price}')::numeric;
 initial := (model->>'current_price')::numeric;
 new.direction_correct := sign(point-initial)=sign(new.actual-initial);
 new.absolute_error := abs(point-new.actual);
 new.percentage_error := 100*new.absolute_error/new.actual;
 new.interval_hit := new.actual between (model#>>'{forecast_range,0}')::numeric and (model#>>'{forecast_range,1}')::numeric;
 return new;
end; $$;
create trigger score before insert on marketprism.demo_results for each row execute function marketprism.score_result();
