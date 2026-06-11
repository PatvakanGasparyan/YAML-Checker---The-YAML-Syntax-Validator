/**
 * YAML Validator — frontend logic
 *
 * Features:
 * - Standard and Strict validation modes
 * - Classified error types with human-readable badges
 * - AI-powered auto-fix with before/after diff
 * - Line-number gutter with error highlighting
 * - Keyboard shortcut: Ctrl/Cmd + Enter → validate
 */

const VALIDATE_API_URL = "/api/validate";
const FIX_API_URL = "/api/fix";

const yamlInput   = document.getElementById("yamlInput");
const lineNumbers = document.getElementById("lineNumbers");
const validateBtn = document.getElementById("validateBtn");
const fixBtn      = document.getElementById("fixBtn");
const clearBtn    = document.getElementById("clearBtn");
const strictMode  = document.getElementById("strictMode");
const results     = document.getElementById("results");
const editorWrap  = document.getElementById("editorWrap");

// ---------------------------------------------------------------------------
// Error type → display label + colour class
// ---------------------------------------------------------------------------
const ERROR_TYPE_META = {
  tab_character:    { label: "Tab Character",    css: "badge-orange"  },
  missing_colon:    { label: "Missing Colon",    css: "badge-red"     },
  indentation_error:{ label: "Indentation",      css: "badge-yellow"  },
  duplicate_key:    { label: "Duplicate Key",    css: "badge-purple"  },
  invalid_escape:   { label: "Invalid Escape",   css: "badge-red"     },
  unclosed_bracket: { label: "Unclosed Bracket", css: "badge-red"     },
  invalid_structure:{ label: "Invalid Structure",css: "badge-orange"  },
  syntax_error:     { label: "Syntax Error",     css: "badge-red"     },
  empty_content:    { label: "Empty",            css: "badge-gray"    },
  content_too_large:{ label: "Too Large",        css: "badge-gray"    },
};

function errorTypeBadge(errorType) {
  const meta = ERROR_TYPE_META[errorType] || { label: errorType, css: "badge-red" };
  return `<span class="error-badge ${meta.css}">${meta.label}</span>`;
}

// ---------------------------------------------------------------------------
// Line-number gutter
// ---------------------------------------------------------------------------
function updateLineNumbers() {
  const lines = yamlInput.value.split("\n");
  const count = Math.max(lines.length, 1);
  lineNumbers.textContent = Array.from({ length: count }, (_, i) => i + 1).join("\n");
}

function clearErrorHighlight() {
  editorWrap.classList.remove("has-error");
  lineNumbers.querySelectorAll(".error-line").forEach((n) => n.classList.remove("error-line"));
}

function highlightErrorLines(errorLines) {
  clearErrorHighlight();
  if (!errorLines.length) return;

  editorWrap.classList.add("has-error");

  const gutterLines = lineNumbers.textContent.split("\n");
  errorLines.forEach((lineNumber) => {
    const idx = lineNumber - 1;
    if (idx >= 0 && idx < gutterLines.length) {
      gutterLines[idx] = `<span class="error-line">${lineNumber}</span>`;
    }
  });
  lineNumbers.innerHTML = gutterLines.join("<br>");

  const firstLine = errorLines[0];
  const lineHeight = parseInt(getComputedStyle(yamlInput).lineHeight, 10) || 20;
  yamlInput.scrollTop = Math.max(0, (firstLine - 3) * lineHeight);
}

// ---------------------------------------------------------------------------
// Render helpers
// ---------------------------------------------------------------------------

/** Escape text before inserting into innerHTML. */
function escapeHtml(text) {
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/** Render one error item with badge + location + message. */
function renderErrorItem(error) {
  const location =
    error.line != null
      ? `Line ${error.line}${error.column != null ? `, col ${error.column}` : ""}`
      : "Unknown location";

  return `
    <li class="error-item">
      <div class="error-item-header">
        ${errorTypeBadge(error.error_type)}
        <span class="error-location">${escapeHtml(location)}</span>
      </div>
      <p class="error-item-message">${escapeHtml(error.message)}</p>
    </li>
  `;
}

/** Build the YAML preview with error lines highlighted in red. */
function buildHighlightedPreview(yamlText, errorLines) {
  const lines    = yamlText.split("\n");
  const errorSet = new Set(errorLines);

  return lines
    .map((line, index) => {
      const lineNumber = index + 1;
      const cssClass   = errorSet.has(lineNumber)
        ? "preview-line preview-line-error"
        : "preview-line";
      return `
        <div class="${cssClass}">
          <span class="preview-line-number">${lineNumber}</span>
          <code>${escapeHtml(line || " ")}</code>
        </div>
      `;
    })
    .join("");
}

/** Render the validation result panel. */
function renderResult(data, yamlText) {
  if (data.valid) {
    clearErrorHighlight();
    const strictLabel = data.strict
      ? `<span class="badge badge-green mode-badge">Strict</span>`
      : `<span class="badge badge-muted mode-badge">Standard</span>`;
    results.className = "results results-success";
    results.innerHTML = `
      <div class="result-message success">
        <span>YAML is valid!</span>
        ${strictLabel}
      </div>
      <p class="success-detail">${escapeHtml(data.message.replace("YAML is valid! ", ""))}</p>
    `;
    return;
  }

  const errorLines = data.errors
    .map((e) => e.line)
    .filter((l) => typeof l === "number");

  highlightErrorLines(errorLines);

  const errorItems = data.errors.map(renderErrorItem).join("");
  const previewHtml = buildHighlightedPreview(yamlText, errorLines);

  results.className = "results results-error";
  results.innerHTML = `
    <div class="result-message error">${escapeHtml(data.message.replace(/ \(line.*\)$/, ""))}</div>
    <ul class="error-list">${errorItems}</ul>
    <h3 class="changes-title">YAML preview:</h3>
    <div class="yaml-preview">${previewHtml}</div>
  `;
}

/** Render one change entry for the auto-fix diff list. */
function renderChangeItem(change) {
  const label = {
    changed:  "Changed",
    replaced: "Replaced",
    removed:  "Removed",
    added:    "Added",
  }[change.type] || "Updated";

  if (change.type === "changed") {
    return `
      <li>
        <strong>Line ${change.line} (${label}):</strong>
        <div class="change-row">
          <span class="change-before">${escapeHtml(change.before)}</span>
          <span class="change-arrow">→</span>
          <span class="change-after">${escapeHtml(change.after)}</span>
        </div>
      </li>
    `;
  }
  if (change.type === "added") {
    return `
      <li>
        <strong>Line ${change.line} (${label}):</strong>
        <div class="change-after-block">${escapeHtml(change.after)}</div>
      </li>
    `;
  }
  if (change.type === "removed") {
    return `
      <li>
        <strong>Line ${change.line} (${label}):</strong>
        <div class="change-before-block">${escapeHtml(change.before)}</div>
      </li>
    `;
  }
  return `
    <li>
      <strong>Lines starting at ${change.line} (${label}):</strong>
      <div class="change-row">
        <span class="change-before">${escapeHtml(change.before)}</span>
        <span class="change-arrow">→</span>
        <span class="change-after">${escapeHtml(change.after)}</span>
      </div>
    </li>
  `;
}

/** Build a side-by-side before/after preview for the fix diff. */
function buildFixPreview(originalText, fixedText, changes) {
  const changedLines  = new Set(changes.map((c) => c.line));
  const originalLines = originalText.split("\n");
  const fixedLines    = fixedText.split("\n");
  const maxLines      = Math.max(originalLines.length, fixedLines.length, 1);
  const rows          = [];

  for (let i = 0; i < maxLines; i += 1) {
    const lineNumber = i + 1;
    if (!changedLines.has(lineNumber) && originalLines[i] === fixedLines[i]) continue;

    rows.push(`
      <div class="preview-line preview-line-fixed">
        <span class="preview-line-number">${lineNumber}</span>
        <div class="fix-columns">
          <code class="fix-before">${escapeHtml(originalLines[i] ?? "")}</code>
          <code class="fix-after">${escapeHtml(fixedLines[i] ?? "")}</code>
        </div>
      </div>
    `);
  }

  if (!rows.length) {
    return `<div class="preview-line"><code>${escapeHtml(fixedText)}</code></div>`;
  }
  return rows.join("");
}

/** Render the fix result panel. */
function renderFixResult(data, originalText) {
  yamlInput.value = data.fixed_yaml;
  updateLineNumbers();
  clearErrorHighlight();

  if (!data.changed || !data.changes.length) {
    results.className = "results results-success";
    results.innerHTML = `
      <div class="result-message success">${escapeHtml(data.message)}</div>
      <p class="hint">The text in the editor was checked by AI and left unchanged.</p>
    `;
    return;
  }

  const changeItems  = data.changes.map(renderChangeItem).join("");
  const previewHtml  = buildFixPreview(originalText, data.fixed_yaml, data.changes);

  results.className = "results results-fixed";
  results.innerHTML = `
    <div class="result-message fixed">${escapeHtml(data.message)}</div>
    <h3 class="changes-title">What was changed:</h3>
    <ul class="change-list">${changeItems}</ul>
    <h3 class="changes-title">Before / After preview:</h3>
    <div class="yaml-preview">${previewHtml}</div>
  `;
}

// ---------------------------------------------------------------------------
// API calls
// ---------------------------------------------------------------------------

async function validateYaml() {
  const content  = yamlInput.value;
  const isStrict = strictMode.checked;

  validateBtn.disabled = true;
  validateBtn.textContent = "Validating…";
  results.className = "results results-loading";
  results.innerHTML = "<p>Checking YAML syntax…</p>";

  try {
    const response = await fetch(VALIDATE_API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, strict: isStrict }),
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.detail || "Validation request failed.");
    }

    renderResult(data, content);
  } catch (error) {
    clearErrorHighlight();
    results.className = "results results-error";
    results.innerHTML = `
      <div class="result-message error">
        Could not reach the server: ${escapeHtml(error.message)}
      </div>
      <p class="hint">Make sure the backend is running.</p>
    `;
  } finally {
    validateBtn.disabled = false;
    validateBtn.textContent = "Validate";
  }
}

async function fixYaml() {
  const content = yamlInput.value;

  if (!content.trim()) {
    results.className = "results results-error";
    results.innerHTML = `
      <div class="result-message error">Please enter YAML text before using auto-fix.</div>
    `;
    return;
  }

  const originalText = content;

  fixBtn.disabled      = true;
  validateBtn.disabled = true;
  fixBtn.textContent   = "Fixing…";
  results.className    = "results results-loading";
  results.innerHTML    = "<p>AI is analyzing and fixing your YAML…</p>";

  try {
    const response = await fetch(FIX_API_URL, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, strict: false }),
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.detail || "Auto-fix request failed.");
    }

    renderFixResult(data, originalText);
  } catch (error) {
    results.className = "results results-error";
    results.innerHTML = `
      <div class="result-message error">
        Auto-fix failed: ${escapeHtml(error.message)}
      </div>
      <p class="hint">Check that <code>OPENAI_API_KEY</code> is set in your backend environment.</p>
    `;
  } finally {
    fixBtn.disabled      = false;
    validateBtn.disabled = false;
    fixBtn.textContent   = "Fix YAML";
  }
}

// ---------------------------------------------------------------------------
// Event listeners
// ---------------------------------------------------------------------------

yamlInput.addEventListener("input", () => {
  updateLineNumbers();
  clearErrorHighlight();
});

yamlInput.addEventListener("scroll", () => {
  lineNumbers.scrollTop = yamlInput.scrollTop;
});

validateBtn.addEventListener("click", validateYaml);
fixBtn.addEventListener("click", fixYaml);

clearBtn.addEventListener("click", () => {
  yamlInput.value = "";
  updateLineNumbers();
  clearErrorHighlight();
  results.className = "results results-empty";
  results.innerHTML = "<p>Validation results will appear here.</p>";
});

strictMode.addEventListener("change", () => {
  strictMode.setAttribute("aria-checked", strictMode.checked ? "true" : "false");
});

// Ctrl/Cmd + Enter → validate
yamlInput.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    event.preventDefault();
    validateYaml();
  }
});

updateLineNumbers();
