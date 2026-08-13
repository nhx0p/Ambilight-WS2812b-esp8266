/* Interface de l'Ambilight.
 *
 * Le Python fait tourner le moteur et expose trois choses :
 *   GET  /api/state    l'état complet (config, écrans, zones, statut)
 *   POST /api/config   des réglages partiels, appliqués à chaud
 *   POST /api/command  démarrer, arrêter, tester, sauvegarder, quitter
 *   GET  /api/events   flux permanent des couleurs et du statut
 */

const SIDES = [
  { value: "left", label: "Gauche" },
  { value: "top", label: "Haut" },
  { value: "right", label: "Droite" },
  { value: "bottom", label: "Bas" },
];

const SEGMENT_COLORS = ["#ff6b6b", "#5ddf9c", "#6fa8ff", "#ffc857", "#c78bff"];

let state = null;          // dernier instantané reçu du serveur
let colors = null;         // Uint8Array des couleurs en cours
let pending = {};          // réglages en attente d'envoi
let sendTimer = null;
let stopped = false;       // vrai une fois l'Ambilight quitté pour de bon

const $ = (sel) => document.querySelector(sel);

/* ============================================================
   Dialogue avec le serveur
   ============================================================ */

async function post(path, body) {
  const res = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return applySnapshot(await res.json());
}

/** Regroupe les changements : bouger un curseur ne doit pas déclencher
 *  une requête par pixel parcouru. */
function patch(changes) {
  Object.assign(pending, changes);
  clearTimeout(sendTimer);
  sendTimer = setTimeout(() => {
    const payload = pending;
    pending = {};
    post("/api/config", payload);
  }, 70);
}

const command = (name, value) => post("/api/command", { command: name, value });

/* ============================================================
   Mise à jour de l'affichage
   ============================================================ */

function applySnapshot(snap) {
  const first = state === null;
  const segmentsChanged =
    !state || JSON.stringify(state.config.segments) !== JSON.stringify(snap.config.segments);
  state = snap;

  if (first) {
    fillMonitors(snap.monitors, snap.config.monitor);
    fillSerialPorts(snap.serialPorts);
    buildSliders();
  }
  if (first || segmentsChanged) renderSegments();

  applyConfig(snap.config);
  applyStatus(snap.status);

  $("#total-leds").textContent = snap.ledCount;
  $("#stat-leds").textContent = snap.ledCount;
  document.querySelectorAll("#tests button").forEach((b) => {
    b.classList.toggle("is-active", b.dataset.test === snap.test);
  });
  draw();
  return snap;
}

/** Recopie la config dans les champs, sans jamais écraser celui qu'on est en
 *  train de modifier (les réglages peuvent aussi changer depuis l'icône). */
function applyConfig(cfg) {
  const set = (id, value) => {
    const el = $("#" + id);
    if (el && el !== document.activeElement) el.value = value;
  };

  set("transport", cfg.transport);
  set("host", cfg.host);
  set("port", cfg.port);
  set("serial_port", cfg.serial_port);
  set("monitor", cfg.monitor);
  set("fps", cfg.fps);
  set("led_offset", cfg.led_offset);
  cfg.white_balance.forEach((v, i) => set("wb" + i, v));
  $("#crop_black_bars").checked = cfg.crop_black_bars;

  $("#udp-fields").hidden = cfg.transport !== "udp";
  $("#serial-fields").hidden = cfg.transport !== "serial";

  document.querySelectorAll(".slider").forEach((box) => {
    const input = box.querySelector("input");
    if (input === document.activeElement) return;
    input.value = Math.round(cfg[box.dataset.key] / Number(box.dataset.scale));
    showSliderValue(box);
  });
}

function applyStatus(status) {
  const running = status.running;
  if (!running) colors = null;      // l'aperçu revient aux couleurs de segment
  $("#power").textContent = running ? "Arrêter" : "Démarrer";
  $("#power").classList.toggle("on", running);
  $("#brand-dot").classList.toggle("live", running);
  $("#stat-fps").textContent = running ? Math.round(status.fps) : "—";
  $("#stat-backend").textContent = running ? status.backend : "—";
  $("#target").textContent = status.target || "—";
  if (!stopped) showBanner(status.error || "");
}

function toast(message) {
  const el = $("#toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(el._timer);
  el._timer = setTimeout(() => el.classList.remove("show"), 2200);
}

/* ============================================================
   Construction des contrôles
   ============================================================ */

function fillMonitors(monitors, current) {
  $("#monitor").innerHTML = monitors
    .map((name, i) => `<option value="${i}">${escapeHtml(name)}</option>`)
    .join("");
  $("#monitor").value = Math.min(current, monitors.length - 1);
}

function fillSerialPorts(ports) {
  $("#serial-list").innerHTML = ports
    .map((p) => `<option value="${escapeHtml(p)}">`)
    .join("");
}

function buildSliders() {
  document.querySelectorAll(".slider").forEach((box) => {
    const row = document.createElement("div");
    row.className = "row";
    row.innerHTML =
      `<input type="range" min="${box.dataset.min}" max="${box.dataset.max}">` +
      `<span class="value"></span>`;
    box.appendChild(row);

    const input = row.querySelector("input");
    input.addEventListener("input", () => {
      showSliderValue(box);
      patch({ [box.dataset.key]: input.value * Number(box.dataset.scale) });
    });
  });
}

function showSliderValue(box) {
  const value = box.querySelector("input").value * Number(box.dataset.scale);
  const text = {
    percent: () => Math.round(value * 100) + " %",
    ratio: () => value.toFixed(2),
    raw: () => String(Math.round(value)),
  }[box.dataset.format]();
  box.querySelector(".value").textContent = text;
}

function renderSegments() {
  const host = $("#segments");
  host.innerHTML = "";

  state.config.segments.forEach((seg, i) => {
    const row = document.createElement("div");
    row.className = "segment";
    row.innerHTML = `
      <span class="index" style="background:${SEGMENT_COLORS[i % SEGMENT_COLORS.length]}">${i + 1}</span>
      <select>${SIDES.map((s) =>
        `<option value="${s.value}"${s.value === seg.side ? " selected" : ""}>${s.label}</option>`
      ).join("")}</select>
      <input type="number" min="1" max="500" value="${seg.count}">
      <label class="flip"><input type="checkbox"${seg.reverse ? " checked" : ""}> inverser</label>
      <button class="rm" title="Supprimer ce segment">×</button>`;

    const [side, count] = row.querySelectorAll("select, input[type=number]");
    const reverse = row.querySelector("input[type=checkbox]");

    const push = () => sendSegments();
    side.addEventListener("change", push);
    count.addEventListener("input", push);
    reverse.addEventListener("change", push);
    row.querySelector(".rm").addEventListener("click", () => {
      state.config.segments.splice(i, 1);
      renderSegments();
      sendSegments();
    });

    row._read = () => ({
      side: side.value,
      count: Number(count.value) || 1,
      reverse: reverse.checked,
    });
    host.appendChild(row);
  });
}

function sendSegments() {
  const segments = [...document.querySelectorAll(".segment")].map((r) => r._read());
  state.config.segments = segments;
  patch({ segments });
}

/* ============================================================
   Aperçu : l'écran vu de face, les LEDs autour
   ============================================================ */

const canvas = $("#preview");
const ctx = canvas.getContext("2d");

/** Le canvas suit la taille de son conteneur, en tenant compte de la densité
 *  d'écran pour rester net. Un ResizeObserver plutôt qu'un `resize` sur la
 *  fenêtre : la mise en page n'est pas forcément finie au premier affichage. */
function watchCanvasSize() {
  const fit = () => {
    const box = canvas.parentElement.getBoundingClientRect();
    const ratio = window.devicePixelRatio || 1;
    const width = Math.round(Math.max(320, box.width) * ratio);
    const height = Math.round(Math.max(220, box.height) * ratio);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    draw();
  };
  new ResizeObserver(fit).observe(canvas.parentElement);
  window.addEventListener("resize", fit);
  fit();
}

/** Retrouve le bord de l'écran auquel appartient une zone, pour savoir où
 *  poser la pastille lumineuse. */
function edgeOf(rect) {
  const [x0, y0, x1, y1] = rect;
  const distances = [
    ["left", x0],
    ["right", 1 - x1],
    ["top", y0],
    ["bottom", 1 - y1],
  ];
  distances.sort((a, b) => a[1] - b[1]);
  return distances[0][0];
}

function draw() {
  if (!state) return;
  const W = canvas.width;
  const H = canvas.height;
  ctx.clearRect(0, 0, W, H);

  // L'écran, en 16/9, avec de la place autour pour les LEDs.
  const margin = Math.min(W, H) * 0.13;
  let w = W - 2 * margin;
  let h = H - 2 * margin;
  if (w / h > 16 / 9) w = h * (16 / 9);
  else h = w * (9 / 16);
  const x = (W - w) / 2;
  const y = (H - h) / 2;

  ctx.fillStyle = "#0a0c11";
  roundRect(x, y, w, h, 10);
  ctx.fill();

  const rects = state.rects;
  const bulb = Math.max(6, Math.min(w, h) * 0.022);

  // 1. Les zones réellement analysées, en transparence sur l'écran.
  rects.forEach((r, i) => {
    ctx.fillStyle = rgba(i, 0.5);
    ctx.fillRect(x + r[0] * w, y + r[1] * h,
                 Math.max(2, (r[2] - r[0]) * w), Math.max(2, (r[3] - r[1]) * h));
  });

  ctx.strokeStyle = "#2a3040";
  ctx.lineWidth = 1;
  roundRect(x, y, w, h, 10);
  ctx.stroke();

  // 2. Les LEDs elles-mêmes, posées juste en dehors du cadre.
  ctx.save();
  rects.forEach((r, i) => {
    const cx = x + ((r[0] + r[2]) / 2) * w;
    const cy = y + ((r[1] + r[3]) / 2) * h;
    const edge = edgeOf(r);
    const px = edge === "left" ? x - bulb : edge === "right" ? x + w + bulb : cx;
    const py = edge === "top" ? y - bulb : edge === "bottom" ? y + h + bulb : cy;

    ctx.shadowColor = rgba(i, 0.85);
    ctx.shadowBlur = bulb * 2.6;
    ctx.fillStyle = rgba(i, 1);
    ctx.beginPath();
    ctx.arc(px, py, bulb * 0.62, 0, Math.PI * 2);
    ctx.fill();
  });
  ctx.restore();
}

/** Couleur d'une LED : celle qu'elle affiche vraiment, ou la couleur de son
 *  segment tant que le moteur est à l'arrêt. */
function rgba(i, alpha) {
  if (colors && i * 3 + 2 < colors.length) {
    return `rgba(${colors[i * 3]}, ${colors[i * 3 + 1]}, ${colors[i * 3 + 2]}, ${alpha})`;
  }
  const hex = SEGMENT_COLORS[segmentIndex(i) % SEGMENT_COLORS.length];
  const [r, g, b] = [1, 3, 5].map((p) => parseInt(hex.slice(p, p + 2), 16));
  return `rgba(${r}, ${g}, ${b}, ${alpha * 0.32})`;
}

function segmentIndex(led) {
  let start = 0;
  for (let s = 0; s < state.config.segments.length; s++) {
    start += state.config.segments[s].count;
    if (led < start) return s;
  }
  return 0;
}

function roundRect(x, y, w, h, r) {
  ctx.beginPath();
  ctx.roundRect(x, y, w, h, r);
}

/* ============================================================
   Flux temps réel
   ============================================================ */

function listen() {
  const source = new EventSource("/api/events");

  source.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.type === "frame") {
      colors = hexToBytes(message.colors);
      draw();
    } else if (message.type === "status") {
      applySnapshot(message);
    }
  };

  // On a demandé l'arrêt complet : plus la peine de se reconnecter.
  window.addEventListener("ambilight-quit", () => {
    stopped = true;
    source.close();
    showBanner("Ambilight arrêté. Relance-le avec Ambilight.vbs.");
  });

  source.onopen = () => {
    if (!stopped) showBanner("");
  };

  // Le navigateur retente tout seul : on se contente de le dire.
  source.onerror = () => {
    if (!stopped) showBanner("Connexion perdue — tentative de reconnexion…");
  };
}

function showBanner(message) {
  const banner = $("#banner");
  banner.hidden = !message;
  banner.textContent = message;
}

function hexToBytes(hex) {
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) {
    out[i] = parseInt(hex.substr(i * 2, 2), 16);
  }
  return out;
}

function escapeHtml(text) {
  return String(text).replace(/[<>&"]/g, (c) =>
    ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;" })[c]);
}

/* ============================================================
   Branchements
   ============================================================ */

function bind() {
  $("#tabs").addEventListener("click", (e) => {
    const tab = e.target.closest(".tab");
    if (!tab) return;
    document.querySelectorAll(".tab").forEach((t) => t.classList.remove("is-active"));
    document.querySelectorAll(".tab-page").forEach((p) => p.classList.remove("is-active"));
    tab.classList.add("is-active");
    $(`.tab-page[data-page="${tab.dataset.tab}"]`).classList.add("is-active");
  });

  const text = (id) => $("#" + id).addEventListener("change", (e) => patch({ [id]: e.target.value }));
  const number = (id) => $("#" + id).addEventListener("input", (e) => patch({ [id]: Number(e.target.value) }));
  ["host", "serial_port", "transport"].forEach(text);
  ["port", "fps", "led_offset", "monitor"].forEach(number);

  $("#crop_black_bars").addEventListener("change", (e) =>
    patch({ crop_black_bars: e.target.checked }));

  [0, 1, 2].forEach((i) =>
    $("#wb" + i).addEventListener("input", () =>
      patch({ white_balance: [0, 1, 2].map((k) => Number($("#wb" + k).value) || 0) })));

  $("#add-segment").addEventListener("click", () => {
    state.config.segments.push({ side: "bottom", count: 30, reverse: false });
    renderSegments();
    sendSegments();
  });

  $("#power").addEventListener("click", () => command("toggle"));

  $("#tests").addEventListener("click", (e) => {
    const button = e.target.closest("button");
    if (!button) return;
    const active = button.classList.contains("is-active");
    command("test", active ? null : button.dataset.test);
  });

  $("#save").addEventListener("click", async () => {
    await command("save");
    toast("Configuration sauvegardée.");
  });

  $("#quit").addEventListener("click", async () => {
    if (!confirm("Arrêter complètement l'Ambilight ?")) return;
    await command("quit");
    window.dispatchEvent(new Event("ambilight-quit"));
  });
}

async function boot() {
  bind();
  applySnapshot(await (await fetch("/api/state")).json());
  watchCanvasSize();
  listen();
}

boot();
