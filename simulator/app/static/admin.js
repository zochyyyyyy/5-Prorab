/* Admin control panel for the live demo. */
"use strict";

let STATE = null;
let lastEventId = 0;
let refreshPending = false;
const flashIds = new Set();

const STATUS_LABEL = { new: "neodovzdané", submitted: "odovzdané" };
const REG_LABEL = { open: ["otvorené", "ok"], not_open: ["ešte neotvorené", "info"], closed: ["uzavreté", "bad"] };

function isEditing() {
  const active = document.activeElement;
  const inTables = active && active.closest && active.closest("#assignments, #terms");
  return Boolean(inTables) || document.querySelector("tr[data-dirty='1']") !== null;
}

async function load() {
  STATE = await SIM.api("/admin/api/state");
  const sem = STATE.semester;
  document.getElementById("clock").textContent =
    `čas simulácie: ${SIM.fmt(STATE.now)} · základný pondelok ${STATE.base_monday}` +
    ` (${sem.base_week ?? "?"}. týždeň, ${sem.name}${sem.is_real ? "" : " – posunutý kalendár"})`;
  renderScenarios();
  renderAssignments();
  renderTerms();
  renderEvents(STATE.events);
  refreshPending = false;
}

function renderScenarios() {
  const box = document.getElementById("scenarios");
  if (box.childElementCount) return;
  for (const sc of STATE.scenarios) {
    const btn = document.createElement("button");
    btn.className = "scenario";
    btn.innerHTML = `<strong>${SIM.esc(sc.title)}</strong><span>${SIM.esc(sc.description)}</span>`;
    btn.addEventListener("click", () => runScenario(sc.name, btn));
    box.appendChild(btn);
  }
}

async function runScenario(name, btn) {
  btn.disabled = true;
  try {
    const res = await SIM.api(`/admin/api/scenarios/${encodeURIComponent(name)}`, { method: "POST" });
    if (res.assignment) flashIds.add(`a${res.assignment.id}`);
    if (res.exam_term) flashIds.add(`t${res.exam_term.id}`);
    SIM.toast(res.applied ? `✔ ${res.message}` : res.message, res.applied ? "info" : "error");
    await load();
  } catch (e) {
    SIM.toast(e.message, "error");
  } finally {
    btn.disabled = false;
  }
}

function renderAssignments() {
  const tbody = document.querySelector("#assignments tbody");
  tbody.innerHTML = STATE.assignments.map((a) => {
    const flash = flashIds.has(`a${a.id}`) ? " flash" : "";
    const unpublished = a.published ? "" : ' <span class="pill warn">nie je v Moodle</span>';
    const overdue = a.status === "new" && a.grade === null && new Date(a.due) < new Date(STATE.now);
    return `<tr data-id="${a.id}" class="${a.published ? "" : "dim"}${flash}">
      <td><span class="pill info">${SIM.esc(a.course_code)}</span></td>
      <td><input class="name" data-f="name" value="${SIM.esc(a.name)}" aria-label="Názov">${unpublished}</td>
      <td><input type="datetime-local" data-f="due" value="${SIM.esc(a.due_local)}" aria-label="Termín">
          <br><small>${SIM.esc(SIM.fmt(a.due))} · ${SIM.esc(SIM.rel(a.due, STATE.now))}${overdue ? " · po termíne" : ""}</small></td>
      <td><select data-f="status" aria-label="Stav">
          ${["new", "submitted"].map((s) => `<option value="${s}" ${s === a.status ? "selected" : ""}>${STATUS_LABEL[s]}</option>`).join("")}
        </select></td>
      <td><input type="number" data-f="grade" min="0" max="${a.max_points}" step="0.5" value="${a.grade ?? ""}" aria-label="Body"> / ${a.max_points}</td>
      <td><button class="btn-primary" data-save="a">Uložiť</button></td>
    </tr>`;
  }).join("");
  flashIds.forEach((id) => id.startsWith("a") && flashIds.delete(id));
}

function renderTerms() {
  const tbody = document.querySelector("#terms tbody");
  tbody.innerHTML = STATE.exam_terms.map((t) => {
    const flash = flashIds.has(`t${t.id}`) ? " flash" : "";
    const [label, cls] = REG_LABEL[t.registration_state] || [t.registration_state, ""];
    const ratio = t.registered / t.capacity;
    const barCls = ratio >= 0.9 ? "bad" : ratio >= 0.7 ? "warn" : "";
    return `<tr data-id="${t.id}" class="${flash}">
      <td><span class="pill info">${SIM.esc(t.course_code)}</span></td>
      <td>${SIM.esc(SIM.fmt(t.date))}<br><small>${SIM.esc(t.room)}</small></td>
      <td>${SIM.esc(t.kind)}</td>
      <td><span class="pill ${cls}">${label}</span><br><small>do ${SIM.esc(SIM.fmt(t.registration_close))}</small></td>
      <td><input type="number" data-f="registered" min="0" value="${t.registered}" aria-label="Prihlásení">
          <div class="bar ${barCls}"><span style="width:${Math.min(100, ratio * 100)}%"></span></div></td>
      <td><input type="number" data-f="capacity" min="1" value="${t.capacity}" aria-label="Kapacita"></td>
      <td><input type="checkbox" data-f="is_registered" ${t.is_registered ? "checked" : ""} aria-label="Jana prihlásená"></td>
      <td><button class="btn-primary" data-save="t">Uložiť</button></td>
    </tr>`;
  }).join("");
  flashIds.forEach((id) => id.startsWith("t") && flashIds.delete(id));
}

function renderEvents(events, newIds = new Set()) {
  const list = document.getElementById("events");
  list.innerHTML = events.map((e) => `<li class="${newIds.has(e.id) ? "new" : ""}">
      <time>#${e.id} · ${SIM.esc(SIM.fmt(e.at))} · ${SIM.esc(e.kind)}</time>${SIM.esc(e.description)}</li>`).join("");
  document.getElementById("event-count").textContent = `(${events.length})`;
  if (events.length) lastEventId = Math.max(lastEventId, ...events.map((e) => e.id));
}

async function saveAssignment(row) {
  const id = row.dataset.id;
  const a = STATE.assignments.find((x) => String(x.id) === id);
  const patch = {};
  const name = row.querySelector("[data-f=name]").value.trim();
  const due = row.querySelector("[data-f=due]").value;
  const status = row.querySelector("[data-f=status]").value;
  const gradeRaw = row.querySelector("[data-f=grade]").value;
  const grade = gradeRaw === "" ? null : Number(gradeRaw);
  if (name && name !== a.name) patch.name = name;
  if (due && due !== a.due_local) patch.due_iso = due;
  if (status !== a.status) patch.status = status;
  if (grade !== a.grade) patch.grade = grade;
  if (!Object.keys(patch).length) { SIM.toast("Žiadna zmena."); row.dataset.dirty = "0"; return; }
  await SIM.api(`/admin/api/assignments/${id}`, { method: "PATCH", body: patch });
  flashIds.add(`a${id}`);
  SIM.toast("Zadanie uložené – zmena je viditeľná cez Moodle API.");
}

async function saveTerm(row) {
  const id = row.dataset.id;
  const patch = {
    registered: Number(row.querySelector("[data-f=registered]").value),
    capacity: Number(row.querySelector("[data-f=capacity]").value),
    is_registered: row.querySelector("[data-f=is_registered]").checked,
  };
  await SIM.api(`/admin/api/exam-terms/${id}`, { method: "PATCH", body: patch });
  flashIds.add(`t${id}`);
  SIM.toast("Termín uložený – zmena je viditeľná cez MAIS API.");
}

document.addEventListener("input", (ev) => {
  const row = ev.target.closest && ev.target.closest("#assignments tr, #terms tr");
  if (row) row.dataset.dirty = "1";
});

document.addEventListener("click", async (ev) => {
  const btn = ev.target.closest && ev.target.closest("[data-save]");
  if (!btn) return;
  const row = btn.closest("tr");
  btn.disabled = true;
  try {
    if (btn.dataset.save === "a") await saveAssignment(row); else await saveTerm(row);
    row.dataset.dirty = "0";
    document.activeElement.blur();
    await load();
  } catch (e) {
    SIM.toast(e.message, "error");
  } finally {
    btn.disabled = false;
  }
});

document.getElementById("reset").addEventListener("click", async (ev) => {
  if (!confirm("Obnoviť pôvodný stav simulátora? Všetky zmeny z dema sa zahodia.")) return;
  ev.target.disabled = true;
  try {
    await SIM.api("/admin/api/reset", { method: "POST" });
    document.querySelectorAll("tr[data-dirty]").forEach((r) => { r.dataset.dirty = "0"; });
    await load();
    SIM.toast("Simulátor obnovený do pôvodného stavu.");
  } catch (e) {
    SIM.toast(e.message, "error");
  } finally {
    ev.target.disabled = false;
  }
});

document.getElementById("mail-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const form = ev.target;
  const data = Object.fromEntries(new FormData(form).entries());
  const btn = form.querySelector("button[type=submit]");
  btn.disabled = true;
  try {
    const msg = await SIM.api("/admin/api/mail", { method: "POST", body: data });
    SIM.toast(`E-mail ${msg.id} doručený do simulovanej schránky.`);
    form.querySelector("[name=subject]").value = "";
    form.querySelector("[name=body]").value = "";
    await load();
  } catch (e) {
    SIM.toast(e.message, "error");
  } finally {
    btn.disabled = false;
  }
});

async function poll() {
  try {
    const fresh = await SIM.api(`/admin/api/events?since_id=${lastEventId}`);
    if (fresh.length) {
      if (isEditing()) {
        refreshPending = true;
        const ids = new Set(fresh.map((e) => e.id));
        renderEvents([...fresh.reverse(), ...STATE.events.filter((e) => !ids.has(e.id))], ids);
      } else {
        await load();
      }
    } else if (refreshPending && !isEditing()) {
      await load();
    }
  } catch (e) {
    /* server restarting – keep polling */
  } finally {
    setTimeout(poll, 2500);
  }
}

load().then(poll).catch((e) => { SIM.toast(`Simulátor nedostupný: ${e.message}`, "error"); setTimeout(poll, 2500); });
