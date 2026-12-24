import { label, setBadge } from "./model.js";

function node(tag, text = "", cls = "") {
  const n = document.createElement(tag);
  n.textContent = text;
  n.className = cls;
  return n;
}

export function WatchlistPanel(body, badge, api, onSelect) {
  let connected = false;
  let items = new Set();
  let busy = false;
  let generation = 0;
  let listeners = new Set();

  function notify() {
    for (const cb of listeners) cb(items, connected);
  }

  function renderDisconnected() {
    setBadge(badge, "UNAVAILABLE", "Private access");
    const box = node(
      "p",
      "Connect with your private bearer token to view and manage your user-isolated watchlist. No watchlist data is saved in browser storage.",
      "state-box",
    );
    body.replaceChildren(box);
  }

  function renderList(statusLabel = "") {
    body.replaceChildren();
    if (statusLabel) body.append(node("p", statusLabel, "caption"));
    if (!items.size) {
      body.append(
        node(
          "p",
          "Your watchlist is empty. Select a listing in Stock Research or the Scanner and choose Save to watchlist.",
          "state-box",
        ),
      );
    } else {
      const list = node("div", "", "watch-list");
      for (const isin of [...items].sort()) {
        const row = node("div", "", "watch-row");
        const meta = node("div");
        meta.append(node("strong", isin));
        const actions = node("div", "", "line");
        const openBtn = node("button", "Open", "btn-ghost");
        openBtn.type = "button";
        openBtn.onclick = () => onSelect(isin);
        const removeBtn = node("button", "Remove", "btn-ghost");
        removeBtn.type = "button";
        removeBtn.disabled = busy;
        removeBtn.onclick = () => toggle(isin);
        actions.append(openBtn, removeBtn);
        row.append(meta, actions);
        list.append(row);
      }
      body.append(list);
    }

    const consentWrap = node("div", "", "watch-consent");
    const checkLabel = document.createElement("label");
    checkLabel.style.display = "inline-flex";
    checkLabel.style.alignItems = "center";
    checkLabel.style.gap = "8px";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.setAttribute("aria-label", "Dry-run notification consent");
    const note = node("span", "Dry-run notification preference only · External messaging and WhatsApp remain inactive.");
    checkLabel.append(checkbox, "Consent for dry-run hook events");
    const saveState = node("small", "");
    saveState.setAttribute("role", "status");
    checkbox.onchange = async () => {
      checkbox.disabled = true;
      saveState.textContent = "Saving preference…";
      try {
        const res = await api("private/notifications", { consent: checkbox.checked }, "PUT");
        saveState.textContent = "Saved · consent=" + String(Boolean(res.consent)) + " (dry-run only)";
      } catch {
        checkbox.checked = !checkbox.checked;
        saveState.textContent = "Unable to update preference (database required).";
      } finally {
        checkbox.disabled = false;
      }
    };
    consentWrap.append(checkLabel, note, saveState);
    body.append(consentWrap);
  }

  async function load() {
    const id = ++generation;
    if (!connected) {
      items = new Set();
      renderDisconnected();
      notify();
      return;
    }
    setBadge(badge, "HISTORICAL", "Loading");
    body.replaceChildren(node("p", "Loading private watchlist…", "state-box"));
    try {
      const data = await api("private/watchlist");
      if (id !== generation) return;
      items = new Set(Array.isArray(data.items) ? data.items : []);
      setBadge(badge, data.data_status || "HISTORICAL");
      renderList(label(data) + " · " + items.size + " saved");
    } catch {
      if (id !== generation) return;
      items = new Set();
      setBadge(badge, "UNAVAILABLE", "Unavailable");
      body.replaceChildren(
        node(
          "p",
          "Watchlist unavailable. Ensure private access and the PostgreSQL watchlist schema are configured.",
          "state-box error",
        ),
      );
    }
    notify();
  }

  async function toggle(isin) {
    if (!connected || !isin || busy) return false;
    busy = true;
    const adding = !items.has(isin);
    try {
      await api(
        "private/watchlist/" + encodeURIComponent(isin),
        undefined,
        adding ? "PUT" : "DELETE",
      );
      if (adding) items.add(isin);
      else items.delete(isin);
      renderList("Updated · " + items.size + " saved");
      notify();
      return true;
    } catch {
      const err = node(
        "p",
        "Could not update watchlist for " + isin + ". Verify database access and ISIN.",
        "state-box error",
      );
      body.prepend(err);
      return false;
    } finally {
      busy = false;
    }
  }

  renderDisconnected();

  return {
    connect(isConnected) {
      connected = Boolean(isConnected);
      load();
    },
    reload: load,
    has: (isin) => items.has(isin),
    toggle,
    subscribe(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
  };
}

