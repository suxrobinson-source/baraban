"use strict";
const $ = (id) => document.getElementById(id);
const gift = $("gift");
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const CARD = { free: ["100%", "chegirma"], discount20: ["20%", "chegirma"], voucher: ["35 000", "so‘mlik vaucher"], aroma: ["Aromat", "mashinangizga"] };
const NOTE = {
  free: "1 yillik cheklangan polis bepul. Yuk mashinasida 160 000 so‘mdan ortig‘i sizdan.",
  discount20: "Avtosug‘urta polisini 20% arzonroq olasiz.",
  voucher: "Avtosug‘urta xarid qilsangiz, 35 000 so‘m chegiriladi. Naqd pulga almashtirilmaydi.",
  aroma: "Avtomobilingiz uchun bepul xushbo‘ylantiruvchi aromat.",
};
const wait = (ms) => new Promise((r) => setTimeout(r, calm ? 0 : ms));
let won = null; // server bergan sovg'a
let opened = false;

function remember() {
  try { localStorage.setItem("sovga", JSON.stringify(won)); } catch { /* xotira yopiq */ }
}

// Quti sekin buriladi; ochilganda silliq to'xtab, mijozga qaraydi.
const cube = $("cube");
const REST = "rotateX(-20deg) rotateY(-30deg)";
const view = (y) => ({ transform: `rotateX(-20deg) rotateY(${y}deg)` });
let sway = null;

function startSway() {
  if (calm || sway || opened) return;
  sway = cube.animate([view(-30), view(-18), view(-30), view(-42), view(-30)],
    { duration: 5600, iterations: Infinity, easing: "ease-in-out" });
}

function stopSway() {
  const now = getComputedStyle(cube).transform;
  if (sway) sway.cancel();
  sway = null;
  cube.style.transform = "";
  if (calm) return;
  const turn = (deg, y) => ({ transform: `translateY(${y}px) rotateX(-20deg) rotateY(-30deg) rotateZ(${deg}deg)` });
  cube.animate([{ transform: now }, turn(-5, 0), turn(5, -14), turn(-4, 0), turn(3, -8), { transform: REST }],
    { duration: 750, easing: "ease-in-out" });
}

// --- Scroll: matnlar yonimizdan uchib o'tadi, quti aylanib tushib qo'nadi ---
const story = $("story");
const clamp = (v) => Math.min(1, Math.max(0, v));
const part = (p, from, to) => clamp((p - from) / (to - from));
const ease = (t) => 1 - (1 - t) ** 3;
const scene = document.querySelector(".scene");
const trees = document.querySelectorAll(".scene .tree");
const lines = story ? [...$("say1").querySelectorAll("h1 span, p")] : [];
let landed = false;

function clearLanding() {
  cube.style.transform = "";
  trees.forEach((t) => { t.style.transform = ""; });
  $("box").style.pointerEvents = "";
}

function onScroll() {
  if (!story || story.hidden) return;
  const vh = innerHeight;
  const p = clamp(-story.getBoundingClientRect().top / (story.offsetHeight - vh));
  lines.forEach((el, i) => {
    const t = part(p, 0.04 + i * 0.05, 0.4 + i * 0.05);
    el.style.transform = `perspective(700px) translateZ(${t * t * 620}px) rotateX(${t * 24}deg)`;
    el.style.opacity = 1 - part(t, 0.5, 0.95);
  });
  $("say1").style.visibility = p > 0.62 ? "hidden" : "";
  const enter = ease(part(p, 0.46, 0.76));
  $("say2").style.transform = `translateZ(${(enter - 1) * 900}px) rotateX(${(1 - enter) * -30}deg)`;
  $("say2").style.opacity = enter;
  $("peek").style.transform = `translateY(${part(p, 0, 0.3) * 130}%)`;
  document.querySelector(".fl").style.transform = `translateX(${-p * 70}%) scale(${1 + p * 0.7})`;
  document.querySelector(".fr").style.transform = `translateX(${p * 70}%) scale(${1 + p * 0.7})`;

  document.querySelector(".cards").classList.toggle("in",
    document.querySelector(".cards").getBoundingClientRect().top < vh * 0.86);

  if (opened) return;
  const r = gift.getBoundingClientRect();
  const q = clamp((vh - r.top) / Math.min(r.height, vh * 0.8));
  if (q === 1) {
    if (!landed) {
      landed = true;
      clearLanding();
      scene.animate([{ transform: "none" }, { transform: "scale(1.07,.9)" }, { transform: "scale(.97,1.05)" }, { transform: "none" }],
        { duration: 480, easing: "ease-out" });
      startSway();
    }
    return;
  }
  landed = false;
  if (sway) { sway.cancel(); sway = null; }
  const left = 1 - q;
  $("box").style.pointerEvents = "none";
  const k = 1 - left * 0.55;
  cube.style.transform = `translateY(${-left * vh * 0.55}px) scale3d(${k},${k},${k}) rotateX(${-20 - left * 50}deg) rotateY(${-30 - left * 560}deg)`;
  trees.forEach((t) => {
    t.style.transformOrigin = "50% 100%";
    t.style.transform = `scale(${clamp(q * 1.6 - 0.6)})`;
  });
}

// Tugma bosilsa, sahifa sekin qutigacha o'zi suriladi; mijoz tegsa, darhol to'xtaydi.
function rideToBox() {
  const from = scrollY;
  const to = gift.getBoundingClientRect().bottom + scrollY - innerHeight + 12;
  const start = performance.now();
  let stop = false;
  const cancel = () => { stop = true; };
  const events = ["wheel", "touchstart", "keydown"];
  events.forEach((e) => addEventListener(e, cancel, { once: true, passive: true }));
  requestAnimationFrame(function step(now) {
    const t = clamp((now - start) / 3400);
    if (!stop) scrollTo(0, from + (to - from) * (t < 0.5 ? 2 * t * t : 1 - (2 - 2 * t) ** 2 / 2));
    if (!stop && t < 1) requestAnimationFrame(step);
    else events.forEach((e) => removeEventListener(e, cancel));
  });
}

// Mijoz 3 soniya kutib qolsa, sahifa o'zi biroz pastga siljib qaytadi: davomi borligi ko'rinadi.
function nudge() {
  let tries = 0;
  let timer = 0;
  const events = ["wheel", "touchstart", "pointerdown", "keydown"];
  const stop = () => {
    tries = 9;
    clearTimeout(timer);
    events.forEach((e) => removeEventListener(e, stop));
  };
  events.forEach((e) => addEventListener(e, stop, { passive: true }));
  const go = () => {
    if (tries >= 3 || opened || scrollY > 4) return stop();
    tries += 1;
    const start = performance.now();
    requestAnimationFrame(function step(now) {
      if (tries >= 9) return;
      const t = clamp((now - start) / 1500);
      scrollTo(0, Math.sin(t * Math.PI) * innerHeight * 0.2);
      if (t < 1) requestAnimationFrame(step);
      else timer = setTimeout(go, 4000);
    });
  };
  timer = setTimeout(go, 3000);
}

function snow() {
  const c = $("snow");
  const g = c.getContext("2d");
  const flakes = Array.from({ length: 45 }, () => ({ x: Math.random(), y: Math.random(), z: 0.3 + Math.random() * 0.7 }));
  let last = scrollY;
  let running = false;
  const size = () => { c.width = c.offsetWidth; c.height = c.offsetHeight; };
  size();
  addEventListener("resize", size);
  function frame() {
    if (!running) return;
    const move = (scrollY - last) / c.height;
    last = scrollY;
    g.clearRect(0, 0, c.width, c.height);
    g.fillStyle = "#fff";
    for (const f of flakes) {
      f.y = (f.y + 0.0016 * f.z - move * f.z * 0.5 + 2) % 1;
      f.x = (f.x + Math.sin(f.y * 9 + f.z * 20) * 0.0005 + 1) % 1;
      g.globalAlpha = f.z * 0.75;
      g.beginPath(); g.arc(f.x * c.width, f.y * c.height, f.z * 3.4, 0, 7); g.fill();
    }
    requestAnimationFrame(frame);
  }
  new IntersectionObserver(([e]) => {
    const start = e.isIntersecting && !running;
    running = e.isIntersecting;
    last = scrollY;
    if (start) requestAnimationFrame(frame);
  }).observe(c);
}

function startStory() {
  if (!story || calm) { startSway(); return; }
  document.body.classList.add("motion");
  let queued = false;
  const queue = () => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; onScroll(); });
  };
  addEventListener("scroll", queue, { passive: true });
  addEventListener("resize", queue);
  $("cue").addEventListener("click", rideToBox);
  $("peek").addEventListener("click", rideToBox);
  nudge();
  snow();
  onScroll();
}

function confetti() {
  const colors = ["#feb81c", "#ffffff", "#ffd878", "#7fd6ae"];
  for (let i = 0; i < 36 && !calm; i++) {
    const bit = document.createElement("i");
    bit.className = "confetti";
    bit.style.background = colors[i % colors.length];
    gift.append(bit);
    const x = (Math.random() - 0.5) * 340;
    const up = -120 - Math.random() * 130;
    bit.animate([
      { transform: "translate(0,0)", opacity: 1 },
      { transform: `translate(${x * 0.8}px,${up}px) rotate(300deg)`, opacity: 1, offset: 0.4 },
      { transform: `translate(${x}px,190px) rotate(800deg)`, opacity: 0 },
    ], { duration: 1500 + Math.random() * 900, easing: "ease-out" });
    setTimeout(() => bit.remove(), 2500);
  }
}

function toGift() {
  gift.scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
}

async function openBox() {
  if (opened) return;
  opened = true;
  $("box").disabled = true;
  $("hint").textContent = "";
  clearLanding();
  stopSway();
  await wait(700);
  gift.classList.add("open");
  confetti();
  await wait(1200);
  $("form").hidden = $("panel").hidden = false;
  $("congrats").focus({ preventScroll: true });
  toGift();
}
$("box").addEventListener("click", openBox);

async function reveal() {
  opened = true;
  $("box").disabled = true;
  $("hint").textContent = "";
  $("form").hidden = $("soldout").hidden = true;
  [$("card-big").textContent, $("card-small").textContent] = CARD[won.prize];
  $("prize").textContent = won.title;
  $("note").textContent = NOTE[won.prize];
  $("code").textContent = won.code;
  gift.classList.add("open", "reveal");
  await wait(1300);
  $("result").hidden = $("panel").hidden = false;
}

const logo = new Image();
if (document.body.dataset.logo) logo.src = document.body.dataset.logo;

function drawTicket() {
  const c = document.createElement("canvas");
  c.width = 1080; c.height = 1350;
  const g = c.getContext("2d");
  const css = getComputedStyle(document.documentElement);
  const color = (n) => css.getPropertyValue(n).trim();
  const text = (s, y, size, fill, weight = 700) => {
    do { g.font = `${weight} ${size}px "Segoe UI", Roboto, system-ui, sans-serif`; size -= 4; }
    while (g.measureText(s).width > 860 && size > 20);
    g.fillStyle = fill;
    g.fillText(s, 540, y);
  };
  g.fillStyle = color("--green"); g.fillRect(0, 0, 1080, 1350);
  // Pastdagi archalar
  for (const [x, k] of [[120, 1.1], [330, 0.7], [760, 0.75], [960, 1.15]]) {
    g.fillStyle = "#2fa574";
    for (const [top, w, h] of [[-300, 70, 110], [-230, 105, 130], [-140, 140, 150]]) {
      g.beginPath(); g.moveTo(x, 1340 + top * k);
      g.lineTo(x + w * k, 1340 + (top + h) * k); g.lineTo(x - w * k, 1340 + (top + h) * k); g.fill();
    }
  }
  g.textAlign = "center";
  const hasLogo = logo.complete && logo.naturalWidth > 0;
  if (hasLogo) g.drawImage(logo, 475, 30, 130, 130);
  text(document.body.dataset.brand, hasLogo ? 218 : 150, 52, "#fff");
  g.fillStyle = color("--cream"); g.beginPath(); g.roundRect(70, 250, 940, 790, 44); g.fill();
  text("Yangi yil sovg‘asi", 345, 48, color("--ink"), 600);
  text(won.title, 490, 116, color("--green"), 800);
  NOTE[won.prize].split(". ").forEach((line, i) => text(line, 562 + i * 48, 38, color("--ink"), 400));
  text("Sovg‘a kodi", 700, 42, color("--ink"), 600);
  text(won.code, 820, 112, color("--ink"), 800);
  if (won.plate) text("Avtoraqam: " + won.plate, 930, 46, color("--ink"), 600);
  if (document.body.dataset.contact) text(document.body.dataset.contact, 1130, 52, color("--gold"));
  return c;
}

$("save").addEventListener("click", async () => {
  const canvas = drawTicket();
  // Instagram ichidagi brauzer yuklab olishni to'sishi mumkin, shuning uchun rasm sahifada ham chiqadi.
  $("ticket").src = canvas.toDataURL("image/png");
  $("ticket").hidden = false;
  $("save-hint").textContent = "Rasm saqlanmasa, uni bosib turing yoki ekranni skrinshot qiling.";
  const blob = await new Promise((r) => canvas.toBlob(r, "image/png"));
  const file = new File([blob], `sovga-${won.code}.png`, { type: "image/png" });
  if (matchMedia("(pointer: coarse)").matches && navigator.canShare?.({ files: [file] })) {
    try { await navigator.share({ files: [file] }); return; } catch (e) { if (e.name === "AbortError") return; }
  }
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = file.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
});

function setError(name, message) {
  $("e-" + name).textContent = message || "";
  const input = $(name);
  if (!input) return;
  input.setAttribute("aria-invalid", String(Boolean(message)));
  (input.closest(".phone, .plate") || input).classList.toggle("bad", Boolean(message));
}

$("phone").addEventListener("input", (e) => {
  let d = e.target.value.replace(/\D/g, "");
  if (d.length > 9 && d.startsWith("998")) d = d.slice(3);
  d = d.slice(0, 9);
  // Matn o'rtasi tahrirlanayotganda kursorni sakratmaymiz.
  if (e.target.selectionStart === e.target.value.length) {
    e.target.value = [d.slice(0, 2), d.slice(2, 5), d.slice(5, 7), d.slice(7)].filter(Boolean).join(" ");
  }
});
$("uninsured").addEventListener("change", (e) => {
  $("insurance_end").disabled = e.target.checked;
});

$("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fields = ["phone", "plate"];
  [...fields, "form"].forEach((f) => setError(f, ""));
  const button = $("submit");
  button.disabled = true;
  try {
    let res, data;
    try {
      res = await fetch("/api/spin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          phone: $("phone").value, plate: $("plate").value,
          insurance_end: $("insurance_end").value,
          uninsured: $("uninsured").checked,
        }),
      });
      data = await res.json();
    } catch {
      setError("form", res ? "Serverda xato yuz berdi. Birozdan keyin qayta bosing."
        : "Internet aloqasini tekshirib, qayta bosing.");
      return;
    }
    if (res.ok) {
      won = { ...data, plate: $("plate").value.trim().toUpperCase() };
      remember();
      $("panel").hidden = true;
      toGift();
      await reveal();
      confetti();
      $("result").focus({ preventScroll: true });
      toGift();
    } else if (data.sold_out) {
      $("form").hidden = true;
      $("box").disabled = true;
      $("hint").textContent = "";
      $("soldout").hidden = false;
    } else if (data.errors) {
      fields.forEach((f) => setError(f, data.errors[f]));
      $(fields.find((f) => data.errors[f])).focus();
    } else {
      setError("form", data.error);
    }
  } finally {
    button.disabled = false;
  }
});

try {
  const saved = JSON.parse(localStorage.getItem("sovga"));
  if (saved && NOTE[saved.prize]) {
    won = saved;
    if (story) story.hidden = true;
    reveal();
  }
} catch { /* saqlangan natija yo'q */ }
if (!won) startStory();
