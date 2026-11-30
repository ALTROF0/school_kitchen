document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector("[data-password-form]");
  const password = form?.querySelector('input[name="password"]');
  const confirmation = form?.querySelector("[data-password-confirm]");
  const message = form?.querySelector("[data-password-message]");

  if (!form || !password || !confirmation || !message) return;

  const validate = () => {
    const mismatch = confirmation.value.length > 0 && password.value !== confirmation.value;
    confirmation.setCustomValidity(mismatch ? "Passwords do not match." : "");
    message.textContent = mismatch ? "Those passwords do not match yet." : "";
  };

  password.addEventListener("input", validate);
  confirmation.addEventListener("input", validate);
  form.addEventListener("submit", (event) => {
    validate();
    if (!form.checkValidity()) {
      event.preventDefault();
      form.reportValidity();
    }
  });
});
