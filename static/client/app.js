import { $ } from "./api.js";
import { initAuth } from "./auth.js";
import { initFacts } from "./facts.js";
import { initPlanner } from "./planner.js";
import { initRooms } from "./room.js";

const authView = $("#authView");
const appShell = $("#appShell");

// Primary tab navigation
document.querySelectorAll(".main-nav button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".main-nav button").forEach((b) => b.classList.toggle("on", b === btn));
    document.querySelectorAll("main .panel").forEach((sec) => sec.classList.toggle("on", sec.id === btn.dataset.t));
  });
});

const planner = initPlanner();
const rooms = initRooms();
initFacts();

const auth = initAuth({
  onAuthenticated(user) {
    authView.classList.add("hidden");
    appShell.classList.remove("hidden");
    planner.load();
    rooms.setUser(user);
  },
  onSignedOut() {
    appShell.classList.add("hidden");
    authView.classList.remove("hidden");
    planner.clear();
    rooms.setUser(null);
  },
});

auth.restoreSession();
