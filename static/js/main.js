/*
 * main.js
 * Shared UI helpers for LifeLink:
 *  - Mobile menu toggle
 *  - Notification bell dropdown & mark-all-read API call
 *  - Dismissible flash messages
 */

document.addEventListener("DOMContentLoaded", () => {
  // Mobile navbar toggle
  const menuBtn = document.getElementById("menuToggle");
  const mobileMenu = document.getElementById("mobileMenu");
  if (menuBtn && mobileMenu) {
    menuBtn.addEventListener("click", () => {
      mobileMenu.classList.toggle("open");
    });
  }

  // Notification dropdown toggle
  const notifBtn = document.getElementById("notifBtn");
  const notifDropdown = document.getElementById("notifDropdown");
  if (notifBtn && notifDropdown) {
    notifBtn.addEventListener("click", (event) => {
      event.stopPropagation();
      notifDropdown.classList.toggle("open");
    });

    document.addEventListener("click", (event) => {
      if (!notifDropdown.contains(event.target) && event.target !== notifBtn) {
        notifDropdown.classList.remove("open");
      }
    });
  }

  // Mark all notifications as read
  const markReadBtn = document.getElementById("markAllReadBtn");
  if (markReadBtn) {
    markReadBtn.addEventListener("click", async () => {
      try {
        const res = await fetch("/api/notifications/mark-read", { method: "POST" });
        const data = await res.json();
        if (data.ok) {
          const badge = document.getElementById("notifBadge");
          if (badge) badge.remove();
          document.querySelectorAll(".notif-item.unread").forEach((el) => {
            el.classList.remove("unread");
          });
        }
      } catch (err) {
        console.error("Failed to mark notifications read:", err);
      }
    });
  }

  // Dismiss flash messages
  document.querySelectorAll(".flash-close").forEach((btn) => {
    btn.addEventListener("click", () => {
      const flash = btn.closest(".flash");
      if (flash) flash.remove();
    });
  });
});
