document.addEventListener("DOMContentLoaded", () => {
  const ta = document.getElementById("ta");
  const count = document.getElementById("count");
  const saveBtn = document.getElementById("saveBtn");
  const saveStatus = document.getElementById("saveStatus");

  const toolsEl = document.getElementById("tools");
  const signalsEl = document.getElementById("signals");

  function escapeHtml(value) {
    return String(value || "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  function updateStatus(text) {
    if (!saveStatus) {
      return;
    }

    saveStatus.innerHTML = `
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none"
        stroke="#10b981" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
        <polyline points="20 6 9 17 4 12"/>
      </svg>
      ${escapeHtml(text)}
    `;
  }

  function setLoading() {
    if (toolsEl) {
      toolsEl.innerHTML = `
        <div class="rounded-xl border border-app bg-card p-3">
          <p class="text-sm font-medium">Finding matching APIs...</p>
          <p class="mt-1 text-xs text-muted">Searching your API catalog using OpenAI.</p>
        </div>
      `;
    }

    if (signalsEl) {
      signalsEl.innerHTML = "";
    }

    if (saveBtn) {
      saveBtn.disabled = true;
      saveBtn.textContent = "Saving...";
    }

    updateStatus("Searching...");
  }

  function clearLoading() {
    if (saveBtn) {
      saveBtn.disabled = false;
      saveBtn.textContent = "Save";
    }
  }

function renderApiNames(apiTools) {
  if (!toolsEl) {
    return;
  }

  const logoUrl = toolsEl.dataset.logoUrl || "";

  if (!apiTools || !apiTools.length) {
    toolsEl.innerHTML = `
      <p class="text-xs text-red-500">No matching API found</p>
    `;
    return;
  }

  toolsEl.innerHTML = apiTools.map((tool) => {
    const apiName = String(tool.api_name || tool.name || "").trim();
    const description = String(tool.description || "").trim();

    return `
      <div class="card-item tool-card flex items-center gap-3 rounded-xl border border-app bg-card p-3">
        <div class="tool-logo flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl overflow-hidden">
          ${logoUrl ? `<img src="${logoUrl}" alt="API logo" />` : `<span>API</span>`}
        </div>

        <div class="min-w-0 flex-1">
          <div class="tool-name">
            ${escapeHtml(apiName)}
          </div>
          <p class="tool-description">${escapeHtml(description)}</p>
        </div>
      </div>
    `;
  }).join("");
}

  async function fetchSuggestions() {
    const prompt = ta ? ta.value.trim() : "";

    if (!prompt) {
      if (toolsEl) {
        toolsEl.innerHTML = `<p class="text-xs text-red-500">Please type a prompt first.</p>`;
      }
      return;
    }

    setLoading();

    try {
      const res = await fetch("/api/suggest", {
        method: "POST",
        headers: {
          "Content-Type": "application/json"
        },
        body: JSON.stringify({ prompt })
      });

      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.error || "Failed to get suggestions");
      }

      renderApiNames(data.api_tools || []);
      updateStatus("Saved just now");

    } catch (err) {
      console.error(err);

      if (toolsEl) {
        toolsEl.innerHTML =
          `<p class="text-xs text-red-500">${escapeHtml(err.message)}</p>`;
      }

      updateStatus("Error");

    } finally {
      clearLoading();
    }
  }

  if (ta && count) {
    ta.addEventListener("input", () => {
      count.textContent = ta.value.length.toLocaleString();
    });
  }

  if (saveBtn) {
    saveBtn.addEventListener("click", fetchSuggestions);
  } else {
    console.error("Save button not found. Add id='saveBtn' to Save button.");
  }

  document.querySelectorAll(".refresh-btn").forEach((button) => {
    button.addEventListener("click", fetchSuggestions);
  });
});