document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector("[data-booking-form]");
  if (!form) return;

  form.addEventListener("submit", (event) => {
    const selectedSeat = form.querySelector('input[name="seat_availability_id"]:checked');
    if (!selectedSeat) {
      event.preventDefault();
      form.querySelector('input[name="seat_availability_id"]')?.reportValidity();
      return;
    }

    const submit = form.querySelector('button[type="submit"]');
    if (submit) {
      submit.disabled = true;
      submit.setAttribute("aria-busy", "true");
      submit.textContent = "Reserving your seat…";
    }
  });
});
