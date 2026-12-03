// Two small helpers; the site still works (with fewer conveniences) without JavaScript.

// Savings-account page: the "add a row" button copies the last row of the table.
function enableAddRow(button, tbody) {
  button.addEventListener("click", () => {
    const copy = tbody.lastElementChild.cloneNode(true);
    copy.querySelectorAll("input").forEach((input) => (input.value = ""));
    tbody.appendChild(copy);
  });
}

// Calculation page: grey out the fields that are not needed for the chosen unknown.
function enableUnknownSwitch(form) {
  const update = () => {
    const unknown = form.querySelector('input[name="unknown"]:checked').value;
    form.querySelectorAll("[data-needs]").forEach((element) => {
      const needed = element.dataset.needs.split(",").includes(unknown);
      element.classList.toggle("off", !needed);
      element.querySelectorAll("input, select").forEach((field) => {
        if (field.name !== "mode") field.disabled = !needed;
      });
    });
  };
  form.querySelectorAll('input[name="unknown"]').forEach((radio) =>
    radio.addEventListener("change", update));
  update();
}
