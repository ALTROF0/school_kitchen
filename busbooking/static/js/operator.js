(() => {
  const capacityInput = document.querySelector("#seat-capacity");
  const seatMap = document.querySelector("#new-bus-seat-map");
  const seatCount = document.querySelector("#seat-preview-count");

  const renderSeatPreview = () => {
    if (!capacityInput || !seatMap || !seatCount) return;
    const capacity = Math.max(0, Math.min(100, Number.parseInt(capacityInput.value, 10) || 0));
    seatMap.replaceChildren();
    for (let seatNumber = 1; seatNumber <= capacity; seatNumber += 1) {
      if (seatNumber > 1 && (seatNumber - 1) % 2 === 0) {
        const aisle = document.createElement("span");
        aisle.className = "seat-aisle";
        aisle.setAttribute("aria-hidden", "true");
        seatMap.append(aisle);
      }
      const seat = document.createElement("span");
      seat.className = "seat-preview";
      seat.textContent = String(seatNumber);
      seatMap.append(seat);
    }
    seatCount.textContent = `${capacity} seat${capacity === 1 ? "" : "s"}`;
  };

  capacityInput?.addEventListener("input", renderSeatPreview);
  renderSeatPreview();

  const imageInput = document.querySelector("#vehicle-image-input");
  const imagePreview = document.querySelector("#vehicle-image-preview");
  const imagePlaceholder = document.querySelector("#vehicle-image-placeholder");
  imageInput?.addEventListener("change", () => {
    const file = imageInput.files?.[0];
    if (!file || !imagePreview) return;
    const allowedTypes = ["image/jpeg", "image/png", "image/webp"];
    if (!allowedTypes.includes(file.type) || file.size > 5 * 1024 * 1024) {
      imageInput.value = "";
      return;
    }
    const reader = new FileReader();
    reader.addEventListener("load", () => {
      if (typeof reader.result !== "string") return;
      imagePreview.src = reader.result;
      imagePreview.classList.remove("hidden");
      imagePlaceholder?.classList.add("hidden");
    });
    reader.readAsDataURL(file);
  });
})();
