import { $, apiFetch, el } from "./api.js";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const pad = (n) => String(n).padStart(2, "0");

function uid() {
  if (window.crypto && crypto.randomUUID) {
    return crypto.randomUUID().replace(/-/g, "").slice(0, 12);
  }
  return Math.random().toString(36).slice(2, 11);
}

function addMin(t, m) {
  const [h, mm] = t.split(":").map(Number);
  const x = (h * 60 + mm + m) % 1440;
  return pad(Math.floor(x / 60)) + ":" + pad(x % 60);
}

export function initPlanner() {
  let state = { tasks: [], plan: [], cfg: { w: 25, s: 5, l: 15, i: 4 }, done: 0 };
  let saveTimer = null;

  function scheduleSave() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      apiFetch("/api/planner/state", {
        method: "PUT",
        body: JSON.stringify(state),
      }).catch(() => {});
    }, 350);
  }

  function render() {
    const bank = $("#bank");
    bank.textContent = "";
    if (!state.tasks.length) {
      bank.append(el("div", "small", "No tasks yet. Add one above, then place it on a day."));
    }

    const today = (new Date().getDay() + 6) % 7;

    state.tasks.forEach((t) => {
      const box = el("div", "t");
      const top = el("div");
      top.append(el("b", null, t.name));
      if (t.cat) top.append(el("span", "tag", t.cat));
      box.append(top, el("div", "small", "≈ " + t.dur + " min"));

      const row = el("div", "row mt-6");
      const open = el("button", "btn ghost sm", "Add to day");
      open.type = "button";
      const del = el("button", "btn ghost sm", "Delete");
      del.type = "button";
      row.append(open, del);
      box.append(row);

      const assign = el("div", "assign");
      const ds = document.createElement("select");
      DAYS.forEach((d, i) => ds.add(new Option(d, String(i))));
      ds.value = String(today);

      const st = document.createElement("input");
      st.type = "time";
      st.value = "09:00";

      const en = document.createElement("input");
      en.type = "time";
      en.value = addMin("09:00", t.dur);

      st.addEventListener("change", () => {
        if (st.value) en.value = addMin(st.value, t.dur);
      });

      const ok = el("button", "btn sm", "Place");
      ok.type = "button";
      ok.addEventListener("click", () => {
        if (!st.value || !en.value) return;
        state.plan.push({
          id: uid(),
          tid: t.id,
          day: Number(ds.value),
          start: st.value,
          end: en.value,
          done: false,
        });
        scheduleSave();
        render();
      });

      assign.append(ds, st, el("span", "small", "–"), en, ok);
      box.append(assign);

      open.addEventListener("click", () => assign.classList.toggle("open"));
      del.addEventListener("click", () => {
        state.tasks = state.tasks.filter((x) => x.id !== t.id);
        state.plan = state.plan.filter((p) => p.tid !== t.id);
        scheduleSave();
        render();
      });

      bank.append(box);
    });

    const wk = $("#week");
    wk.textContent = "";
    DAYS.forEach((d, i) => {
      const col = el("div", "day" + (i === today ? " today" : ""));
      col.append(el("h3", null, d));

      state.plan
        .filter((p) => p.day === i)
        .sort((a, b) => a.start.localeCompare(b.start))
        .forEach((p) => {
          const t = state.tasks.find((x) => x.id === p.tid);
          if (!t) return;
          const it = el("div", "item" + (p.done ? " done" : ""));

          const xBtn = el("button", "x", "✕");
          xBtn.type = "button";
          xBtn.addEventListener("click", () => {
            state.plan = state.plan.filter((q) => q.id !== p.id);
            scheduleSave();
            render();
          });

          const cb = document.createElement("input");
          cb.type = "checkbox";
          cb.checked = Boolean(p.done);
          cb.addEventListener("change", () => {
            p.done = cb.checked;
            scheduleSave();
            render();
          });

          it.append(xBtn, cb, el("span", null, t.name));
          it.append(el("div", "h", `${p.start} – ${p.end}${t.cat ? " · " + t.cat : ""}`));
          col.append(it);
        });

      wk.append(col);
    });
  }

  $("#addTask").addEventListener("click", () => {
    const nameInput = $("#tn");
    const catInput = $("#tc");
    const durInput = $("#td");
    const name = nameInput.value.trim();
    if (!name) return;
    const dur = Math.min(480, Math.max(5, Number(durInput.value) || 30));
    state.tasks.push({
      id: uid(),
      name: name.slice(0, 120),
      cat: catInput.value.trim().slice(0, 60),
      dur,
    });
    nameInput.value = "";
    catInput.value = "";
    scheduleSave();
    render();
  });

  async function load() {
    try {
      const remote = await apiFetch("/api/planner/state");
      if (remote) {
        state = {
          tasks: Array.isArray(remote.tasks) ? remote.tasks : [],
          plan: Array.isArray(remote.plan) ? remote.plan : [],
          cfg: remote.cfg || { w: 25, s: 5, l: 15, i: 4 },
          done: Number(remote.done) || 0,
        };
      }
    } catch (_) {
      state = { tasks: [], plan: [], cfg: { w: 25, s: 5, l: 15, i: 4 }, done: 0 };
    }
    render();
  }

  function clear() {
    clearTimeout(saveTimer);
    state = { tasks: [], plan: [], cfg: { w: 25, s: 5, l: 15, i: 4 }, done: 0 };
    render();
  }

  return { load, clear };
}
