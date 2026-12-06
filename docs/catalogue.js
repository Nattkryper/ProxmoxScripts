"use strict";
const byId = id => document.getElementById(id);
const entries = Array.from(document.querySelectorAll("article"), card => ({
  card,
  category: card.querySelector(".category").textContent,
  state: card.querySelector(".state").textContent,
  text: card.textContent.toLowerCase()
}));

function filterEntries() {
  const query = byId("query").value.trim().toLowerCase();
  let count = 0;
  for (const entry of entries) {
    entry.card.hidden = !(entry.text.includes(query) &&
      (!byId("category").value || entry.category === byId("category").value) &&
      (!byId("state").value || entry.state === byId("state").value));
    if (!entry.card.hidden) count++;
  }
  byId("count").textContent = count ? `${count} of ${entries.length} entries` : "No matching entries. Clear or change your filters.";
}
for (const category of new Set(entries.map(entry => entry.category))) {
  byId("category").add(new Option(category, category));
}
byId("query").addEventListener("input", filterEntries);
for (const id of ["category", "state"]) byId(id).addEventListener("change", filterEntries);
filterEntries();
byId("filters").hidden = false;
byId("copy").hidden = false;
byId("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(byId("cmd").textContent);
    byId("feedback").textContent = "Copied.";
  } catch {
    byId("feedback").textContent = "Select the command and copy it manually.";
  }
});
