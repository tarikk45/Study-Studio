const DAYS = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"];
const $ = s => document.querySelector(s);
const uid = () => Math.random().toString(36).slice(2, 9);
const pad = n => String(n).padStart(2, "0");
const LK = "daily-state";
let S = { tasks: [], plan: [], cfg: { w: 25, s: 5, l: 15, i: 4 }, done: 0 };
let signedIn = false, saveTimer = null;

/* ---------- storage + Google sign-in (server does OAuth) ---------- */
function save() {
  try { localStorage.setItem(LK, JSON.stringify(S)); } catch (e) {}
  if (!signedIn) return;
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => {
    fetch("/api/state", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(S) }).catch(() => {});
  }, 400);
}

async function init() {
  try { const l = JSON.parse(localStorage.getItem(LK)); if (l) S = Object.assign(S, l); } catch (e) {}
  render(); applyCfg();
  try {
    const { user } = await (await fetch("/api/me")).json();
    if (!user) return;
    signedIn = true;
    const box = $("#user"); box.innerHTML = "";
    if (user.picture) { const im = document.createElement("img"); im.src = user.picture; im.referrerPolicy = "no-referrer"; box.append(im); }
    const nm = document.createElement("span"); nm.textContent = user.name; box.append(nm);
    const out = document.createElement("a"); out.href = "/logout"; out.textContent = "Sign out"; box.append(out);
    const { state } = await (await fetch("/api/state")).json();
    if (state) S = Object.assign(S, state); else save();
    render(); applyCfg();
  } catch (e) {}
}

/* ---------- tabs ---------- */
document.querySelectorAll("nav button").forEach(b => b.onclick = () => {
  document.querySelectorAll("nav button").forEach(x => x.classList.toggle("on", x === b));
  document.querySelectorAll("section").forEach(s => s.classList.toggle("on", s.id === b.dataset.t));
});

/* ---------- planner ---------- */
function addMin(t, m) { const [h, mm] = t.split(":").map(Number); const x = (h * 60 + mm + m) % 1440; return pad(Math.floor(x / 60)) + ":" + pad(x % 60); }
function el(tag, cls, txt) { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; }

$("#addTask").onclick = () => {
  const name = $("#tn").value.trim(); if (!name) return;
  S.tasks.push({ id: uid(), name, cat: $("#tc").value.trim(), dur: +$("#td").value || 30 });
  $("#tn").value = ""; $("#tc").value = ""; save(); render();
};

function render() {
  const bank = $("#bank"); bank.innerHTML = "";
  if (!S.tasks.length) bank.append(el("div", "small", "No tasks yet. Add one above, then place it on a day."));
  const today = (new Date().getDay() + 6) % 7;
  S.tasks.forEach(t => {
    const box = el("div", "t");
    const top = el("div"); top.append(el("b", null, t.name));
    if (t.cat) top.append(el("span", "tag", t.cat));
    box.append(top, el("div", "small", "≈ " + t.dur + " min"));
    const row = el("div", "row"); row.style.marginTop = "6px";
    const open = el("button", "btn ghost", "Add to day"); open.style.padding = "4px 10px";
    const del = el("button", "btn ghost", "Delete"); del.style.padding = "4px 10px";
    row.append(open, del); box.append(row);
    const a = el("div", "assign");
    const ds = document.createElement("select");
    DAYS.forEach((d, i) => ds.add(new Option(d, i))); ds.value = today;
    const st = document.createElement("input"); st.type = "time"; st.value = "09:00";
    const en = document.createElement("input"); en.type = "time"; en.value = addMin("09:00", t.dur);
    st.onchange = () => { en.value = addMin(st.value, t.dur); };
    const ok = el("button", "btn", "Place"); ok.style.padding = "6px 12px";
    ok.onclick = () => {
      if (!st.value || !en.value) { alert("Please choose a start and end time."); return; }
      S.plan.push({ id: uid(), tid: t.id, day: +ds.value, start: st.value, end: en.value, done: false });
      save(); render();
    };
    a.append(ds, st, el("span", "small", "–"), en, ok); box.append(a);
    open.onclick = () => a.classList.toggle("open");
    del.onclick = () => { S.tasks = S.tasks.filter(x => x.id !== t.id); S.plan = S.plan.filter(p => p.tid !== t.id); save(); render(); };
    bank.append(box);
  });
  const wk = $("#week"); wk.innerHTML = "";
  DAYS.forEach((d, i) => {
    const col = el("div", "day" + (i === today ? " today" : "")); col.append(el("h3", null, d));
    S.plan.filter(p => p.day === i).sort((a, b) => a.start.localeCompare(b.start)).forEach(p => {
      const t = S.tasks.find(x => x.id === p.tid); if (!t) return;
      const it = el("div", "item" + (p.done ? " done" : ""));
      const cb = document.createElement("input"); cb.type = "checkbox"; cb.checked = p.done;
      cb.onchange = () => { p.done = cb.checked; save(); render(); };
      const x = el("button", "x", "✕"); x.onclick = () => { S.plan = S.plan.filter(q => q.id !== p.id); save(); render(); };
      it.append(x, cb, el("span", null, t.name));
      it.append(el("div", "h", p.start + " – " + p.end + (t.cat ? " · " + t.cat : "")));
      col.append(it);
    });
    wk.append(col);
  });
}

/* ---------- pomodoro ---------- */
let mode = "work", left = 25 * 60, total = 25 * 60, timer = null, endAt = 0;
const C = 2 * Math.PI * 108;
const dur = m => (m === "work" ? S.cfg.w : m === "short" ? S.cfg.s : S.cfg.l) * 60;
function applyCfg() {
  $("#sw").value = S.cfg.w; $("#ss").value = S.cfg.s; $("#sl").value = S.cfg.l; $("#si").value = S.cfg.i;
  $("#cnt").textContent = "Focus sessions completed: " + S.done;
  if (!timer) setMode(mode);
}
["sw", "ss", "sl", "si"].forEach(id => $("#" + id).onchange = () => {
  S.cfg = { w: +$("#sw").value || 25, s: +$("#ss").value || 5, l: +$("#sl").value || 15, i: Math.max(0, +$("#si").value || 0) };
  save(); if (!timer) setMode(mode);
});
function setMode(m) {
  mode = m; total = left = dur(m);
  document.querySelectorAll("#modes span").forEach(s => s.classList.toggle("on", s.dataset.m === m));
  draw();
}
document.querySelectorAll("#modes span").forEach(s => s.onclick = () => { stop(); setMode(s.dataset.m); });
function draw() {
  const m = Math.floor(left / 60), s = left % 60;
  $("#tm").textContent = pad(m) + ":" + pad(s);
  $("#arc").setAttribute("stroke-dashoffset", C * (1 - left / total));
  document.title = (timer ? pad(m) + ":" + pad(s) + " · " : "") + "Daily";
}
function stop() { clearInterval(timer); timer = null; $("#go").textContent = "Start"; draw(); }
function beep() {
  try {
    const a = new (window.AudioContext || window.webkitAudioContext)();
    [0, .25, .5].forEach(d => { const o = a.createOscillator(), g = a.createGain(); o.frequency.value = 660; g.gain.value = .12; o.connect(g); g.connect(a.destination); o.start(a.currentTime + d); o.stop(a.currentTime + d + .15); });
  } catch (e) {}
}
function next() {
  if (mode === "work") {
    S.done++; save(); $("#cnt").textContent = "Focus sessions completed: " + S.done;
    setMode(S.cfg.i > 0 && S.done % S.cfg.i === 0 ? "long" : "short");
  } else setMode("work");
}
$("#go").onclick = () => {
  if (timer) { stop(); return; }
  endAt = Date.now() + left * 1000; $("#go").textContent = "Pause";
  timer = setInterval(() => {
    left = Math.max(0, Math.round((endAt - Date.now()) / 1000)); draw();
    if (left <= 0) { stop(); beep(); next(); }
  }, 250);
};
$("#rs").onclick = () => { stop(); setMode(mode); };
$("#sk").onclick = () => { stop(); next(); };

/* ---------- fun facts ---------- */
const F = ["Honey never spoils; edible honey has been found in ancient Egyptian tombs.","Octopuses have three hearts and blue blood.","Bananas are technically berries, but strawberries are not.","A day on Venus is longer than its year.","Giraffes have the same number of neck bones as humans: seven.","Some animals, like certain squid and jellyfish, make their own light — it's called bioluminescence.","The Eiffel Tower can grow about 15 cm taller in summer heat.","Wombat droppings are cube-shaped.","Relative to its size, the jaw's masseter is one of the strongest muscles in the human body.","Sunlight takes about 8 minutes and 20 seconds to reach Earth.","Ants take hundreds of tiny power naps throughout the day.","Some of the oldest trees on Earth are over 4,800 years old.","Cats can't taste sweetness; the gene for the sweet receptor doesn't work.","A polar bear's skin is black, and its fur is actually transparent.","Istanbul is one of the few major cities in the world that spans two continents.","A small cumulus cloud can weigh as much as a herd of elephants.","The number of possible chess games is greater than the number of atoms in the observable universe.","Butterflies taste with their feet.","The shortest war in history lasted about 38 minutes, between Britain and Zanzibar in 1896.","The Moon moves about 3.8 cm farther from Earth every year.","The human brain uses roughly 20 watts of power — about a dim light bulb.","A coconut is botanically a fruit, a seed and a nut all at once (technically a drupe).","Sea stars have no brain.","Coffee beans are actually seeds of a fruit.","Pandas can spend up to 12 hours a day eating bamboo.","Water is one of the few substances that expands when it freezes, which is why ice floats.","A strawberry is not a true berry; its seeds are on the outside.","Ant colonies can have millions of members and no leader.","Olympus Mons on Mars is the tallest mountain in the solar system — about twice the height of Everest.","Sharks have been around longer than trees."];
let last = -1;
function fact() { let i; do { i = Math.floor(Math.random() * F.length); } while (i === last); last = i; $("#ft").textContent = F[i]; }
$("#nf").onclick = fact; fact();

init();

console.log("trololololololololol")
const num1 = 69
const num2 = 31
console.log(num1 - num2)
