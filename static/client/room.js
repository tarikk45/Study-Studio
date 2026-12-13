import { $, apiFetch, el } from "./api.js";

const CIRCUMFERENCE = 2 * Math.PI * 108;
const pad = (n) => String(n).padStart(2, "0");

function playBeep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [0, 0.25, 0.5].forEach((offset) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.frequency.value = 660;
      gain.gain.value = 0.1;
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + offset);
      osc.stop(ctx.currentTime + offset + 0.15);
    });
  } catch (_) {}
}

function formatTime(unixSeconds) {
  const d = new Date(unixSeconds * 1000);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function initRooms() {
  let currentUser = null;
  let activeRoom = null;
  let ws = null;
  let tickInterval = null;
  let serverOffsetMs = 0;
  let lastBeepEndAt = null;
  let intentionalClose = false;
  let reconnectTimer = null;

  const lobby = $("#roomLobby");
  const activeView = $("#activeRoom");
  const lobbyError = $("#lobbyError");
  const roomError = $("#roomError");
  const myRoomsList = $("#myRoomsList");
  const wsStatusBadge = $("#wsStatusBadge");

  const goBtn = $("#go");
  const rsBtn = $("#rs");
  const skBtn = $("#sk");
  const modeBtns = document.querySelectorAll("#modes .mode-btn");
  const swInput = $("#sw");
  const ssInput = $("#ss");
  const slInput = $("#sl");
  const siInput = $("#si");

  function setError(box, msg) {
    if (!msg) {
      box.classList.add("hidden");
      box.textContent = "";
    } else {
      box.textContent = msg;
      box.classList.remove("hidden");
    }
  }

  function isAdmin() {
    return Boolean(currentUser && activeRoom && activeRoom.admin_id === currentUser.id);
  }

  function updateAdminControls() {
    const admin = isAdmin();
    $("#roleBadge").textContent = admin ? "👑 Room Admin" : "🎧 Study Member";
    $("#adminNotice").textContent = admin
      ? "You control the timer for everyone in this room."
      : "Timer is synchronized and controlled by the room admin.";

    [goBtn, rsBtn, skBtn, swInput, ssInput, slInput, siInput].forEach((ctrl) => {
      ctrl.disabled = !admin;
    });
    modeBtns.forEach((btn) => {
      btn.disabled = !admin;
    });
  }

  function computeRemaining(timer) {
    if (!timer) return 0;
    if (timer.running && timer.end_at) {
      const estServerNow = (Date.now() + serverOffsetMs) / 1000;
      return Math.max(0, Math.round(timer.end_at - estServerNow));
    }
    return Math.max(0, Number(timer.remaining_seconds) || 0);
  }

  function drawTimer() {
    if (!activeRoom || !activeRoom.timer) return;
    const t = activeRoom.timer;
    const left = computeRemaining(t);
    const total = Math.max(1, Number(t.total_seconds) || 1);
    const mins = Math.floor(left / 60);
    const secs = left % 60;

    $("#tm").textContent = `${pad(mins)}:${pad(secs)}`;
    $("#arc").setAttribute("stroke-dashoffset", String(CIRCUMFERENCE * (1 - left / total)));
    goBtn.textContent = t.running ? "Pause" : "Start";
    $("#cnt").textContent = `Focus sessions completed: ${t.sessions_completed}`;

    modeBtns.forEach((btn) => btn.classList.toggle("on", btn.dataset.m === t.mode));
    document.title = t.running ? `${pad(mins)}:${pad(secs)} · Study Studio` : "Study Studio – Plan, Focus Together";

    if (t.running && left === 0 && t.end_at && lastBeepEndAt !== t.end_at) {
      lastBeepEndAt = t.end_at;
      playBeep();
    }
  }

  function applyTimerState(timer) {
    if (!activeRoom || !timer) return;
    if (timer.server_now) {
      serverOffsetMs = timer.server_now * 1000 - Date.now();
    }
    activeRoom.timer = timer;
    swInput.value = String(timer.work_minutes);
    ssInput.value = String(timer.short_minutes);
    slInput.value = String(timer.long_minutes);
    siInput.value = String(timer.long_interval);
    drawTimer();
  }

  function renderMembers(members) {
    const list = $("#memberList");
    list.textContent = "";
    const maxMembers = activeRoom ? activeRoom.max_members : 4;
    $("#roomCapacityBadge").textContent = `${members.length} / ${maxMembers} members`;

    members.forEach((m) => {
      const li = el("li", "member-item");
      const left = el("div", "member-left");
      left.append(el("span", m.online ? "dot online" : "dot"));
      left.append(el("span", null, m.username + (currentUser && m.id === currentUser.id ? " (you)" : "")));
      li.append(left);
      if (m.is_admin) {
        li.append(el("span", "pill", "Admin"));
      }
      list.append(li);
    });
  }

  function appendChatMessage(msg, shouldScroll = true) {
    const container = $("#chatMessages");
    const isMine = Boolean(currentUser && msg.user_id === currentUser.id);
    const bubble = el("div", isMine ? "chat-msg mine" : "chat-msg");
    const meta = el("div", "chat-meta");
    meta.append(el("span", "chat-author", msg.username));
    meta.append(el("span", null, formatTime(msg.created_at)));
    const body = el("div", null, msg.content);
    bubble.append(meta, body);
    container.append(bubble);
    if (shouldScroll) {
      container.scrollTop = container.scrollHeight;
    }
  }

  function renderChatHistory(messages) {
    const container = $("#chatMessages");
    container.textContent = "";
    if (!messages.length) {
      container.append(el("div", "small", "No messages yet. Say hello to your study group!"));
      return;
    }
    messages.forEach((m) => appendChatMessage(m, false));
    container.scrollTop = container.scrollHeight;
  }

  function sendWS(payload) {
    if (!ws || ws.readyState !== WebSocket.OPEN) {
      setError(roomError, "Not connected to room server yet.");
      return;
    }
    ws.send(JSON.stringify(payload));
  }

  function closeSocket() {
    intentionalClose = true;
    clearTimeout(reconnectTimer);
    clearInterval(tickInterval);
    tickInterval = null;
    if (ws) {
      ws.close();
      ws = null;
    }
    document.title = "Study Studio – Plan, Focus Together";
  }

  function connectSocket(code) {
    closeSocket();
    intentionalClose = false;
    wsStatusBadge.textContent = "Connecting…";

    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${proto}//${window.location.host}/ws/rooms/${encodeURIComponent(code)}`;
    ws = new WebSocket(url);

    ws.addEventListener("open", () => {
      wsStatusBadge.textContent = "Live";
      setError(roomError, "");
    });

    ws.addEventListener("message", (event) => {
      let data;
      try {
        data = JSON.parse(event.data);
      } catch (_) {
        return;
      }

      if (data.type === "room_state" && data.room) {
        activeRoom = data.room;
        $("#activeRoomName").textContent = activeRoom.name;
        $("#activeRoomCode").textContent = activeRoom.code;
        updateAdminControls();
        renderMembers(activeRoom.members);
        applyTimerState(activeRoom.timer);
        renderChatHistory(activeRoom.messages);
      } else if (data.type === "timer_update" && data.timer) {
        applyTimerState(data.timer);
      } else if (data.type === "members_update" && Array.isArray(data.members)) {
        if (activeRoom) {
          activeRoom.admin_id = data.admin_id;
          activeRoom.members = data.members;
        }
        updateAdminControls();
        renderMembers(data.members);
      } else if (data.type === "chat_message" && data.message) {
        const container = $("#chatMessages");
        if (container.firstChild && container.firstChild.classList && container.firstChild.classList.contains("small")) {
          container.textContent = "";
        }
        appendChatMessage(data.message, true);
      } else if (data.type === "error") {
        setError(roomError, data.detail || "Action rejected.");
      }
    });

    ws.addEventListener("close", () => {
      wsStatusBadge.textContent = "Disconnected";
      if (!intentionalClose && activeRoom) {
        reconnectTimer = setTimeout(() => {
          if (activeRoom) connectSocket(activeRoom.code);
        }, 2500);
      }
    });

    tickInterval = setInterval(drawTimer, 250);
  }

  function enterRoomView(roomState) {
    activeRoom = roomState;
    setError(lobbyError, "");
    setError(roomError, "");
    lobby.classList.add("hidden");
    activeView.classList.remove("hidden");

    $("#activeRoomName").textContent = roomState.name;
    $("#activeRoomCode").textContent = roomState.code;
    updateAdminControls();
    renderMembers(roomState.members);
    applyTimerState(roomState.timer);
    renderChatHistory(roomState.messages);
    connectSocket(roomState.code);
  }

  function showLobbyView() {
    closeSocket();
    activeRoom = null;
    activeView.classList.add("hidden");
    lobby.classList.remove("hidden");
    loadMyRooms();
  }

  async function loadMyRooms() {
    if (!currentUser) return;
    try {
      const data = await apiFetch("/api/rooms");
      myRoomsList.textContent = "";
      const rooms = data.rooms || [];
      if (!rooms.length) {
        myRoomsList.append(el("div", "small", "You are not in any study room yet. Create one or join with a code."));
        return;
      }
      rooms.forEach((r) => {
        const tile = el("div", "room-tile");
        tile.append(el("div", "room-tile-title", r.name));
        const meta = el("div", "row");
        meta.append(el("span", "pill code-pill", r.code));
        meta.append(el("span", "small", `${r.member_count}/${r.max_members} members`));
        if (r.is_admin) meta.append(el("span", "pill", "Admin"));
        tile.append(meta);

        const openBtn = el("button", "btn sm", "Enter Room");
        openBtn.type = "button";
        openBtn.addEventListener("click", async () => {
          try {
            const roomState = await apiFetch(`/api/rooms/${encodeURIComponent(r.code)}`);
            enterRoomView(roomState);
          } catch (err) {
            setError(lobbyError, err.message);
          }
        });
        tile.append(openBtn);
        myRoomsList.append(tile);
      });
    } catch (err) {
      setError(lobbyError, err.message);
    }
  }

  // Lobby event bindings
  $("#createRoomForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    setError(lobbyError, "");
    const nameInput = $("#createRoomName");
    try {
      const roomState = await apiFetch("/api/rooms", {
        method: "POST",
        body: JSON.stringify({ name: nameInput.value.trim() }),
      });
      nameInput.value = "";
      enterRoomView(roomState);
    } catch (err) {
      setError(lobbyError, err.message);
    }
  });

  $("#joinRoomForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    setError(lobbyError, "");
    const codeInput = $("#joinRoomCode");
    try {
      const roomState = await apiFetch("/api/rooms/join", {
        method: "POST",
        body: JSON.stringify({ code: codeInput.value.trim().toUpperCase() }),
      });
      codeInput.value = "";
      enterRoomView(roomState);
    } catch (err) {
      setError(lobbyError, err.message);
    }
  });

  $("#refreshRoomsBtn").addEventListener("click", loadMyRooms);
  $("#backToLobbyBtn").addEventListener("click", showLobbyView);

  $("#copyCodeBtn").addEventListener("click", async () => {
    if (!activeRoom) return;
    try {
      await navigator.clipboard.writeText(activeRoom.code);
      const btn = $("#copyCodeBtn");
      btn.textContent = "Copied!";
      setTimeout(() => { btn.textContent = "Copy Code"; }, 1400);
    } catch (_) {}
  });

  $("#leaveRoomBtn").addEventListener("click", async () => {
    if (!activeRoom) return;
    const code = activeRoom.code;
    try {
      await apiFetch(`/api/rooms/${encodeURIComponent(code)}/leave`, { method: "POST" });
      showLobbyView();
    } catch (err) {
      setError(roomError, err.message);
    }
  });

  // Pomodoro controls (admin only)
  goBtn.addEventListener("click", () => {
    if (!activeRoom || !isAdmin()) return;
    sendWS({ type: activeRoom.timer.running ? "timer_pause" : "timer_start" });
  });

  rsBtn.addEventListener("click", () => {
    if (!activeRoom || !isAdmin()) return;
    sendWS({ type: "timer_reset" });
  });

  skBtn.addEventListener("click", () => {
    if (!activeRoom || !isAdmin()) return;
    sendWS({ type: "timer_skip" });
  });

  modeBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!activeRoom || !isAdmin()) return;
      sendWS({ type: "timer_mode", mode: btn.dataset.m });
    });
  });

  [swInput, ssInput, slInput, siInput].forEach((inp) => {
    inp.addEventListener("change", () => {
      if (!activeRoom || !isAdmin()) return;
      sendWS({
        type: "timer_config",
        work_minutes: Math.min(180, Math.max(1, Number(swInput.value) || 25)),
        short_minutes: Math.min(60, Math.max(1, Number(ssInput.value) || 5)),
        long_minutes: Math.min(90, Math.max(1, Number(slInput.value) || 15)),
        long_interval: Math.min(12, Math.max(0, Number(siInput.value) || 0)),
      });
    });
  });

  // Chat submit
  $("#chatForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = $("#chatInput");
    const content = input.value.trim();
    if (!content) return;
    sendWS({ type: "chat", content });
    input.value = "";
  });

  function setUser(user) {
    currentUser = user;
    if (user) {
      showLobbyView();
    } else {
      closeSocket();
      activeRoom = null;
      myRoomsList.textContent = "";
    }
  }

  return { setUser };
}
