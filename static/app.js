"use strict";
const $ = (id) => document.getElementById(id);
const NS = "http://www.w3.org/2000/svg";
// 12 bo'lak: 8 / 3 / 1, barabandagi 50 / 20 / 3 sovg'aga yaqin nisbat.
const SECTORS = ["free", "discount20", "discount20", "aroma", "discount20", "discount20",
  "aroma", "discount20", "discount20", "aroma", "discount20", "discount20"];
const LABEL = { free: "100%", discount20: "20%", aroma: "Aromat" };
const NOTE = {
  free: "Avtosug‘urta polisi siz uchun bepul.",
  discount20: "Avtosug‘urta polisini 20% arzonroq olasiz.",
  aroma: "Avtomobilingiz uchun xushbo‘y aromat.",
};
const STEP = 360 / SECTORS.length;
const disc = $("disc");

function add(tag, attrs, text) {
  const el = document.createElementNS(NS, tag);
  for (const k in attrs) el.setAttribute(k, attrs[k]);
  if (text) el.textContent = text;
  disc.append(el);
}
const point = (deg, r) => {
  const a = (deg - 90) * Math.PI / 180;
  return `${(r * Math.cos(a)).toFixed(2)} ${(r * Math.sin(a)).toFixed(2)}`;
};
SECTORS.forEach((key, i) => {
  const start = i * STEP;
  const fill = { free: "#d9292f", aroma: "#1b7a5a", discount20: i % 2 ? "#fff8e7" : "#f3e3bd" }[key];
  add("path", { d: `M0 0L${point(start, 194)}A194 194 0 0 1 ${point(start + STEP, 194)}Z`, fill });
  add("text", {
    transform: `rotate(${start + STEP / 2 - 90}) translate(178 0)`,
    "text-anchor": "end", "dominant-baseline": "central",
    fill: key === "discount20" ? "#14241e" : "#fff",
  }, LABEL[key]);
});

function targetAngle(prize) {
  const options = SECTORS.flatMap((k, i) => (k === prize ? [i] : []));
  const i = options[Math.floor(Math.random() * options.length)];
  return 360 - (i + 0.5) * STEP + (Math.random() - 0.5) * STEP * 0.6;
}

async function spinTo(prize) {
  const end = targetAngle(prize);
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  $("wheel").scrollIntoView({ behavior: calm ? "auto" : "smooth", block: "start" });
  disc.style.transform = `rotate(${end}deg)`;
  if (calm) return;
  const animation = disc.animate(
    [{ transform: "rotate(0deg)" }, { transform: `rotate(${end + 2160}deg)` }],
    { duration: 5500, easing: "cubic-bezier(.12,.7,.1,1)" });
  // Sahifa fonda qolsa ham natija albatta ko'rsatiladi.
  await Promise.race([animation.finished, new Promise((r) => setTimeout(r, 6500))]);
}

function showResult(data) {
  $("prize").textContent = data.title;
  $("note").textContent = NOTE[data.prize];
  $("code").textContent = data.code;
  $("form").hidden = $("soldout").hidden = true;
  $("result").hidden = false;
}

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
  setError("insurance_end", "");
});

$("form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const fields = ["phone", "plate", "insurance_end", "consent"];
  [...fields, "form"].forEach((f) => setError(f, ""));
  const button = $("submit");
  button.disabled = true;
  try {
    const res = await fetch("/api/spin", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        phone: $("phone").value, plate: $("plate").value,
        insurance_end: $("insurance_end").value,
        uninsured: $("uninsured").checked, consent: $("consent").checked,
      }),
    });
    const data = await res.json();
    if (res.ok) {
      try { localStorage.setItem("sovga", JSON.stringify(data)); } catch { /* xotira yopiq */ }
      button.textContent = "Baraban aylanmoqda…";
      await spinTo(data.prize);
      showResult(data);
      $("result").focus({ preventScroll: true });
      $("result").scrollIntoView({ behavior: "smooth", block: "nearest" });
    } else if (data.sold_out) {
      $("form").hidden = true;
      $("soldout").hidden = false;
    } else if (data.errors) {
      fields.forEach((f) => setError(f, data.errors[f]));
      $(fields.find((f) => data.errors[f])).focus();
    } else {
      setError("form", data.error);
    }
  } catch {
    setError("form", "Internet aloqasini tekshirib, qayta bosing.");
  } finally {
    button.disabled = false;
  }
});

try {
  const saved = JSON.parse(localStorage.getItem("sovga"));
  if (saved && NOTE[saved.prize]) {
    disc.style.transform = `rotate(${targetAngle(saved.prize)}deg)`;
    showResult(saved);
  }
} catch { /* saqlangan natija yo'q */ }
