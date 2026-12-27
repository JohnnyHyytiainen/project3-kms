// graph.js - ritar nätet på första sidan
// Kod: Engelska
// Kommentarer: Svenska
//
// Streamlit anropar render() med datan ur web.json och elementet att rita i.
// Allt körs i besökarens webbläsare, servern skickar bara filerna.

const COLORS = {
  course: "#f1e9d6", code: "#3df5c4", data: "#27c8ff", pipe: "#ff3fa4",
  ops: "#ffb23e", ai: "#a274ff", viz: "#ff6f61",
};
// Neonens styrka: 1 är full styrka
const NEON = 0.87;
// Nodernas storlek: 1 är grundstorleken, 1.05 är fem procent större
const COURSE_SIZE = 1.10;
const TOPIC_SIZE = 1.05;
const GROUPS = {
  code: "Programming", data: "Databases", pipe: "Pipelines",
  ops: "Cloud & tools", ai: "AI", viz: "Visualization",
};
const FONT = '"Chakra Petch", "Segoe UI", sans-serif';
const rgba = (hex, a) => {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${a})`;
};
const dim = (hex) => "#" + [1, 3, 5].map((i) => Math.round(parseInt(hex.slice(i, i + 2), 16) * NEON).toString(16).padStart(2, "0")).join("");

export default function render({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector(".web");
  // Streamlit anropar render() igen vid varje körning, nätet byggs bara en gång
  if (root.dataset.ready) return;
  root.dataset.ready = "1";
  const canvas = root.querySelector("canvas");
  const bubble = root.querySelector(".bubble");
  const legend = root.querySelector(".legend");
  const ctx = canvas.getContext("2d");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ===== 1: Noder och kanter ur datan =====
  const nodes = [];
  const byId = {};
  const add = (n) => { nodes.push(n); byId[n.id] = n; };
  data.courses.forEach((c, i) => {
    const a = (i / data.courses.length) * Math.PI * 2 - Math.PI / 2;
    add({ ...c, kind: "course", color: COLORS.course, r: (7 + Math.sqrt(c.files) * 0.55) * COURSE_SIZE, a });
  });
  data.topics.forEach((t) => {
    const links = data.links.filter((l) => l.to === t.id).length;
    add({ ...t, kind: "topic", color: COLORS[t.group], r: (3.5 + Math.sqrt(links) * 1.5) * TOPIC_SIZE });
  });
  const edges = data.links.map((l, i) => {
    const s = byId[l.from], t = byId[l.to], shared = t.kind === "course";
    return { s, t, shared, files: l.files, share: shared ? 0 : l.files / s.files, color: t.color, bend: ((i % 5) - 2) * 0.07 };
  });
  nodes.forEach((n) => { n.paint = dim(n.color); });
  edges.forEach((e) => { e.paint = dim(e.color); });
  nodes.forEach((n) => { n.near = new Set([n]); });
  edges.forEach((e) => { e.s.near.add(e.t); e.t.near.add(e.s); });
  nodes.forEach((n, i) => {
    n.phase = i * 2.4;
    // Allt börjar bakom loggan och växer ut därifrån
    n.x = Math.cos(n.a ?? i) * 8; n.y = Math.sin(n.a ?? i) * 8; n.vx = n.vy = 0;
  });

  let W = 0, H = 0, dpr = 1;
  const cam = { x: 0, y: 0, k: 1 }, aim = { x: 0, y: 0, k: 1 };
  let heat = 1, seal = 1, hover = null, picked = null, drag = null;

  // ===== 2: Krafterna =====
  function step() {
    // Ellipsen följer fönstrets form, loggan har en egen fri yta i mitten
    const rx = W * 0.29, ry = H * 0.3;
    for (const n of nodes) {
      if (n.kind === "course") {
        n.vx += (Math.cos(n.a) * rx - n.x) * 0.02 * heat;
        n.vy += (Math.sin(n.a) * ry - n.y) * 0.02 * heat;
      } else {
        const d = Math.hypot(n.x / (W * 0.455), n.y / (H * 0.43)) || 0.01;
        n.vx += (n.x / d - n.x) * 0.02 * heat; n.vy += (n.y / d - n.y) * 0.02 * heat;
      }
    }
    for (const e of edges) {
      if (e.shared) continue;
      const dx = e.s.x - e.t.x, dy = e.s.y - e.t.y, f = 0.0035 * heat * (0.4 + e.share);
      e.t.vx += dx * f; e.t.vy += dy * f;
    }
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j];
      // Avståndet räknas bredare än högt, så att namnen får plats bredvid varandra
      const wx = (a.w + b.w) / 2 + 12, wy = 32;
      const dx = b.x - a.x || 0.1, dy = b.y - a.y || 0.1;
      const q = Math.hypot(dx / wx, dy / wy);
      if (q < 1.25) {
        const f = (1.25 - q) * 1.5 * Math.max(heat, 0.25);
        a.vx -= (dx / wx / q) * f; a.vy -= (dy / wy / q) * f; b.vx += (dx / wx / q) * f; b.vy += (dy / wy / q) * f;
      }
    }
    for (const n of nodes) {
      const lx = logo.w / 2 + n.w / 2 + 6, ly = logo.h / 2 + 24, q = Math.hypot(n.x / lx, n.y / ly) || 0.01;
      if (q < 1) { n.vx += (n.x / q) * (1 - q) * 0.03; n.vy += (n.y / q) * (1 - q) * 0.03; }
      if (n === drag) { n.vx = n.vy = 0; continue; }
      n.vx *= 0.84; n.vy *= 0.84;
      n.x += n.vx; n.y += n.vy;
      const mx = W / 2 - n.w / 2 - 8;
      n.x = Math.max(-mx, Math.min(mx, n.x)); n.y = Math.max(-H / 2 + 26, Math.min(H / 2 - 48, n.y));
    }
    heat = Math.max(0.02, heat * 0.992);
  }

  // ===== 3: Ritningen =====
  const logo = new Image();
  logo.w = logo.h = 0;
  logo.onload = resize;
  logo.src = data.logo;
  const glow = {};
  for (const [name, full] of Object.entries(COLORS)) {
    const color = dim(full);
    // Skenet ritas en gång per färg och återanvänds
    const c = document.createElement("canvas"); c.width = c.height = 128;
    const g = c.getContext("2d"), grad = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    grad.addColorStop(0, rgba(color, 0.65)); grad.addColorStop(0.3, rgba(color, 0.19)); grad.addColorStop(1, rgba(color, 0));
    g.fillStyle = grad; g.fillRect(0, 0, 128, 128); glow[name] = c;
  }
  const pos = (n, t) => still ? [n.x, n.y] : [n.x + Math.sin(t / 1900 + n.phase) * 3, n.y + Math.cos(t / 2300 + n.phase) * 3];
  function curve(e, t) {
    const [x1, y1] = pos(e.s, t), [x2, y2] = pos(e.t, t);
    return [x1, y1, (x1 + x2) / 2 - (y2 - y1) * e.bend, (y1 + y2) / 2 + (x2 - x1) * e.bend, x2, y2];
  }
  const at = ([x1, y1, cx, cy, x2, y2], p) => {
    const q = 1 - p;
    return [q * q * x1 + 2 * q * p * cx + p * p * x2, q * q * y1 + 2 * q * p * cy + p * p * y2];
  };

  function draw(t) {
    if (!root.isConnected) return;
    // Nätet står stilla medan en bubbla är öppen
    if (!still && !(picked && !drag && heat < 0.2)) step();
    for (const k of ["x", "y", "k"]) cam[k] += (aim[k] - cam[k]) * (still || Math.abs(aim[k] - cam[k]) < 0.002 ? 1 : 0.09);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);
    const mid = ctx.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, W * 0.5);
    mid.addColorStop(0, "rgba(118,48,190,.30)"); mid.addColorStop(0.45, "rgba(60,24,110,.14)"); mid.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = mid; ctx.fillRect(0, 0, W, H);
    ctx.translate(W / 2, H / 2); ctx.scale(cam.k, cam.k); ctx.translate(-cam.x, -cam.y);

    const focus = picked || hover;
    const litNode = (n) => !focus || (focus.s ? n === focus.s || n === focus.t : focus.near.has(n));
    const litEdge = (e) => focus && (focus.s ? e === focus : e.s === focus || e.t === focus);

    // Trådarna från loggan till varje kurs
    ctx.globalCompositeOperation = "lighter";
    for (const n of nodes) if (n.kind === "course") {
      const [x, y] = pos(n, t);
      ctx.strokeStyle = rgba(COLORS.course, focus ? 0.05 : 0.13); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(x, y); ctx.stroke();
    }
    edges.forEach((e, i) => {
      const c = curve(e, t), lit = litEdge(e);
      const base = e.shared ? 0.2 : 0.36 + e.share * 0.5;
      ctx.beginPath(); ctx.moveTo(c[0], c[1]); ctx.quadraticCurveTo(c[2], c[3], c[4], c[5]);
      ctx.setLineDash(e.shared ? [3, 6] : []);
      if (lit || (!focus && e.share > 0.15)) {
        ctx.strokeStyle = rgba(e.paint, lit ? 0.28 : 0.12); ctx.lineWidth = lit ? 9 : 6; ctx.stroke();
      }
      ctx.strokeStyle = rgba(e.paint, lit ? 0.95 : focus ? 0.05 : base);
      ctx.lineWidth = lit ? 2 : 1 + e.share * 2; ctx.stroke();
      // Ljuspunkter som vandrar längs kanten
      if (!still && !e.shared && (lit || (!focus && i % 3 === 0))) {
        const p = (t / (3800 + (i % 7) * 600) + i * 0.37) % 1, [x, y] = at(c, p), s = lit ? 16 : 11;
        ctx.globalAlpha = Math.sin(p * Math.PI); ctx.drawImage(glow[e.t.group], x - s / 2, y - s / 2, s, s); ctx.globalAlpha = 1;
      }
    });
    ctx.setLineDash([]);
    for (const n of nodes) {
      const [x, y] = pos(n, t), s = n.r * (n === focus ? 9 : 6);
      ctx.globalAlpha = litNode(n) ? (n.kind === "course" ? 0.55 : 0.9) : 0.08;
      ctx.drawImage(glow[n.kind === "course" ? "course" : n.group], x - s / 2, y - s / 2, s, s);
    }
    ctx.globalCompositeOperation = "source-over";

    // Sigillet tonar bort när en nod eller kant är i fokus
    seal += ((focus ? 0.32 : 1) - seal) * (still ? 1 : 0.12);
    ctx.globalAlpha = seal;
    if (logo.w) ctx.drawImage(logo, -logo.w / 2, -logo.h / 2, logo.w, logo.h);

    ctx.textAlign = "center"; ctx.textBaseline = "top"; ctx.lineJoin = "round";
    for (const n of nodes) {
      const [x, y] = pos(n, t), course = n.kind === "course";
      ctx.globalAlpha = litNode(n) ? 1 : 0.16;
      ctx.beginPath(); ctx.arc(x, y, n.r, 0, 7);
      if (course) { ctx.fillStyle = "#0b0912"; ctx.fill(); ctx.strokeStyle = n.paint; ctx.lineWidth = 2; ctx.stroke();
        ctx.beginPath(); ctx.arc(x, y, n.r * 0.38, 0, 7); ctx.fillStyle = n.paint; ctx.fill();
      } else { ctx.fillStyle = n.paint; ctx.fill(); }
      ctx.font = `${course ? 700 : 500} ${course ? 14 : 12.5}px ${FONT}`;
      ctx.strokeStyle = "rgba(9,7,16,.9)"; ctx.lineWidth = 4;
      ctx.strokeText(n.name, x, y + n.r + 4);
      ctx.fillStyle = course ? COLORS.course : "#d9d3ea"; ctx.fillText(n.name, x, y + n.r + 4);
    }
    ctx.globalAlpha = 1;
    if (picked) place();
    requestAnimationFrame(draw);
  }

  // ===== 4: Bubblan =====
  const el = (tag, cls, text) => { const x = document.createElement(tag); if (cls) x.className = cls; if (text) x.textContent = text; return x; };
  // Knappen skickar ämnet och kurserna till Python, som öppnar frågevyn
  function askButton(label, topic, courses) {
    const b = el("button", "ask", label);
    b.onclick = () => setTriggerValue("ask", { topic, courses: courses.map((c) => c.id) });
    bubble.append(b);
  }
  // Kameran ramar in noderna, med plats för bubblan bredvid
  function frame(group) {
    const xs = group.map((n) => n.x), ys = group.map((n) => n.y);
    const x1 = Math.min(...xs), x2 = Math.max(...xs), y1 = Math.min(...ys), y2 = Math.max(...ys);
    aim.x = (x1 + x2) / 2; aim.y = (y1 + y2) / 2;
    aim.k = Math.max(0.8, Math.min(1.35, (W - 640) / (x2 - x1 + 1), (H - 200) / (y2 - y1 + 1)));
  }
  function open(item) {
    picked = item; bubble.replaceChildren();
    if (!item) { aim.x = aim.y = 0; aim.k = 1; bubble.hidden = true; return; }
    bubble.style.setProperty("--c", item.color);
    if (item.s) {
      const { s, t } = item;
      bubble.append(el("h3", "", `${s.name} + ${t.name}`));
      bubble.append(el("p", "num", item.shared
        ? `${item.files} shared lessons and files`
        : `${item.files} of ${s.files} files in the course mention it`));
      bubble.append(el("p", "", item.shared ? "The same material is used in both courses." : t.about));
      if (item.shared) askButton("Ask about these courses", null, [s, t]);
      else askButton(`Ask about ${t.name} in this course`, t.name, [s]);
      frame([s, t]);
    } else {
      const links = edges.filter((e) => !e.shared && (e.s === item || e.t === item)).sort((a, b) => b.files - a.files);
      const course = item.kind === "course";
      bubble.append(el("h3", "", item.name));
      bubble.append(el("p", "num", course ? `${item.files} files, ${links.length} topics` : `${GROUPS[item.group]}, in ${links.length} ${links.length === 1 ? "course" : "courses"}`));
      if (item.about) bubble.append(el("p", "", item.about));
      const list = el("ul");
      links.slice(0, 5).forEach((e) => {
        const other = course ? e.t : e.s, li = el("li"), b = el("button", "", other.name);
        b.style.setProperty("--c", other.color); b.onclick = () => open(other);
        li.append(b, el("span", "", `${e.files} files`)); list.append(li);
      });
      bubble.append(list);
      if (course) askButton("Ask about this course", null, [item]);
      else askButton(`Ask about ${item.name}`, item.name, []);
      frame([...item.near]);
    }
    bubble.hidden = false;
  }
  // Bubblan följer nodens viloläge, så att knappen ligger still under musen
  function place() {
    const sx = (n) => (n.x - cam.x) * cam.k + W / 2, sy = (n) => (n.y - cam.y) * cam.k + H / 2;
    const w = bubble.offsetWidth, h = bubble.offsetHeight, ends = picked.s ? [picked.s, picked.t] : [picked];
    // Ytan som noderna och deras namn tar upp, bubblan ställs utanför den
    const left = Math.min(...ends.map((n) => sx(n) - (n.w / 2) * cam.k)) - 14 - w;
    const right = Math.max(...ends.map((n) => sx(n) + (n.w / 2) * cam.k)) + 14;
    const low = Math.max(...ends.map(sy)) + 44;
    let x = right, y = ends.reduce((sum, n) => sum + sy(n), 0) / ends.length - h / 2;
    if (picked.s && Math.abs(sx(ends[0]) - sx(ends[1])) > Math.abs(sy(ends[0]) - sy(ends[1])) && low + h < H) {
      // En liggande kant får bubblan under sig
      x = (sx(ends[0]) + sx(ends[1]) - w) / 2; y = low;
    } else {
      // Annars den sida där grannarna inte är
      const mean = picked.s ? 0 : [...picked.near].reduce((sum, n) => sum + n.x - picked.x, 0);
      if ((mean > 0 && left > 10) || right + w > W - 10) x = left;
    }
    const inside = (v, size, max) => Math.round(Math.max(10, Math.min(max - size - 10, v)));
    bubble.style.transform = `translate(${inside(x, w, W)}px,${inside(y, h, H)}px)`;
  }

  // ===== 5: Musen och tangentbordet =====
  const mouse = (ev) => { const b = canvas.getBoundingClientRect(); return [(ev.clientX - b.left - W / 2) / cam.k + cam.x, (ev.clientY - b.top - H / 2) / cam.k + cam.y]; };
  function hit([mx, my]) {
    const n = nodes.find((n) => Math.hypot(n.x - mx, n.y - my) < n.r + 7 || (Math.abs(n.x - mx) < n.w / 2 && my > n.y && my < n.y + n.r + 20));
    if (n) return n;
    let best = null, near = 7;
    for (const e of edges) {
      const c = curve(e, performance.now());
      for (let p = 0.06; p < 0.95; p += 0.04) { const [x, y] = at(c, p), d = Math.hypot(x - mx, y - my); if (d < near) { near = d; best = e; } }
    }
    return best;
  }
  let from = null;
  canvas.onpointerdown = (ev) => { from = [ev.clientX, ev.clientY]; const h = hit(mouse(ev)); if (h && !h.s) { drag = h; canvas.setPointerCapture(ev.pointerId); } };
  canvas.onpointermove = (ev) => {
    const m = mouse(ev);
    if (drag && from && Math.hypot(ev.clientX - from[0], ev.clientY - from[1]) > 5) { [drag.x, drag.y] = m; heat = Math.max(heat, 0.12); return; }
    hover = hit(m); canvas.style.cursor = hover ? "pointer" : "default";
  };
  canvas.onpointerup = (ev) => {
    const moved = from && Math.hypot(ev.clientX - from[0], ev.clientY - from[1]) > 5;
    drag = null; from = null;
    if (!moved) open(hit(mouse(ev)));
  };
  canvas.onpointerleave = () => { hover = null; };
  root.onkeydown = (ev) => { if (ev.key === "Escape") open(null); };

  for (const [key, label] of Object.entries(GROUPS)) { const s = el("span", "", label); s.style.setProperty("--c", COLORS[key]); legend.append(s); }

  function resize() {
    W = root.clientWidth; H = root.clientHeight; dpr = Math.min(2, devicePixelRatio || 1);
    canvas.width = W * dpr; canvas.height = H * dpr;
    if (logo.naturalWidth) { logo.h = Math.min(H * 0.35, 290); logo.w = (logo.h * logo.naturalWidth) / logo.naturalHeight; }
    for (const n of nodes) { ctx.font = `${n.kind === "course" ? 700 : 500} ${n.kind === "course" ? 14 : 12.5}px ${FONT}`; n.w = Math.max(n.r * 2, ctx.measureText(n.name).width); }
    heat = Math.max(heat, 0.6);
    if (still) for (let i = 0; i < 600; i++) step();
  }
  const watch = new ResizeObserver(resize); watch.observe(root);
  resize();
  // Namnen mäts om när typsnittet har laddats
  Promise.all([500, 700].map((w) => document.fonts.load(`${w} 14px "Chakra Petch"`))).then(resize, () => {});
  requestAnimationFrame(draw);
  return () => watch.disconnect();
}
