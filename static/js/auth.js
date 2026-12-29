/*
 * auth.js
 * Handles the split-screen Login / Register form:
 *  - Switching between Login and Register tabs
 *  - Show / Hide password toggles
 *  - Showing role-specific fields (Donor age/weight/blood group vs Volunteer skills)
 *  - Client-side validation matching backend rules (18–65 yrs, >= 45 kg)
 */

document.addEventListener("DOMContentLoaded", () => {
  const loginTab = document.getElementById("tabLogin");
  const registerTab = document.getElementById("tabRegister");
  const loginForm = document.getElementById("loginForm");
  const registerForm = document.getElementById("registerForm");

  function setMode(mode) {
    if (!loginTab || !registerTab || !loginForm || !registerForm) return;
    if (mode === "register") {
      loginTab.classList.remove("active");
      registerTab.classList.add("active");
      loginForm.classList.add("hidden");
      registerForm.classList.remove("hidden");
    } else {
      registerTab.classList.remove("active");
      loginTab.classList.add("active");
      registerForm.classList.add("hidden");
      loginForm.classList.remove("hidden");
    }
  }

  if (loginTab) loginTab.addEventListener("click", () => setMode("login"));
  if (registerTab) registerTab.addEventListener("click", () => setMode("register"));

  // Show / hide password buttons
  document.querySelectorAll(".pw-toggle").forEach((btn) => {
    btn.addEventListener("click", () => {
      const input = document.getElementById(btn.dataset.target);
      if (!input) return;
      const isHidden = input.type === "password";
      input.type = isHidden ? "text" : "password";
      btn.textContent = isHidden ? "Hide" : "Show";
    });
  });

  // Role-specific fields toggle
  const roleRadios = document.querySelectorAll("input[name='role']");
  const donorFields = document.getElementById("donorFields");
  const volunteerFields = document.getElementById("volunteerFields");

  function updateRoleFields() {
    const selected = document.querySelector("input[name='role']:checked");
    const role = selected ? selected.value : "donor";
    if (donorFields) {
      donorFields.classList.toggle("hidden", role !== "donor");
      donorFields.querySelectorAll("input, select").forEach((el) => {
        el.required = role === "donor";
      });
    }
    if (volunteerFields) {
      volunteerFields.classList.toggle("hidden", role !== "volunteer");
    }
  }

  roleRadios.forEach((radio) => radio.addEventListener("change", updateRoleFields));
  updateRoleFields();

  // Client-side eligibility & password match check on Register
  if (registerForm) {
    registerForm.addEventListener("submit", (event) => {
      const pw = document.getElementById("regPassword").value;
      const confirmPw = document.getElementById("regConfirmPassword").value;
      const errBox = document.getElementById("clientError");

      const showError = (msg) => {
        event.preventDefault();
        if (errBox) {
          errBox.textContent = msg;
          errBox.classList.remove("hidden");
          errBox.scrollIntoView({ behavior: "smooth", block: "center" });
        }
      };

      if (errBox) errBox.classList.add("hidden");

      if (pw.length < 6) {
        return showError("Password must be at least 6 characters long.");
      }
      if (pw !== confirmPw) {
        return showError("Passwords do not match.");
      }

      const role = document.querySelector("input[name='role']:checked")?.value;
      if (role === "donor") {
        const age = Number(document.getElementById("donorAge").value);
        const weight = Number(document.getElementById("donorWeight").value);
        if (!age || age < 18 || age > 65) {
          return showError("Donors must be between 18 and 65 years old.");
        }
        if (!weight || weight < 45) {
          return showError("Donors must weigh at least 45 kg.");
        }
      }
    });
  }
});
