// Barcode scanner: the phone's rear camera in a full-screen overlay, decoded on the phone.
//
// Two engines behind one decode(): the browser's own BarcodeDetector (Chrome on Android and
// desktop) and, where there is none (Safari on iPhone), zxing-wasm, the open-source ZXing
// decoder compiled to WebAssembly, vendored in /vendor/zxing-wasm and loaded on first use.
// Nothing leaves the phone and nothing is paid for: an EAN/UPC barcode is read from its bars.
//
//   const scanner = openScanner({ onCode: (code, scanner) => { ... scanner.showSheet(node) } });
//   scanner.resume()   scan the next product      scanner.close()   stop the camera, remove
//
// Fallbacks: "Type it" (enter the digits) and "Photo" (a still picture), for phones where live
// video is refused or the code will not read.

const NATIVE_FORMATS = ["ean_13", "ean_8", "upc_a", "upc_e"];
const ZXING_FORMATS = ["EAN13", "EAN8", "UPCA", "UPCE"];
const ZXING_MODULE = "/vendor/zxing-wasm/es/reader/index.js";
const ZXING_WASM = "/vendor/zxing-wasm/reader/zxing_reader.wasm";
const FRAME_INTERVAL_MS = 125;     // about 8 frames a second
// Phone cameras can't focus closer than ~10-15 cm; zooming in lets you hold the phone further
// back, where it can focus. But on many phones zoom only crops and enlarges the picture, so it
// starts at 1x and the scanner remembers the zoom you last chose.
const ZOOM_STEPS = [1, 2, 3];
// Phones have several back cameras (main, ultra-wide, telephoto). "The rear camera" lets the
// browser pick any of them, and the ultra-wide is low in detail and often cannot focus close.
// The camera you pick with 🔄 is remembered on this device.
const CAMERA_KEY = "grocery.scanCamera";
const ZOOM_KEY = "grocery.scanZoom";
const BACK_CAMERA = /back|rear|environment|arrière|hinten|trasera|אחורית/i;
// As much detail as the camera gives, up to 1440p; frames are scaled down before decoding.
const IDEAL_SIZE = { width: 2560, height: 1440 };
const MAX_DECODE_WIDTH = 1920;
const TIP_AFTER_MS = 5000;         // no barcode read for this long: show a tip
const REFOCUS_AFTER_MS = 1500;     // after a tap to focus, back to continuous autofocus
const AGREEING_FRAMES = 2;         // the same code twice in a row before we trust it
// The part of each frame that is decoded: full width, the middle 60% of the height. Wider than the
// guide drawn on screen (the video is cropped to fill the screen), so a barcode near it still reads.
const GUIDE = { width: 1, height: 0.6 };

// ---------------------------------------------------------------- decoding

const digitsOnly = (text) => (text ?? "").replace(/\D/g, "");

// GTIN check digit (EAN-8, UPC-A, EAN-13, GTIN-14): the last digit from the others, weights 3,1,3,…
export function hasValidCheckDigit(code) {
  if (!/^\d{8}$|^\d{12,14}$/.test(code)) return false;
  const digits = [...code].map(Number);
  const check = digits.pop();
  const sum = digits.reverse().reduce((total, d, i) => total + d * (i % 2 === 0 ? 3 : 1), 0);
  return (10 - (sum % 10)) % 10 === check;
}

// A store's own label (weighed or packed in the store): EAN-13 starting with 2.
export const isStoreLabel = (code) => code.length === 13 && code.startsWith("2");

async function nativeDecoder() {
  if (!("BarcodeDetector" in window)) return null;
  const supported = await window.BarcodeDetector.getSupportedFormats().catch(() => []);
  const formats = NATIVE_FORMATS.filter((f) => supported.includes(f));
  if (!formats.includes("ean_13")) return null;
  const detector = new window.BarcodeDetector({ formats });
  return {
    name: "BarcodeDetector",
    async decode(source) {
      const image = source instanceof Blob ? await createImageBitmap(source) : source;
      const [hit] = await detector.detect(image);
      return hit ? digitsOnly(hit.rawValue) : null;
    },
  };
}

// ---------------------------------------------------------------- tilted barcodes (zxing only)
//
// Measured on camera-like test frames: zxing reads a barcode only within ~4° of straight;
// BarcodeDetector reads it at any angle. Estimating the angle and turning the frame straight
// made zxing read all 35 angles from -85° to 85° (sharp frames, bars 3 px or wider).

const MIN_TILT_DEGREES = 3;
const TILT_OFFSETS = [0, 3, -3];   // the estimate is within ~2-4° of the real angle
const TILT_SAMPLE_WIDTH = 320;     // the angle is estimated on a small grey copy
const MIN_EDGE = 40;               // Sobel magnitude below this is noise, not an edge

// The bars' angle from vertical, in degrees (-90..90), or null if the frame has no clear edges.
// The most common edge direction (a histogram weighted by edge strength): the bars outnumber
// the label's outline, which an average would be pulled towards.
export function estimateTilt(source) {
  const W = TILT_SAMPLE_WIDTH;
  const H = Math.max(3, Math.round(source.height * W / source.width));
  const small = document.createElement("canvas");
  small.width = W;
  small.height = H;
  const g = small.getContext("2d", { willReadFrequently: true });
  g.drawImage(source, 0, 0, W, H);
  const rgba = g.getImageData(0, 0, W, H).data;
  const grey = new Float32Array(W * H);
  for (let i = 0; i < W * H; i++) grey[i] = 0.299 * rgba[4 * i] + 0.587 * rgba[4 * i + 1] + 0.114 * rgba[4 * i + 2];
  const bins = new Float32Array(180);
  for (let y = 1; y < H - 1; y++) {
    for (let x = 1; x < W - 1; x++) {
      const i = y * W + x;
      const gx = grey[i - W + 1] + 2 * grey[i + 1] + grey[i + W + 1] - grey[i - W - 1] - 2 * grey[i - 1] - grey[i + W - 1];
      const gy = grey[i + W - 1] + 2 * grey[i + W] + grey[i + W + 1] - grey[i - W - 1] - 2 * grey[i - W] - grey[i - W + 1];
      const strength = Math.hypot(gx, gy);
      if (strength < MIN_EDGE) continue;
      const degrees = ((Math.atan2(gy, gx) * 180 / Math.PI) % 180 + 180) % 180;
      bins[Math.floor(degrees) % 180] += strength;
    }
  }
  const at = (b) => bins[(b + 180) % 180];
  let peak = 0;
  let peakWeight = 0;
  for (let b = 0; b < 180; b++) {
    let weight = 0;
    for (let k = -3; k <= 3; k++) weight += at(b + k);
    if (weight > peakWeight) { peakWeight = weight; peak = b; }
  }
  if (!peakWeight) return null;
  let sum = 0;
  let weight = 0;
  for (let k = -4; k <= 4; k++) { sum += (peak + k + 0.5) * at(peak + k); weight += at(peak + k); }
  const angle = sum / weight;
  return angle > 90 ? angle - 180 : angle;
}

// A copy of `source` turned by `degrees` around its centre (grey where the corners were).
function turned(source, degrees) {
  const out = document.createElement("canvas");
  out.width = source.width;
  out.height = source.height;
  const g = out.getContext("2d", { willReadFrequently: true });
  g.imageSmoothingQuality = "high";
  g.fillStyle = "#808080";
  g.fillRect(0, 0, out.width, out.height);
  g.translate(out.width / 2, out.height / 2);
  g.rotate(degrees * Math.PI / 180);
  g.drawImage(source, -source.width / 2, -source.height / 2);
  return out;
}

const MAX_PHOTO_SIDE = 2000;
async function canvasFromImage(blob) {
  const bitmap = await createImageBitmap(blob);
  const scale = Math.min(1, MAX_PHOTO_SIDE / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  return canvas;
}

let zxingPromise = null;
function zxingDecoder() {
  zxingPromise ??= import(ZXING_MODULE).then((zxing) => {
    // By default the module would fetch its .wasm from a CDN: serve our own copy instead.
    zxing.prepareZXingModule({
      overrides: { locateFile: (path, prefix) => (path.endsWith(".wasm") ? ZXING_WASM : prefix + path) },
    });
    // Also trying a half-size copy reads grainy camera frames: on noised test barcodes, 12 of 12
    // with it against 4 of 12 without (the browser's own BarcodeDetector also read 12).
    const options = {
      formats: ZXING_FORMATS, tryHarder: true, maxNumberOfSymbols: 1,
      tryDownscale: true, downscaleFactor: 2, downscaleThreshold: 200,
    };
    const read = async (canvas) => {
      const pixels = canvas.getContext("2d", { willReadFrequently: true }).getImageData(0, 0, canvas.width, canvas.height);
      const [hit] = await zxing.readBarcodes(pixels, options);
      return hit?.isValid ? digitsOnly(hit.text) : null;
    };
    return {
      name: "zxing-wasm",
      async decode(source) {
        const canvas = source instanceof Blob ? await canvasFromImage(source) : source;
        // ZXing reads 1D barcodes along rows: it fails once one is tilted by more than ~4°.
        // So: as is, then turned straight by the bars' estimated angle (± a little).
        const straight = await read(canvas);
        if (straight) return straight;
        const tilt = estimateTilt(canvas);
        if (tilt === null || Math.abs(tilt) < MIN_TILT_DEGREES) return null;
        for (const offset of TILT_OFFSETS) {
          const code = await read(turned(canvas, -(tilt + offset)));
          if (code) return code;
        }
        return null;
      },
    };
  }).catch((e) => { zxingPromise = null; throw e; });
  return zxingPromise;
}

// The decoder this browser will use. `engine` forces one ("native" or "zxing"), for testing.
export async function getDecoder(engine) {
  if (engine !== "zxing") {
    const native = await nativeDecoder();
    if (native || engine === "native") return native;
  }
  return zxingDecoder();
}

// ---------------------------------------------------------------- overlay

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "class") node.className = v;
    else node.setAttribute(k, v);
  }
  node.append(...children.filter((c) => c != null));
  return node;
}

let current = null;  // one scanner at a time

export function openScanner({ onCode }) {
  current?.close();
  const video = el("video", { playsinline: "", muted: "", autoplay: "" });
  video.muted = true;
  const status = el("div", { class: "scan-status" }, "Starting the camera…");
  const tools = el("div", { class: "scan-tools" });  // camera, zoom and torch, when the camera offers them
  const info = el("div", { class: "scan-info" });     // which camera, its real resolution and zoom range
  const sheet = el("div", { class: "scan-sheet", hidden: "" });
  const typed = el("input", { type: "text", inputmode: "numeric", pattern: "[0-9]*", placeholder: "Barcode digits", autocomplete: "off" });
  const typeForm = el("form", { class: "scan-type", hidden: "", onsubmit: (e) => {
    e.preventDefault();
    const code = digitsOnly(typed.value);
    if (code.length < 6) { status.textContent = "Type the digits under the bars (8 to 13 of them)."; return; }
    typeForm.hidden = true;
    found(code);
  } }, typed, el("button", { type: "submit", class: "primary" }, "Look up"));
  const photo = el("input", { type: "file", accept: "image/*", capture: "environment", hidden: "", onchange: () => {
    const [file] = photo.files;
    photo.value = "";
    if (file) decodePhoto(file);
  } });
  const overlay = el("div", { class: "scanner", role: "dialog", "aria-label": "Scan a barcode" },
    el("div", { class: "scan-view", onclick: (e) => focusAt(e) }, video, el("div", { class: "scan-guide" }), tools, info, status),
    sheet,
    el("div", { class: "scan-actions" },
      el("button", { onclick: () => { typeForm.hidden = !typeForm.hidden; if (!typeForm.hidden) typed.focus(); } }, "⌨︎ Type it"),
      el("button", { onclick: () => photo.click() }, "📷 Photo"),
      el("button", { class: "primary", onclick: () => controller.close() }, "Close")),
    typeForm, photo);
  document.body.append(overlay);
  document.body.classList.add("scanning");

  const canvas = document.createElement("canvas");
  let stream = null;
  let timer = null;
  let paused = false;
  let closed = false;
  let last = null;
  let agreeing = 0;
  let decoderPromise = getDecoder();
  let track = null;
  let capabilities = {};
  let zoom = null;
  let torch = false;
  let tipTimer = null;
  let refocusTimer = null;
  let backCameras = [];  // [{ deviceId, label }], known once the camera is allowed
  let cameraId = localStorage.getItem(CAMERA_KEY);

  const savedZoom = () => Number(localStorage.getItem(ZOOM_KEY)) || 1;

  async function listBackCameras() {
    const devices = (await navigator.mediaDevices.enumerateDevices?.().catch(() => [])) ?? [];
    const cameras = devices.filter((d) => d.kind === "videoinput");
    const backs = cameras.filter((d) => BACK_CAMERA.test(d.label));
    backCameras = (backs.length ? backs : cameras).map((d, i) => ({ deviceId: d.deviceId, label: d.label || `Camera ${i + 1}` }));
  }

  async function switchCamera() {
    if (backCameras.length < 2) return;
    const now = backCameras.findIndex((c) => c.deviceId === track?.getSettings?.().deviceId);
    const next = backCameras[(now + 1) % backCameras.length];
    cameraId = next.deviceId;
    localStorage.setItem(CAMERA_KEY, cameraId);
    stopCamera();
    status.textContent = `Switching to ${next.label}…`;
    await startCamera();
  }

  function showInfo() {
    const settings = track?.getSettings?.() ?? {};
    const index = backCameras.findIndex((c) => c.deviceId === settings.deviceId);
    const zoomRange = capabilities.zoom ? ` · zoom ${capabilities.zoom.min}–${capabilities.zoom.max}×` : "";
    info.textContent = `${track?.label || "camera"}${backCameras.length > 1 ? ` (${index + 1} of ${backCameras.length})` : ""}`
      + ` · ${video.videoWidth}×${video.videoHeight}${zoomRange}`;
  }

  // Whatever this camera can do among focus, zoom and torch (Chrome on Android offers all three;
  // Safari on iPhone some, depending on the version). Anything unsupported is simply skipped.
  async function tuneCamera() {
    track = stream.getVideoTracks()[0];
    capabilities = track.getCapabilities?.() ?? {};
    const advanced = {};
    if (capabilities.focusMode?.includes("continuous")) advanced.focusMode = "continuous";
    if (capabilities.zoom) {
      zoom = Math.min(Math.max(savedZoom(), capabilities.zoom.min), capabilities.zoom.max);
      advanced.zoom = zoom;
    }
    if (Object.keys(advanced).length) await track.applyConstraints({ advanced: [advanced] }).catch(() => {});
    await listBackCameras();
    drawTools();
    showInfo();
  }

  function drawTools() {
    const buttons = [];
    if (backCameras.length > 1) {
      buttons.push(el("button", { title: "Use another back camera", onclick: (e) => { e.stopPropagation(); switchCamera(); } }, "🔄"));
    }
    if (capabilities.zoom) {
      for (const step of ZOOM_STEPS.filter((z) => z >= capabilities.zoom.min && z <= capabilities.zoom.max)) {
        buttons.push(el("button", { class: step === zoom ? "active" : "", onclick: (e) => { e.stopPropagation(); setZoom(step); } }, `${step}×`));
      }
    }
    if (capabilities.torch) {
      buttons.push(el("button", { class: torch ? "active" : "", onclick: (e) => { e.stopPropagation(); setTorch(!torch); } }, "🔦"));
    }
    tools.replaceChildren(...buttons);
  }

  async function setZoom(value) {
    zoom = value;
    localStorage.setItem(ZOOM_KEY, String(value));
    await track?.applyConstraints({ advanced: [{ zoom: value }] }).catch(() => {});
    drawTools();
    showInfo();
  }

  async function setTorch(on) {
    torch = on;
    await track?.applyConstraints({ advanced: [{ torch: on }] }).catch(() => {});
    drawTools();
  }

  // Tap the picture to focus there (where the camera supports a focus point), then back to continuous.
  async function focusAt(event) {
    if (!track || !capabilities.focusMode?.includes("single-shot")) return;
    const box = video.getBoundingClientRect();
    const point = { x: (event.clientX - box.left) / box.width, y: (event.clientY - box.top) / box.height };
    await track.applyConstraints({ advanced: [{ focusMode: "single-shot", pointsOfInterest: [point] }] }).catch(() => {});
    clearTimeout(refocusTimer);
    refocusTimer = setTimeout(() => {
      track?.applyConstraints({ advanced: [{ focusMode: "continuous" }] }).catch(() => {});
    }, REFOCUS_AFTER_MS);
  }

  function armTip() {
    clearTimeout(tipTimer);
    tipTimer = setTimeout(() => {
      if (!paused && stream) {
        status.textContent = "Not reading? Hold the phone 20–30 cm away so the bars look sharp. Avoid glare."
          + (backCameras.length > 1 ? " Blurry or grainy? Try 🔄 another camera." : "");
      }
    }, TIP_AFTER_MS);
  }

  async function startCamera() {
    if (stream || closed) return;
    if (!navigator.mediaDevices?.getUserMedia) {
      status.textContent = "This browser gives no camera access here: use Type it or Photo.";
      return;
    }
    try {
      const size = { width: { ideal: IDEAL_SIZE.width }, height: { ideal: IDEAL_SIZE.height } };
      const chosen = { deviceId: { exact: cameraId }, ...size };
      const anyBack = { facingMode: { ideal: "environment" }, ...size };
      stream = await navigator.mediaDevices.getUserMedia({ video: cameraId ? chosen : anyBack, audio: false })
        .catch((e) => {
          // The remembered camera is gone (another phone, or permissions reset): any back camera.
          if (!cameraId || e.name === "NotAllowedError") throw e;
          cameraId = null;
          localStorage.removeItem(CAMERA_KEY);
          return navigator.mediaDevices.getUserMedia({ video: anyBack, audio: false });
        });
      if (closed) { stopCamera(); return; }
      video.srcObject = stream;
      await video.play().catch(() => {});
      await tuneCamera();
      status.textContent = "Point at the barcode";
      armTip();
      tick();
    } catch (e) {
      status.textContent = e.name === "NotAllowedError"
        ? "Camera access refused: allow it in the browser settings, or use Type it or Photo."
        : "No camera available: use Type it or Photo.";
    }
  }

  function stopCamera() {
    clearTimeout(timer);
    clearTimeout(tipTimer);
    clearTimeout(refocusTimer);
    timer = null;
    track = null;
    torch = false;
    stream?.getTracks().forEach((t) => t.stop());
    stream = null;
    video.srcObject = null;
  }

  // Decode the guide area of the current frame; accept a code once frames agree.
  async function tick() {
    if (closed || paused || !stream) return;
    try {
      if (video.readyState >= 2 && video.videoWidth) {
        const w = Math.round(video.videoWidth * GUIDE.width);
        const h = Math.round(video.videoHeight * GUIDE.height);
        const scale = Math.min(1, MAX_DECODE_WIDTH / w);
        canvas.width = Math.round(w * scale);
        canvas.height = Math.round(h * scale);
        canvas.getContext("2d", { willReadFrequently: true })
          .drawImage(video, (video.videoWidth - w) / 2, (video.videoHeight - h) / 2, w, h, 0, 0, canvas.width, canvas.height);
        const decoder = await decoderPromise;
        const code = await decoder.decode(canvas);
        if (code && code === last) agreeing += 1; else agreeing = code ? 1 : 0;
        last = code;
        if (code && agreeing >= AGREEING_FRAMES) { found(code); return; }
      }
    } catch (e) {
      status.textContent = `The barcode reader failed to start (${e.message}): use Type it.`;
      return;
    }
    timer = setTimeout(tick, FRAME_INTERVAL_MS);
  }

  async function decodePhoto(file) {
    status.textContent = "Reading the photo…";
    try {
      const code = await (await decoderPromise).decode(file);
      if (code) found(code);
      else status.textContent = "No barcode found in the photo: try closer, flat and sharp, or Type it.";
    } catch (e) { status.textContent = `Could not read the photo (${e.message}).`; }
  }

  function found(code) {
    paused = true;
    clearTimeout(timer);
    clearTimeout(tipTimer);
    last = null;
    agreeing = 0;
    navigator.vibrate?.(60);
    status.textContent = `Barcode ${code}`;
    onCode(code, controller);
  }

  const onHidden = () => { if (document.hidden) stopCamera(); else if (!paused) startCamera(); };
  const onNavigate = () => controller.close();
  document.addEventListener("visibilitychange", onHidden);
  window.addEventListener("hashchange", onNavigate);

  const controller = {
    // Show something under the camera (the product found).
    showSheet(node) {
      sheet.replaceChildren(node);
      sheet.hidden = false;
    },
    // Scan the next product.
    resume() {
      sheet.hidden = true;
      sheet.replaceChildren();
      paused = false;
      status.textContent = "Point at the barcode";
      if (stream) { armTip(); tick(); } else startCamera();
    },
    close() {
      if (closed) return;
      closed = true;
      stopCamera();
      overlay.remove();
      document.body.classList.remove("scanning");
      document.removeEventListener("visibilitychange", onHidden);
      window.removeEventListener("hashchange", onNavigate);
      if (current === controller) current = null;
      controller.onClose?.();
    },
    // For tests: decode a still image with this scanner's engine, as Photo does.
    decodePhoto,
    get engine() { return decoderPromise.then((d) => d?.name); },
  };
  current = controller;
  startCamera();
  return controller;
}
