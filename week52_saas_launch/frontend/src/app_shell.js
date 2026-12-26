import {
  apiRequest,
  clearSession,
  getToken,
  getUser,
  saveSession,
} from "./api.js";
import { renderWorkspace } from "./workspace.js";
import { renderBillingPortal } from "./billing_portal.js";
import { renderAdminDashboard } from "./admin_dashboard.js";

const THEME_KEY = "pulseflow_theme";
let activeTab = "workspace";
let authMode = "login";

const viewRoot = document.getElementById("viewRoot");
const authModal = document.getElementById("authModal");
const authForm = document.getElementById("authForm");
const authUsername = document.getElementById("authUsername");
const authEmail = document.getElementById("authEmail");
const authPassword = document.getElementById("authPassword");
const authModalTitle = document.getElementById("authModalTitle");
const authSubmitBtn = document.getElementById("authSubmitBtn");
const authActionBtn = document.getElementById("authActionBtn");
const userStatusLabel = document.getElementById("userStatusLabel");
const themeToggleBtn = document.getElementById("themeToggleBtn");
const adminTabBtn = document.getElementById("adminTabBtn");

export function showToast(message, type = "info") {
  const host = document.getElementById("toastHost");
  const item = document.createElement("div");
  item.className = `toast ${type}`;
  item.textContent = message;
  host.appendChild(item);
  setTimeout(() => item.remove(), 3500);
}

export function openAuthModal(mode = "login") {
  authMode = mode;
  const isRegister = mode === "register";
  authModalTitle.textContent = isRegister ? "Create Workspace" : "Sign In";
  authSubmitBtn.textContent = isRegister ? "Register" : "Sign In";
  authEmail.classList.toggle("hidden", !isRegister);
  authEmail.required = isRegister;
  authUsername.placeholder = isRegister ? "Username" : "Username or Email";
  authModal.classList.remove("hidden");
}

function closeAuthModal() {
  authModal.classList.add("hidden");
  authForm.reset();
}

function syncUserUI() {
  const user = getUser();
  if (user) {
    userStatusLabel.textContent = `${user.username} (${user.role})`;
    authActionBtn.textContent = "Sign Out";
    adminTabBtn.style.display = user.role === "admin" ? "inline-block" : "none";
  } else {
    userStatusLabel.textContent = "Guest";
    authActionBtn.textContent = "Sign In";
    adminTabBtn.style.display = "inline-block";
  }
}

function applyTheme(theme) {
  const isLight = theme === "light";
  document.body.classList.toggle("theme-light", isLight);
  document.body.classList.toggle("theme-dark", !isLight);
  themeToggleBtn.textContent = isLight ? "Dark Mode" : "Light Mode";
  localStorage.setItem(THEME_KEY, theme);
}

export async function navigateTo(tab) {
  activeTab = tab;
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tab);
  });

  if (tab === "workspace") {
    await renderWorkspace(viewRoot, { showToast, openAuthModal });
  } else if (tab === "billing") {
    await renderBillingPortal(viewRoot, { showToast, openAuthModal });
  } else if (tab === "admin") {
    await renderAdminDashboard(viewRoot, { showToast, openAuthModal });
  }
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => navigateTo(btn.dataset.tab));
});

authActionBtn.addEventListener("click", () => {
  if (getToken()) {
    clearSession();
    syncUserUI();
    showToast("Signed out.");
    navigateTo(activeTab);
  } else {
    openAuthModal("login");
  }
});

document.getElementById("closeAuthModalBtn").addEventListener("click", closeAuthModal);
document.getElementById("switchLoginBtn").addEventListener("click", () => openAuthModal("login"));
document.getElementById("switchRegisterBtn").addEventListener("click", () => openAuthModal("register"));

document.getElementById("demoMemberBtn").addEventListener("click", () => {
  openAuthModal("login");
  authUsername.value = "member";
  authPassword.value = "MemberPassword123!";
});

document.getElementById("demoAdminBtn").addEventListener("click", () => {
  openAuthModal("login");
  authUsername.value = "admin";
  authPassword.value = "AdminPassword123!";
});

authForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const endpoint = authMode === "register" ? "/api/auth/register" : "/api/auth/login";
    const payload =
      authMode === "register"
        ? {
            username: authUsername.value.trim(),
            email: authEmail.value.trim(),
            password: authPassword.value,
          }
        : {
            identifier: authUsername.value.trim(),
            password: authPassword.value,
          };
    const data = await apiRequest(endpoint, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    saveSession(data.token, data.user);
    closeAuthModal();
    syncUserUI();
    showToast(`Welcome, ${data.user.username}.`, "success");
    await navigateTo(activeTab);
  } catch (err) {
    showToast(err.message, "error");
  }
});

themeToggleBtn.addEventListener("click", () => {
  const next = document.body.classList.contains("theme-light") ? "dark" : "light";
  applyTheme(next);
});

applyTheme(localStorage.getItem(THEME_KEY) || "dark");
syncUserUI();
navigateTo("workspace");
