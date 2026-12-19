import {
  apiRequest,
  clearSession,
  getToken,
  getUser,
  saveSession,
} from "./api.js";
import { renderStorefront } from "./storefront.js";
import { renderCartCheckout } from "./cart_checkout.js";
import { renderOrdersView } from "./orders_view.js";
import { renderAdminPanel } from "./admin_panel.js";

const THEME_KEY = "pulsecart_v2_theme";
let activeTab = "storefront";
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
const cartCountBadge = document.getElementById("cartCountBadge");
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

export async function refreshCartBadge() {
  if (!getToken()) {
    cartCountBadge.textContent = "(0)";
    return;
  }
  try {
    const quote = await apiRequest("/api/cart");
    const count = (quote.items || []).reduce(
      (sum, item) => sum + Number(item.quantity || 0),
      0
    );
    cartCountBadge.textContent = `(${count})`;
  } catch {
    cartCountBadge.textContent = "(0)";
  }
}

export function openAuthModal(mode = "login") {
  authMode = mode;
  const isRegister = mode === "register";
  authModalTitle.textContent = isRegister ? "Create Account" : "Sign In";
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

  if (tab === "storefront") {
    await renderStorefront(viewRoot, { showToast, refreshCartBadge, openAuthModal });
  } else if (tab === "cart") {
    await renderCartCheckout(viewRoot, {
      showToast,
      refreshCartBadge,
      openAuthModal,
      navigateTo,
    });
  } else if (tab === "orders") {
    await renderOrdersView(viewRoot, { showToast, openAuthModal });
  } else if (tab === "admin") {
    await renderAdminPanel(viewRoot, { showToast, openAuthModal });
  }
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => navigateTo(btn.dataset.tab));
});

authActionBtn.addEventListener("click", () => {
  if (getToken()) {
    clearSession();
    syncUserUI();
    refreshCartBadge();
    showToast("Signed out.");
    navigateTo(activeTab);
  } else {
    openAuthModal("login");
  }
});

document.getElementById("closeAuthModalBtn").addEventListener("click", closeAuthModal);
document.getElementById("switchLoginBtn").addEventListener("click", () => openAuthModal("login"));
document.getElementById("switchRegisterBtn").addEventListener("click", () => openAuthModal("register"));

document.getElementById("demoCustomerBtn").addEventListener("click", () => {
  openAuthModal("login");
  authUsername.value = "customer";
  authPassword.value = "CustomerPassword123!";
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
    await refreshCartBadge();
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
refreshCartBadge();
navigateTo("storefront");
