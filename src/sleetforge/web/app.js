"use strict";

const $ = (selector) => document.querySelector(selector);
const token = $('meta[name="studio-token"]').content;
const MAX_UPLOAD = 12 * 1024 * 1024;
const descriptions = {
  source: "Ikuti warna gambar. Tanpa preferensi suhu warna.",
  icy: "Teal dingin, steel blue, dan permukaan gelap yang tenang.",
  ember: "Amber hangat, sentuhan copper, dan suasana yang lebih earthy.",
};
const initialPalette = {
  name: "Glacial Signal", background: "#071015", background_deep: "#05090C",
  surface: "#10191E", surface_raised: "#172329", surface_highest: "#203038",
  primary: "#9CD7D2", secondary: "#A8CAE6", accent: "#70C8CF",
  foreground: "#EAF4F6", foreground_bright: "#F4FAFB", muted: "#ADB9BA",
  error: "#FF8296", warning: "#E7C786", success: "#A8D3A7",
};
const demoVariants = [
  { id: "source", label: "Follow Wallpaper", palette: { ...initialPalette, primary: "#BDD0BD", secondary: "#95B5BC", accent: "#A2C3C3" } },
  { id: "icy", label: "Icy Glass", palette: initialPalette },
  { id: "ember", label: "Warm Ember", palette: { ...initialPalette, primary: "#DEAF85", secondary: "#DBC5A0", accent: "#CEA17A" } },
];
const state = { file: null, sample: false, variants: demoVariants, selected: "icy", valid: false, busy: false, objectURL: null };
let toastTimer;

function status(message, error = false) {
  $("#status-text").textContent = message;
  $("#status-line").classList.toggle("error", error);
  $(".status-mark").textContent = error ? "!" : "○";
}

function toast(message) {
  $("#toast").textContent = message;
  $("#toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { $("#toast").hidden = true; }, 2700);
}

function activeVariant() {
  return state.variants.find((variant) => variant.id === state.selected) || state.variants[0];
}

function controls() {
  $("#generate-button").disabled = state.busy || (!state.file && !state.sample);
  $("#export-button").disabled = state.busy || !state.valid;
  $("#files-button").disabled = !state.valid;
  ["#wallpaper", "#sample-button", "#theme-name", "#seed-lock", "#seed-picker", "#seed-value", "#clear-image"].forEach((selector) => {
    $(selector).disabled = state.busy;
  });
  $("#drop-zone").setAttribute("aria-disabled", String(state.busy));
  $("#processing-overlay").hidden = !state.busy;
  $("#generate-label").textContent = state.busy ? "Fitting your theme…" : "Find my palette";
  $("#generate-arrow").textContent = state.busy ? "···" : "↗";
}

function invalidate(message) {
  state.valid = false;
  $("#live-label").textContent = "DRAFT / GENERATE UNTUK PREVIEW BARU";
  $("#live-label").classList.remove("generated");
  $("#contrast-badge").textContent = "DRAFT PALETTE";
  $("#file-list").hidden = true;
  $("#files-button").setAttribute("aria-expanded", "false");
  controls();
  if (message) status(message);
}

function setImage(url) {
  if (state.objectURL) URL.revokeObjectURL(state.objectURL);
  state.objectURL = url.startsWith("blob:") ? url : null;
  $("#canvas-wallpaper").src = url;
}

function chooseFile(file) {
  if (!file || state.busy) return;
  if (file.size > MAX_UPLOAD) {
    status("Gambar terlalu besar. Batas upload 12 MiB.", true);
    return;
  }
  if (!/\.(png|jpe?g|webp)$/i.test(file.name)) {
    status("Pilih gambar PNG, JPEG, atau WebP. SVG dan video belum didukung.", true);
    return;
  }
  state.file = file;
  state.sample = false;
  $("#filename").textContent = `${file.name} · ${(file.size / 1024 / 1024).toFixed(1)} MiB`;
  $("#clear-image").hidden = false;
  $("#drop-zone").classList.add("has-image");
  if (["Untitled Signal", "Glacial Pass"].includes($("#theme-name").value)) {
    $("#theme-name").value = file.name.replace(/\.[^.]+$/, "").replace(/[_-]/g, " ").slice(0, 48) || "Untitled Signal";
  }
  setImage(URL.createObjectURL(file));
  invalidate("Gambar siap. Klik Find my palette untuk membandingkan tiga variasi.");
}

function renderPresets() {
  const focusedPreset = document.activeElement?.dataset.preset;
  $("#preset-list").replaceChildren();
  for (const [index, variant] of state.variants.entries()) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = `preset-card${state.selected === variant.id ? " selected" : ""}`;
    card.dataset.preset = variant.id;
    card.disabled = state.busy;
    card.setAttribute("aria-pressed", String(state.selected === variant.id));
    const top = document.createElement("span");
    top.className = "preset-card-top";
    const radio = document.createElement("i");
    radio.className = "preset-radio";
    radio.setAttribute("aria-hidden", "true");
    const title = document.createElement("strong");
    title.className = "preset-card-title";
    title.textContent = variant.label;
    const number = document.createElement("span");
    number.className = "preset-number";
    number.textContent = `0${index + 1}`;
    top.append(radio, title, number);
    const description = document.createElement("span");
    description.className = "preset-description";
    description.textContent = $("#seed-lock").checked && state.valid
      ? "Hue utama dikunci. Warna turunan mengikuti preset ini."
      : descriptions[variant.id];
    const chips = document.createElement("span");
    chips.className = "preset-chips";
    for (const role of ["background", "surface_raised", "primary", "secondary", "accent"]) {
      const chip = document.createElement("i");
      chip.style.backgroundColor = variant.palette[role];
      chips.append(chip);
    }
    card.append(top, description, chips);
    card.addEventListener("click", () => {
      state.selected = variant.id;
      render();
      if (state.valid) status(`${variant.label} dipilih. Preview berubah; desktop lu tidak diubah.`);
    });
    $("#preset-list").append(card);
    if (focusedPreset === variant.id) card.focus({ preventScroll: true });
  }
}

function renderPalette(palette) {
  const map = { background: "bg", surface: "surface", surface_raised: "raised", surface_highest: "highest", primary: "primary", secondary: "secondary", accent: "accent", foreground: "text", foreground_bright: "bright", muted: "muted", error: "error", warning: "warning", success: "success" };
  for (const [role, variable] of Object.entries(map)) {
    $("#desktop-canvas").style.setProperty(`--preview-${variable}`, palette[role]);
  }
  $("#palette-strip").replaceChildren();
  $("#terminal-swatches").replaceChildren();
  const roles = [["background", "base"], ["surface_raised", "surface"], ["primary", "primary"], ["secondary", "secondary"], ["accent", "accent"], ["foreground", "text"]];
  for (const [role, label] of roles) {
    const button = document.createElement("button");
    button.className = "swatch";
    button.type = "button";
    button.title = `Salin ${label}: ${palette[role]}`;
    const color = document.createElement("span");
    color.className = "swatch-color";
    color.style.backgroundColor = palette[role];
    const roleText = document.createElement("span");
    roleText.className = "swatch-role";
    roleText.textContent = label;
    const hex = document.createElement("span");
    hex.className = "swatch-hex";
    hex.textContent = palette[role];
    button.append(color, roleText, hex);
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(palette[role]);
        toast(`${palette[role]} disalin.`);
      } catch {
        toast(`Kode warna: ${palette[role]}`);
      }
    });
    $("#palette-strip").append(button);
    const tiny = document.createElement("i");
    tiny.style.backgroundColor = palette[role];
    $("#terminal-swatches").append(tiny);
  }
}

function render() {
  const variant = activeVariant();
  const palette = variant.palette;
  renderPresets();
  renderPalette(palette);
  $("#preview-title").textContent = palette.name;
  const slug = palette.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "") || "sleetforge-theme";
  $("#terminal-theme").textContent = slug;
  $("#code-theme").textContent = slug;
  $("#code-primary").textContent = `"${palette.primary}"`;
  $("#canvas-preset").textContent = `${variant.label.toUpperCase()} / VISUAL MOCKUP`;
  if (state.valid) {
    $("#contrast-badge").textContent = `MAIN TEXT ${variant.contrast.toFixed(2)}:1 / PASS`;
  }
  $("#file-list").replaceChildren();
  for (const file of variant.files || []) {
    const row = document.createElement("div");
    row.textContent = file;
    $("#file-list").append(row);
  }
  controls();
}

async function generate() {
  if (state.busy || (!state.sample && !state.file)) return;
  const name = $("#theme-name").value.trim();
  if (!name || name.length > 48) {
    status("Isi nama tema dulu, maksimal 48 karakter.", true);
    $("#theme-name").focus();
    return;
  }
  const seed = $("#seed-value").value.trim();
  if ($("#seed-lock").checked && !/^#[0-9a-f]{6}$/i.test(seed)) {
    status("Warna utama harus berbentuk #RRGGBB, contohnya #70C8CF.", true);
    $("#seed-value").focus();
    return;
  }
  state.busy = true;
  state.valid = false;
  controls();
  renderPresets();
  status("Memproses gambar lokal dan menyiapkan tiga variasi…");
  const params = new URLSearchParams({ name });
  if ($("#seed-lock").checked) params.set("seed", seed);
  try {
    const response = await fetch(`${state.sample ? "/api/sample" : "/api/compare"}?${params}`, {
      method: "POST", headers: { "X-Studio-Token": token, "Content-Type": "application/octet-stream" },
      body: state.sample ? new Uint8Array() : state.file,
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Gambar gagal diproses.");
    state.variants = data.variants;
    state.valid = true;
    setImage(data.image);
    $("#live-label").textContent = "GENERATED / LOCAL ONLY";
    $("#live-label").classList.add("generated");
    status("Tiga variasi siap. Pilih yang cocok, lalu export ZIP. Tidak ada setting desktop yang berubah.");
  } catch (error) {
    $("#live-label").textContent = "GENERATE FAILED / COBA LAGI";
    $("#live-label").classList.remove("generated");
    $("#contrast-badge").textContent = "BELUM DIVALIDASI";
    status(error.message || "Studio tidak terhubung. Pastikan server masih berjalan.", true);
  } finally {
    state.busy = false;
    render();
  }
}

$("#wallpaper").addEventListener("change", (event) => chooseFile(event.target.files[0]));
$("#drop-zone").addEventListener("keydown", (event) => {
  if ((event.key === "Enter" || event.key === " ") && !state.busy) {
    event.preventDefault();
    $("#wallpaper").click();
  }
});
for (const type of ["dragenter", "dragover"]) {
  $("#drop-zone").addEventListener(type, (event) => {
    event.preventDefault();
    if (!state.busy) $("#drop-zone").classList.add("dragover");
  });
}
for (const type of ["dragleave", "drop"]) {
  $("#drop-zone").addEventListener(type, (event) => {
    event.preventDefault();
    $("#drop-zone").classList.remove("dragover");
    if (type === "drop") chooseFile(event.dataTransfer.files[0]);
  });
}
window.addEventListener("dragover", (event) => event.preventDefault());
window.addEventListener("drop", (event) => event.preventDefault());
$("#sample-button").addEventListener("click", () => {
  state.file = null;
  state.sample = true;
  $("#wallpaper").value = "";
  $("#filename").textContent = "Glacial Pass · sampel original";
  $("#clear-image").hidden = false;
  $("#drop-zone").classList.add("has-image");
  if ($("#theme-name").value === "Untitled Signal") $("#theme-name").value = "Glacial Pass";
  setImage("/sample.png");
  generate();
});
$("#clear-image").addEventListener("click", () => {
  state.file = null;
  state.sample = false;
  state.valid = false;
  state.variants = demoVariants;
  state.selected = "icy";
  $("#wallpaper").value = "";
  $("#filename").textContent = "Belum ada gambar dipilih";
  $("#clear-image").hidden = true;
  $("#drop-zone").classList.remove("has-image");
  setImage("/sample.png");
  invalidate("Pilihan dihapus. Pilih gambar baru atau coba sampel.");
  render();
});
$("#theme-name").addEventListener("input", () => invalidate("Nama berubah. Generate ulang sebelum export."));
$("#theme-name").addEventListener("keydown", (event) => { if (event.key === "Enter") generate(); });
$("#seed-lock").addEventListener("change", () => {
  $("#seed-controls").hidden = !$("#seed-lock").checked;
  invalidate("Pengaturan warna berubah. Generate ulang untuk menerapkannya pada preview.");
});
$("#seed-picker").addEventListener("input", () => {
  $("#seed-value").value = $("#seed-picker").value.toUpperCase();
  invalidate();
});
$("#seed-value").addEventListener("input", () => {
  if (/^#[0-9a-f]{6}$/i.test($("#seed-value").value)) $("#seed-picker").value = $("#seed-value").value;
  invalidate();
});
$("#generate-button").addEventListener("click", generate);
document.querySelectorAll("[data-view]").forEach((tab) => {
  if (tab.tagName !== "BUTTON") return;
  tab.addEventListener("click", () => {
    document.querySelectorAll(".view-tabs button").forEach((button) => {
      button.classList.toggle("active", button === tab);
      button.setAttribute("aria-pressed", String(button === tab));
    });
    $("#desktop-canvas").dataset.view = tab.dataset.view;
    $(".terminal-content").hidden = tab.dataset.view === "code";
    $(".code-content").hidden = tab.dataset.view !== "code";
    $("#window-label").textContent = tab.dataset.view === "code" ? "opencode / theme preview" : "kitty / sleetforge";
  });
});
$("#export-button").addEventListener("click", async () => {
  if (!state.valid) return;
  const variant = activeVariant();
  const button = $("#export-button");
  button.disabled = true;
  try {
    const response = await fetch(variant.export);
    if (!response.ok) {
      const data = await response.json();
      throw new Error(data.error || "Export gagal.");
    }
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = response.headers.get("Content-Disposition")?.match(/filename="([^"]+)"/)?.[1] || "sleetforge-theme.zip";
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
    status(`${variant.label} diexport sebagai ZIP. Desktop lu tetap tidak diubah.`);
    toast("Download siap. Config saja, tanpa wallpaper.");
  } catch (error) {
    status(error.message, true);
  } finally {
    controls();
  }
});
$("#files-button").addEventListener("click", () => {
  $("#file-list").hidden = !$("#file-list").hidden;
  $("#files-button").setAttribute("aria-expanded", String(!$("#file-list").hidden));
});
render();
