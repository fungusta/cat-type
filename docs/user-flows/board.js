{
  const $ = (id) => document.getElementById(id);
  const world = $("world"), view = $("view"), NS = "http://www.w3.org/2000/svg";
  const el = (tag, cls, text) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  };
  const GAP = 150, ROW = 90, PAD = 70, HEAD = 170;
  const WIDTH = { start: 210, end: 220, stop: 300, step: 300, ask: 210, note: 300, banner: 400, cat: 380 };
  const kind = (n) => ["shot", "cat", "banner", "step", "ask", "note", "start", "end", "stop"].find((k) => n[k]);
  const boxes = {};

  function picture(n) {
    const b = el("button", "shot" + (/^(menu|dialog)/.test(n.shot) ? "" : " win"));
    b.type = "button";
    b.setAttribute("aria-label", `Enlarge: ${n.cap}`);
    const img = new Image();
    img.src = `shots/${n.shot}.webp`;
    img.alt = n.cap + (n.sub ? ". " + n.sub : "");
    img.draggable = false;
    const [x, y, w, h] = n.crop || [0, 0, 1, 1];
    b.style.overflow = "hidden";
    img.style.cssText = `display:block;width:${100 / w}%;margin-left:${(-100 * x) / w}%`;
    b.append(img);
    const size = () => {
      const full = (n.w / w) * (img.naturalHeight / img.naturalWidth);
      b.style.height = full * h + "px";
      img.style.marginTop = -full * y + "px";
    };
    n.ready = img.decode().then(size, size);
    if (n.hot) {
      const r = el("span", "hot"), [a, c, d, e] = n.hot;
      r.style.cssText = `left:${(100 * (a - x)) / w}%;top:${(100 * (c - y)) / h}%;width:${(100 * d) / w}%;height:${(100 * e) / h}%`;
      b.append(r);
    }
    b.onclick = () => {
      if (moved || z < 0.3) return;
      $("bi").src = img.src; $("bi").alt = img.alt; $("bp").textContent = img.alt;
      $("big").showModal();
    };
    return b;
  }

  function draw(n) {
    const k = kind(n), box = el("div", "n");
    box.style.width = (n.w ||= WIDTH[k]) + "px";
    if (k === "shot" || k === "cat" || k === "banner") box.append(el("p", "cap", n.cap));
    let body;
    if (k === "shot") body = picture(n);
    if (k === "cat") {
      body = el("div", "doc");
      for (const w of [38, 92, 84]) { const u = el("u"); u.style.width = w + "%"; body.append(u); }
      body.append(el("span", "", n.words + "|"));
      const i = new Image(); i.src = `shots/${n.cat}.webp`; i.alt = "The cat"; i.draggable = false;
      if (n.fade) i.style.opacity = 0.2;
      body.append(i);
      n.ready = i.decode().catch(() => {});
      body.insertAdjacentHTML("beforeend", `<svg width="20" height="28" viewBox="0 0 14 21" style="${n.fade ? "right:84px;bottom:52px" : ""}"><path d="M0 0v17l4.5-4 3 7 2.5-1-3-7h6z" fill="#302a33" stroke="#fff"/></svg>`);
    }
    if (k === "banner") {
      body = el("div", "ban");
      const t = el("div", "", n.text); t.prepend(el("b", "", n.banner)); body.append(t);
      if (n.pic) { const i = new Image(); i.src = `shots/${n.pic}.webp`; i.alt = "Cat wearing the new item"; body.append(i); n.ready = i.decode().catch(() => {}); }
    }
    if (k === "step") { body = el("div", "box"); body.append(el("p", "cap", n.step), el("p", "sub", n.sub)); }
    if (k === "ask") { body = el("div", "dec"); body.style.height = n.w + "px"; body.append(el("span", "", n.ask)); }
    if (k === "note") { body = el("div", "note", n.text); body.prepend(el("b", "", n.note)); }
    if (k === "start" || k === "end" || k === "stop") body = el("div", "pill " + k, n[k]);
    box.append(body);
    if (n.sub && k !== "step") box.append(el("p", "sub", n.sub));
    n.box = box; n.body = body;
    return box;
  }

  // Place each lane once its pictures have a size: columns and rows are as big as what they hold.
  function place(f, left, top) {
    const N = Object.values(f.nodes), cols = [], rows = [];
    for (const n of N) {
      const [c, r] = n.at;
      n.bh = n.body.offsetHeight; n.by = n.body.offsetTop; n.h = n.box.offsetHeight;
      cols[c] = Math.max(cols[c] || 0, n.w);
      rows[r] ||= { up: 0, down: 0 };
      rows[r].up = Math.max(rows[r].up, n.by + n.bh / 2);
      rows[r].down = Math.max(rows[r].down, n.h - n.by - n.bh / 2);
    }
    const X = [left + PAD]; cols.forEach((w, i) => (X[i + 1] = X[i] + w + GAP));
    let y = top + HEAD + (f.links.some((l) => l[3] === "top") ? PAD : 0); const mid = [];
    rows.forEach((r, i) => { mid[i] = y + r.up; y += r.up + r.down + ROW; });
    for (const n of N) {
      const [c, r] = n.at;
      n.x = X[c] + (cols[c] - n.w) / 2; n.cy = mid[r]; n.y = mid[r] - n.by - n.bh / 2;
      n.box.style.left = n.x + "px"; n.box.style.top = n.y + "px";
    }
    const w = X[cols.length] - GAP + PAD - left, h = y - ROW + PAD - top;
    f.lane.style.cssText = `left:${left}px;top:${top}px;width:${w}px;height:${h}px`;
    f.head.style.cssText = `left:${left + PAD}px;top:${top + 46}px`;
    boxes[f.id] = { x: left, y: top, w, h };
    for (const l of f.links) link(f, l, rows, mid, top);
    return top + h + 120;
  }

  function link(f, [a, b, text, how], rows, mid, top) {
    const A = f.nodes[a], B = f.nodes[b], bad = how === "bad", [ac, ar] = A.at, [bc, br] = B.at;
    const hot = A.hot, [cx, , cw] = A.crop || [0, 0, 1, 1];
    const right = A.x + A.w, r = 18;
    let d, lx, ly;
    if (how === "top") {
      const y = top + HEAD + 20, x1 = A.x + A.w / 2, x2 = B.x + B.w / 2;
      d = `M${x1} ${A.cy - A.bh / 2}V${y + r}Q${x1} ${y} ${x1 + r} ${y}H${x2 - r}Q${x2} ${y} ${x2} ${y + r}V${B.cy - B.bh / 2 - 8}`;
      lx = x1 + 190; ly = y;
    } else if (ar === br) {
      d = `M${right + 4} ${A.cy}H${B.x - 10}`; lx = (right + B.x) / 2; ly = A.cy - 30;
    } else if (br > ar) {
      // Down: leave from the foot of the node, arrive at the top or the near side.
      const x1 = A.x + A.w * (bc === ac ? 0.5 : 0.75), y1 = A.y + A.h + 8;
      if (bc === ac) { d = `M${x1} ${y1}V${B.y - 10}`; lx = x1; ly = (y1 + B.y) / 2 - 4; }
      else {
        const x2 = B.x - 10, gx = B.x - 62, yy = y1 + 26;
        if (B.x - right < GAP * 2.2) { d = `M${x1} ${y1}V${yy - r + 4}Q${x1} ${yy} ${x1 + r} ${yy}H${gx - r}Q${gx} ${yy} ${gx} ${yy + r}V${B.cy - r}Q${gx} ${B.cy} ${gx + r} ${B.cy}H${x2}`; lx = gx; ly = (yy + B.cy) / 2; }
        else { d = `M${x1} ${y1}V${B.cy - r}Q${x1} ${B.cy} ${x1 + r} ${B.cy}H${x2}`; lx = (x1 + x2) / 2; ly = B.cy; }
      }
    } else {
      // Up: into the foot of the target, or the gap beside it.
      const x1 = A.x + A.w / 2, x2 = B.x + B.w / 2, y1 = A.y - 8, y2 = B.y + B.h + 10;
      if (bc === ac) { d = `M${x1} ${y1}V${y2}`; lx = x1; ly = (y1 + y2) / 2; }
      else { const m = (y1 + y2) / 2, s = Math.sign(x2 - x1); d = `M${x1} ${y1}V${m + r}Q${x1} ${m} ${x1 + s * r} ${m}H${x2 - s * r}Q${x2} ${m} ${x2} ${m - r}V${y2}`; lx = (x1 + x2) / 2; ly = m; }
    }
    const p = document.createElementNS(NS, "path");
    for (const [k, v] of Object.entries({ d, fill: "none", "stroke-width": 3, "marker-end": `url(#${bad ? "mb" : "mk"})` })) p.setAttribute(k, v);
    p.style.stroke = bad ? "var(--bad)" : "var(--ink)";
    if (bad) p.setAttribute("stroke-dasharray", "9 7");
    svg.append(p);
    if (text) { const t = el("span", "lbl" + (bad ? " bad" : ""), text); t.style.left = lx + "px"; t.style.top = ly + "px"; if (how === "top") t.style.maxWidth = "300px"; world.append(t); }
  }

  const svg = document.createElementNS(NS, "svg");
  svg.innerHTML = ["mk:--ink", "mb:--bad"].map((s) => { const [i, c] = s.split(":"); return `<marker id="${i}" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0 0L10 5L0 10z" style="fill:var(${c})"/></marker>`; }).join("");

  // Pan and zoom.
  let x = 0, y = 0, z = 1, moved = false, here = "";
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const paint = () => {
    world.style.transform = `translate(${x}px,${y}px) scale(${z})`;
    const g = 24 * Math.max(0.5, z); view.style.backgroundSize = `${g}px ${g}px`; view.style.backgroundPosition = `${x}px ${y}px`;
    world.style.setProperty("--z", z); view.classList.toggle("far", z < 0.3);
    $("pct").textContent = Math.round(z * 100) + "%";
  };
  const zoom = (k, px = view.clientWidth / 2, py = view.clientHeight / 2) => {
    const n = Math.min(2.5, Math.max(0.04, z * k)); x = px - ((px - x) * n) / z; y = py - ((py - y) * n) / z; z = n; paint();
  };
  const show = (b, floor = 0) => {
    const W = view.clientWidth, H = view.clientHeight;
    z = Math.max(floor, Math.min((W - 40) / b.w, (H - 40) / b.h, 1));
    x = b.w * z < W - 40 ? (W - b.w * z) / 2 - b.x * z : 20 - b.x * z;
    y = b.h * z < H - 40 ? (H - b.h * z) / 2 - b.y * z : 20 - b.y * z;
    if (!still.matches) { world.style.transition = "transform .3s ease-out"; setTimeout(() => (world.style.transition = ""), 320); }
    paint();
  };
  const mark = (id) => {
    here = id;
    document.querySelectorAll("#nav button").forEach((b) => b.setAttribute("aria-current", b.dataset.f === id));
    $("sel").value = id;
  };
  // A lane too long to read in one view opens at its start, big enough to read.
  const go = (id) => { mark(id); if (boxes[id]) show(boxes[id], 0.42); };
  const all = () => { mark("all"); const b = Object.values(boxes); show({ x: 0, y: 0, w: Math.max(...b.map((o) => o.x + o.w)), h: Math.max(...b.map((o) => o.y + o.h)) }); };

  const nav = $("nav"), sel = $("sel"), groups = [...new Set(FLOWS.map((f) => f.group))];
  const add = (id, title, to, group) => {
    const b = el("button", "", title); b.dataset.f = id; b.onclick = () => (id === "all" ? all() : (location.hash === "#" + id ? go(id) : (location.hash = id))); nav.append(b);
    const o = el("option", "", title); o.value = id; to.append(o);
  };
  add("all", "Whole board", sel);
  for (const g of groups) {
    nav.append(el("h2", "", g)); const og = el("optgroup"); og.label = g; sel.append(og);
    FLOWS.filter((f) => f.group === g).forEach((f) => add(f.id, f.title, og));
  }
  sel.onchange = () => (sel.value === "all" ? all() : (location.hash = sel.value));

  for (const f of FLOWS) {
    f.lane = el("section", "lane"); f.head = el("div", "lh"); f.head.append(el("h3", "", f.title), el("p", "", f.from));
    world.append(f.lane, f.head);
  }
  world.append(svg);
  for (const f of FLOWS) for (const n of Object.values(f.nodes)) world.append(draw(n));

  Promise.all(FLOWS.flatMap((f) => Object.values(f.nodes).map((n) => n.ready))).then(() => {
    // Two columns, so the whole board is about as wide as a screen.
    const half = Math.ceil(FLOWS.length / 2);
    let top = 0, left = 0;
    FLOWS.forEach((f, i) => {
      if (i === half) { top = 0; left = Math.max(...Object.values(boxes).map((o) => o.w)) + 160; }
      top = place(f, left, top);
    });
    const open = () => { const id = location.hash.slice(1); if (boxes[id]) go(id); };
    addEventListener("hashchange", open);
    boxes[location.hash.slice(1)] ? open() : view.clientWidth > 620 ? all() : go(FLOWS[0].id);
  });

  view.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = view.getBoundingClientRect(), u = e.deltaMode ? 16 : 1;
    if (e.ctrlKey || e.metaKey) zoom(Math.exp(-e.deltaY * u * 0.008), e.clientX - r.left, e.clientY - r.top);
    else { x -= (e.shiftKey ? e.deltaY : e.deltaX) * u; y -= (e.shiftKey ? 0 : e.deltaY) * u; paint(); }
  }, { passive: false });
  const pts = new Map(); let start = null;
  view.addEventListener("pointerdown", (e) => { if (e.target.closest("#bar")) return; if (!pts.size) moved = false; pts.set(e.pointerId, e); start = { x: e.clientX, y: e.clientY }; });
  addEventListener("pointermove", (e) => {
    const was = pts.get(e.pointerId); if (!was) return;
    if (!moved && pts.size === 1 && Math.hypot(e.clientX - start.x, e.clientY - start.y) < 5) return;
    moved = true; view.classList.add("drag");
    if (pts.size === 2) {
      const o = [...pts.values()].find((p) => p.pointerId !== e.pointerId), r = view.getBoundingClientRect();
      const d = (p) => Math.hypot(p.clientX - o.clientX, p.clientY - o.clientY);
      zoom(d(e) / (d(was) || 1), (e.clientX + o.clientX) / 2 - r.left, (e.clientY + o.clientY) / 2 - r.top);
    } else { x += e.clientX - was.clientX; y += e.clientY - was.clientY; paint(); }
    pts.set(e.pointerId, e);
  });
  for (const t of ["pointerup", "pointercancel"]) addEventListener(t, (e) => { pts.delete(e.pointerId); if (!pts.size) view.classList.remove("drag"); });
  // From far out, a click on a flow opens it.
  view.addEventListener("click", (e) => {
    if (moved || z >= 0.3 || e.target.closest("#bar")) return;
    const r = view.getBoundingClientRect(), px = (e.clientX - r.left - x) / z, py = (e.clientY - r.top - y) / z;
    const hit = Object.entries(boxes).find(([, o]) => px > o.x && px < o.x + o.w && py > o.y && py < o.y + o.h);
    if (hit) location.hash === "#" + hit[0] ? go(hit[0]) : (location.hash = hit[0]);
  });
  view.addEventListener("keydown", (e) => {
    const m = { ArrowLeft: [90, 0], ArrowRight: [-90, 0], ArrowUp: [0, 90], ArrowDown: [0, -90] }[e.key];
    if (m) { x += m[0]; y += m[1]; paint(); e.preventDefault(); }
    if (e.key === "+" || e.key === "=") zoom(1.25);
    if (e.key === "-") zoom(0.8);
  });
  // Tabbing to a screen that is out of view brings it in, without the browser scrolling the frame.
  view.addEventListener("scroll", () => { view.scrollLeft = view.scrollTop = 0; });
  world.addEventListener("focusin", (e) => {
    if (!e.target.matches(":focus-visible")) return;
    const r = e.target.getBoundingClientRect(), v = view.getBoundingClientRect();
    if (r.left < v.left || r.right > v.right || r.top < v.top || r.bottom > v.bottom) { x += v.left + v.width / 2 - r.left - r.width / 2; y += v.top + v.height / 2 - r.top - r.height / 2; paint(); }
  });
  $("in").onclick = () => zoom(1.25); $("out").onclick = () => zoom(0.8); $("pct").onclick = () => zoom(1 / z); $("all").onclick = all;
  $("bx").onclick = () => $("big").close();
  $("big").onclick = (e) => { if (e.target === $("big")) $("big").close(); };
}
