document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".swap-locations").forEach((button) => {
    button.addEventListener("click", () => {
      const form = button.closest("form");
      const origin = form?.querySelector('input[name="origin"]');
      const destination = form?.querySelector('input[name="destination"]');
      if (!origin || !destination) return;

      [origin.value, destination.value] = [destination.value, origin.value];
      origin.dispatchEvent(new Event("input", { bubbles: true }));
      destination.dispatchEvent(new Event("input", { bubbles: true }));
      origin.focus();
    });
  });
});
