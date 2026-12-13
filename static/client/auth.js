import { $, apiFetch, el, setCsrfToken } from "./api.js";

export function initAuth({ onAuthenticated, onSignedOut }) {
  let mode = "login";
  const tabs = document.querySelectorAll("[data-auth-mode]");
  const form = $("#authForm");
  const usernameInput = $("#authUsername");
  const passwordInput = $("#authPassword");
  const submitBtn = $("#authSubmitBtn");
  const hint = $("#authHint");
  const errorBox = $("#authError");
  const userArea = $("#userArea");

  function showError(msg) {
    if (!msg) {
      errorBox.classList.add("hidden");
      errorBox.textContent = "";
    } else {
      errorBox.textContent = msg;
      errorBox.classList.remove("hidden");
    }
  }

  function setMode(nextMode) {
    mode = nextMode;
    tabs.forEach((b) => b.classList.toggle("on", b.dataset.authMode === mode));
    submitBtn.textContent = mode === "login" ? "Sign In" : "Create Account";
    passwordInput.autocomplete = mode === "login" ? "current-password" : "new-password";
    hint.textContent =
      mode === "login"
        ? "Sign in to sync your weekly plan and join Pomodoro study rooms."
        : "Choose a username (3–24 chars) and password (8+ chars with letters and numbers).";
    showError("");
  }

  tabs.forEach((btn) => {
    btn.addEventListener("click", () => setMode(btn.dataset.authMode));
  });

  function renderUserHeader(user) {
    userArea.textContent = "";
    if (!user) return;
    userArea.append(el("span", "user-badge", `@${user.username}`));
    const outBtn = el("button", "btn ghost sm", "Sign Out");
    outBtn.type = "button";
    outBtn.addEventListener("click", async () => {
      try {
        await apiFetch("/api/auth/logout", { method: "POST" });
      } catch (_) {}
      setCsrfToken("");
      renderUserHeader(null);
      onSignedOut();
    });
    userArea.append(outBtn);
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    showError("");
    submitBtn.disabled = true;
    try {
      const endpoint = mode === "login" ? "/api/auth/login" : "/api/auth/register";
      const data = await apiFetch(endpoint, {
        method: "POST",
        body: JSON.stringify({
          username: usernameInput.value.trim(),
          password: passwordInput.value,
        }),
      });
      setCsrfToken(data.csrf_token);
      passwordInput.value = "";
      renderUserHeader(data.user);
      onAuthenticated(data.user);
    } catch (err) {
      showError(err.message);
    } finally {
      submitBtn.disabled = false;
    }
  });

  async function restoreSession() {
    try {
      const data = await apiFetch("/api/auth/me");
      if (data && data.user) {
        if (data.csrf_token) setCsrfToken(data.csrf_token);
        renderUserHeader(data.user);
        onAuthenticated(data.user);
        return;
      }
    } catch (_) {}
    renderUserHeader(null);
    onSignedOut();
  }

  return { restoreSession };
}
