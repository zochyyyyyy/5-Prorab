/* Shared helpers for the SIMULATION pages (vanilla JS, no dependencies). */
"use strict";

const SIM = (() => {
  const TZ = "Europe/Bratislava";

  async function api(path, options = {}) {
    const opts = { ...options, headers: { "Content-Type": "application/json", ...(options.headers || {}) } };
    if (opts.body && typeof opts.body !== "string") opts.body = JSON.stringify(opts.body);
    const res = await fetch(path, opts);
    const text = await res.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch { data = text; }
    if (!res.ok) throw new Error((data && data.error) || `HTTP ${res.status}`);
    return data;
  }

  const dtf = new Intl.DateTimeFormat("sk-SK", {
    timeZone: TZ, weekday: "short", day: "numeric", month: "numeric", year: "numeric",
    hour: "2-digit", minute: "2-digit",
  });
  const df = new Intl.DateTimeFormat("sk-SK", {
    timeZone: TZ, weekday: "short", day: "numeric", month: "numeric", year: "numeric",
  });

  function fmt(iso) { return iso ? dtf.format(new Date(iso)) : "—"; }
  function fmtDate(iso) { return iso ? df.format(new Date(iso)) : "—"; }

  function rel(iso, nowIso) {
    if (!iso) return "";
    const diff = new Date(iso) - (nowIso ? new Date(nowIso) : new Date());
    const abs = Math.abs(diff);
    const h = Math.round(abs / 36e5);
    const d = Math.round(abs / 864e5);
    const txt = h < 48 ? `${h} h` : `${d} dní`;
    return diff >= 0 ? `o ${txt}` : `pred ${txt}`;
  }

  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
    ));
  }

  let toastTimer = null;
  function toast(message, kind = "info") {
    let el = document.getElementById("toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "toast";
      document.body.appendChild(el);
    }
    el.className = `toast ${kind === "error" ? "error" : ""}`;
    el.textContent = message;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, kind === "error" ? 6000 : 3500);
  }

  const SYSTEM_LABELS = {
    teams: "Teams", moodle: "Moodle", mais: "MAIS", teacher: "Učiteľ", faculty: "Fakulta", other: "Iné",
  };
  function systemPill(system) {
    return `<span class="pill sys-${esc(system)}">${esc(SYSTEM_LABELS[system] || system)}</span>`;
  }

  return { api, fmt, fmtDate, rel, esc, toast, systemPill, SYSTEM_LABELS };
})();
