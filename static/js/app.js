/**
 * AMU Student Management System — Core UI Interactions
 * Includes mobile sidebar, toasts, confirmation modal, theme toggle,
 * and automatic show/hide toggle for all password fields.
 */
document.addEventListener("DOMContentLoaded", () => {
  // 1. Mobile sidebar toggle
  const toggleBtn = document.getElementById("sidebarToggle");
  const backdrop = document.getElementById("sidebarBackdrop");

  if (toggleBtn) {
    toggleBtn.addEventListener("click", () => {
      document.body.classList.toggle("sidebar-open");
    });
  }
  if (backdrop) {
    backdrop.addEventListener("click", () => {
      document.body.classList.remove("sidebar-open");
    });
  }

  // 2. Auto-show Bootstrap toast notifications
  document.querySelectorAll(".toast").forEach((toastEl) => {
    if (window.bootstrap && window.bootstrap.Toast) {
      new window.bootstrap.Toast(toastEl, { delay: 4500 }).show();
    }
  });

  // 3. Reusable confirmation modal for important/destructive actions
  const confirmModalEl = document.getElementById("amuConfirmModal");
  if (confirmModalEl && window.bootstrap && window.bootstrap.Modal) {
    const confirmModal = new window.bootstrap.Modal(confirmModalEl);
    const titleEl = confirmModalEl.querySelector("[data-confirm-title]");
    const bodyEl = confirmModalEl.querySelector("[data-confirm-body]");
    const actionBtn = confirmModalEl.querySelector("[data-confirm-submit]");
    let pendingForm = null;
    let pendingHref = null;

    document.addEventListener("click", (event) => {
      const trigger = event.target.closest("[data-confirm]");
      if (!trigger) return;

      event.preventDefault();
      pendingForm = trigger.closest("form");
      pendingHref = trigger.getAttribute("href");

      if (titleEl) {
        titleEl.textContent = trigger.getAttribute("data-confirm-title") || "Confirm Action";
      }
      if (bodyEl) {
        bodyEl.textContent =
          trigger.getAttribute("data-confirm") || "Are you sure you want to continue?";
      }
      if (actionBtn) {
        const label = trigger.getAttribute("data-confirm-button") || "Confirm";
        const style = trigger.getAttribute("data-confirm-style") || "danger";
        actionBtn.textContent = label;
        actionBtn.className = `btn btn-${style}`;
      }
      confirmModal.show();
    });

    if (actionBtn) {
      actionBtn.addEventListener("click", () => {
        confirmModal.hide();
        if (pendingForm) {
          pendingForm.submit();
        } else if (pendingHref) {
          window.location.href = pendingHref;
        }
      });
    }
  }

  // 4. Light / Dark theme toggle (persisted in localStorage)
  const themeBtns = document.querySelectorAll("[data-theme-toggle]");
  const syncThemeIcons = (theme) => {
    themeBtns.forEach((btn) => {
      const icon = btn.querySelector("i");
      const label = btn.querySelector("[data-theme-label]");
      if (icon) {
        icon.className = theme === "dark" ? "bi bi-sun-fill text-warning" : "bi bi-moon-stars-fill";
      }
      if (label) {
        label.textContent = theme === "dark" ? "Light" : "Dark";
      }
      btn.setAttribute(
        "aria-label",
        theme === "dark" ? "Switch to light mode" : "Switch to dark mode"
      );
      btn.setAttribute("title", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
    });
  };
  syncThemeIcons(document.documentElement.getAttribute("data-bs-theme") || "light");

  themeBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-bs-theme") || "light";
      const next = current === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-bs-theme", next);
      try {
        localStorage.setItem("amu-theme", next);
      } catch (e) {
        // Ignore storage errors in restricted browsing modes
      }
      syncThemeIcons(next);
    });
  });

  // 5. Auto-enhance every password field with an accessible show/hide toggle
  document.querySelectorAll('input[type="password"]').forEach((input) => {
    if (input.dataset.pwToggleInit === "1") return;
    if (input.closest(".input-group")) return;
    input.dataset.pwToggleInit = "1";

    const group = document.createElement("div");
    group.className = "input-group amu-pw-group";
    input.parentNode.insertBefore(group, input);
    group.appendChild(input);

    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "btn btn-outline-secondary amu-pw-toggle";
    toggle.setAttribute("aria-label", "Show password");
    toggle.setAttribute("aria-pressed", "false");
    toggle.title = "Show password";
    toggle.innerHTML = '<i class="bi bi-eye" aria-hidden="true"></i>';

    toggle.addEventListener("click", () => {
      const revealing = input.type === "password";
      input.type = revealing ? "text" : "password";
      toggle.setAttribute("aria-label", revealing ? "Hide password" : "Show password");
      toggle.setAttribute("aria-pressed", revealing ? "true" : "false");
      toggle.title = revealing ? "Hide password" : "Show password";
      const icon = toggle.querySelector("i");
      if (icon) {
        icon.className = revealing ? "bi bi-eye-slash" : "bi bi-eye";
      }
    });

    group.appendChild(toggle);
  });
});

/**
 * Helper: read CSRF token cookie for safe Fetch API POST/PUT/DELETE calls.
 */
function getCookie(name) {
  const value = `; ${document.cookie}`;
  const parts = value.split(`; ${name}=`);
  if (parts.length === 2) {
    return decodeURIComponent(parts.pop().split(";").shift());
  }
  return "";
}
