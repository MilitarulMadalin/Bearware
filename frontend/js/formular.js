document.querySelectorAll(".arata-parola").forEach((btn) => {
  btn.addEventListener("click", () => {
    const input = document.getElementById(btn.dataset.pentru);
    if (!input) return;

    const vizibil = input.type === "password";
    input.type = vizibil ? "text" : "password";
    btn.setAttribute("aria-pressed", String(vizibil));
    btn.setAttribute("aria-label", vizibil ? "Ascunde parola" : "Arată parola");
    input.focus();
  });
});