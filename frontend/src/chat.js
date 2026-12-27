import { label, noteText } from "./model.js";

export function questionBody(question, locale, symbol, exchange, horizon, previous, date, mode) {
  const body = { question: question.trim(), locale };
  if (!date && mode === "market") return body;
  return {
    ...body,
    context: {
      symbol: symbol.trim().toUpperCase() || null,
      exchange, horizon, previous: previous || null, as_of: date || null,
    },
  };
}

export function answerLines(data, locale) {
  if (!data?.answer?.trim() || !data.data_status) return ["No verified response available."];
  const header = [
    ...(data.symbols || []), data.horizon, data.intent, data.as_of && "Replay " + data.as_of,
  ].filter(Boolean).join(" · ");
  const facts = data.abstained ? "" : [
    data.confidence != null && Number.isFinite(data.confidence) &&
      "Confidence " + (data.confidence * 100).toFixed(1) + "%",
    Number.isFinite(data.evidence?.uncertainty) &&
      "Directional uncertainty " + (data.evidence.uncertainty * 100).toFixed(1) + "%",
  ].filter(Boolean).join(" · ");
  return [header, data.answer, facts, label(data),
    data.freshness_days != null && "Age at cutoff " + data.freshness_days + " days",
    data.delay_notice, noteText(data, locale), data.disclaimer].filter(Boolean);
}

export function researchChat(api) {
  const field = (id) => /** @type {HTMLInputElement} */ (document.getElementById(id));
  const form = /** @type {HTMLFormElement} */ (document.getElementById("ask"));
  const answer = document.getElementById("answer");
  const retry = field("retryChat");
  const symbol = field("chatSymbol"), exchange = field("chatExchange");
  const horizon = field("chatHorizon"), mode = field("chatMode");
  const question = field("chatQuestion"), language = field("chatLanguage");
  let generation = 0, previous = "", date = "", peer = "";
  function clear(reset = true) {
    generation++;
    if (reset) { previous = ""; peer = ""; }
    retry.hidden = true;
    answer.replaceChildren();
    answer.removeAttribute("aria-busy");
  }
  function reset(item = null) {
    clear();
    symbol.value = item?.symbol || item?.isin || "";
    exchange.value = item?.exchange || "NSE";
    horizon.value = field("horizon").value;
    date = item?.date || "";
    mode.value = "desk";
    mode.disabled = Boolean(date);
    document.getElementById("chatCutoff").textContent = date
      ? "Replay through " + date + " · Archive only"
      : "Choose a listing or enter an exact symbol. Follow-ups reuse this selection.";
  }
  for (const control of [symbol, exchange, mode]) control.oninput = () => clear();
  horizon.oninput = () => clear(false);
  retry.onclick = () => form.requestSubmit();
  document.getElementById("quickPrompts").onclick = (event) => {
    const b = event.target instanceof Element && event.target.closest("button");
    if (!b) return;
    question.value = b.dataset.prompt || "";
    if (b.dataset.locale) language.value = b.dataset.locale;
    mode.value = date ? "desk" : b.dataset.mode || "desk";
    form.requestSubmit();
  };
  form.onsubmit = async (event) => {
    event.preventDefault();
    const body = questionBody(question.value, language.value, symbol.value, exchange.value,
      horizon.value, previous, date, mode.value);
    if (body.context) {
      Object.assign(body.context, { detail: field("advanced").getAttribute("aria-pressed") === "true" ? "advanced" : "beginner", peer: peer || null });
    }
    const id = ++generation;
    answer.textContent = "Checking sources…";
    answer.setAttribute("aria-busy", "true");
    retry.hidden = true;
    try {
      const data = await api(body.context ? "chat/research?preview=true" : "chat/research", body);
      if (id !== generation) return;
      if (body.context && data.symbols?.length >= 1 && data.exchange && data.horizon) {
        symbol.value = data.symbols[0];
        peer = data.symbols[1] || "";
        exchange.value = data.exchange;
        horizon.value = data.horizon;
        previous = data.intent;
      }
      answer.replaceChildren();
      for (const line of answerLines(data, body.locale)) {
        const p = document.createElement("p");
        p.textContent = line;
        answer.append(p);
      }
      if (data.notification_preview?.body && data.notification_preview.sent === false) {
        const details = document.createElement("details");
        const label = document.createElement("summary");
        label.textContent = "Notification preview · delivery disabled";
        details.append(label, document.createTextNode(data.notification_preview.body));
        answer.append(details);
      }
      retry.hidden = Boolean(data?.answer?.trim()) &&
        !["timeout", "archive_unavailable", "provider_unavailable"].includes(data.reason);
    } catch {
      if (id !== generation) return;
      answer.textContent = "Research unavailable. Check your access and try again.";
      retry.hidden = false;
    } finally {
      if (id === generation) answer.removeAttribute("aria-busy");
    }
  };
  return { reset, changeHorizon(h) { clear(false); horizon.value = h; } };
}
