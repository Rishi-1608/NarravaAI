import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import Icon from "../ui/Icon.jsx";
import { initials, sealFor } from "../../lib/characters.js";
import "./relationship-map.css";

/* ------------------------------------------------------------------ */
/* Graph building                                                      */
/* ------------------------------------------------------------------ */

const RANKS = new Set(
  "mr mrs ms dr sir lt col gen maj capt captain major colonel general lieutenant brigadier brig subedar sub havildar hav havaldar naik nk sepoy sowar rifleman grenadier lance second 2nd flying officer company quartermaster cqmh chm pvc retd shri smt"
    .split(" ")
);
const COMMON = new Set("singh kumar sharma khan devi lal ram rao das prasad kaur bahadur ali the and of".split(" "));

const tokens = (s = "") =>
  s
    .toLowerCase()
    .replace(/[^\p{L}\s'-]/gu, " ")
    .split(/\s+/)
    .filter(Boolean);

/** Strings that identify a person inside free text: full name plus distinctive tokens. */
function matchKeys(c) {
  const keys = new Set();
  const full = tokens(c.name).filter((t) => !RANKS.has(t)).join(" ");
  if (full.length >= 4) keys.add(full);
  for (const t of tokens(c.name)) {
    if (t.length >= 4 && !RANKS.has(t) && !COMMON.has(t)) keys.add(t);
  }
  for (const a of c.aliases || []) {
    const at = tokens(a).filter((t) => !RANKS.has(t));
    if (at.length >= 2) keys.add(at.join(" "));
  }
  return [...keys];
}

/** "['A (wife)', 'B']" -> "A (wife); B" for profiles stored before the backend fix. */
export function tidyList(text = "") {
  const t = String(text).trim();
  if (t.startsWith("[") && t.endsWith("]")) {
    return t.slice(1, -1).split(/['"]\s*,\s*['"]/).map((s) => s.replace(/^['"]|['"]$/g, "").trim()).filter(Boolean).join("; ");
  }
  return t;
}

const mentions = (text, key) => new RegExp(`(^|[^\\p{L}])${key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}([^\\p{L}]|$)`, "iu").test(text);

function buildGraph(characters) {
  const nodes = characters.map((c) => ({ ...c, keys: matchKeys(c) }));
  const links = new Map(); // "a|b" -> {source, target, mentioned, shared}
  const key = (a, b) => (a < b ? `${a}|${b}` : `${b}|${a}`);

  // Strong ties: one profile's relationships text names the other person.
  for (const s of nodes) {
    const text = ` ${(s.key_relationships || "").toLowerCase()} `;
    if (text.trim().length < 3) continue;
    for (const t of nodes) {
      if (s.id === t.id) continue;
      if (t.keys.some((k) => mentions(text, k))) {
        const k = key(s.id, t.id);
        const l = links.get(k) || { source: s.id, target: t.id, mentioned: false, shared: 0 };
        l.mentioned = true;
        links.set(k, l);
      }
    }
  }
  // Weak ties: they appear in the same chapter (skip chapters crowded with everyone).
  const byChapter = new Map();
  for (const n of nodes) for (const ch of n.chapters || []) byChapter.set(ch, [...(byChapter.get(ch) || []), n.id]);
  for (const ids of byChapter.values()) {
    if (ids.length > 8) continue;
    for (let i = 0; i < ids.length; i++)
      for (let j = i + 1; j < ids.length; j++) {
        const k = key(ids[i], ids[j]);
        const l = links.get(k) || { source: ids[i], target: ids[j], mentioned: false, shared: 0 };
        l.shared += 1;
        links.set(k, l);
      }
  }

  const list = [...links.values()];
  const degree = new Map(nodes.map((n) => [n.id, 0]));
  for (const l of list) {
    degree.set(l.source, degree.get(l.source) + 1);
    degree.set(l.target, degree.get(l.target) + 1);
  }

  // Leads: from the backend role when present, else the best-connected third.
  const hasRoles = nodes.some((n) => n.role);
  const ranked = [...nodes].sort((a, b) => degree.get(b.id) - degree.get(a.id));
  const fallbackLeads = new Set(ranked.slice(0, Math.max(3, Math.ceil(nodes.length / 3))).map((n) => n.id));
  for (const n of nodes) {
    n.degree = degree.get(n.id);
    n.lead = hasRoles ? n.role === "lead" : fallbackLeads.has(n.id);
    n.r = n.lead ? 20 + Math.min(n.degree, 8) : 11;
  }
  return { nodes, links: list };
}

/* ------------------------------------------------------------------ */
/* Deterministic force layout (no dependency; ≤ ~60 nodes)             */
/* ------------------------------------------------------------------ */

function layout(nodes, links) {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const leads = nodes.filter((n) => n.lead);
  const R1 = 40 + leads.length * 9;

  leads.forEach((n, i) => {
    const a = (i / Math.max(leads.length, 1)) * Math.PI * 2 - Math.PI / 2;
    n.x = Math.cos(a) * R1;
    n.y = Math.sin(a) * R1;
  });
  // Supporting cast starts beside the lead they're most tied to.
  nodes
    .filter((n) => !n.lead)
    .forEach((n, i) => {
      const anchor = links
        .filter((l) => l.source === n.id || l.target === n.id)
        .map((l) => byId.get(l.source === n.id ? l.target : l.source))
        .find((o) => o && o.lead);
      const base = anchor ? Math.atan2(anchor.y, anchor.x) : (i / nodes.length) * Math.PI * 2;
      const a = base + ((i % 5) - 2) * 0.12;
      const r = R1 + 70 + (i % 3) * 22;
      n.x = Math.cos(a) * r;
      n.y = Math.sin(a) * r;
    });

  // room for the label under leads: wider for longer names
  const pad = (n) => n.r + (n.lead ? Math.max(30, n.name.length * 3.6) : 14);
  for (let it = 0; it < 420; it++) {
    const alpha = 1 - it / 420;
    // repulsion
    for (let i = 0; i < nodes.length; i++)
      for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i], b = nodes[j];
        let dx = b.x - a.x, dy = b.y - a.y;
        const d2 = dx * dx + dy * dy || 0.01;
        if (d2 > 90000) continue; // repulsion only acts locally (300px)
        const f = (700 * alpha) / d2;
        dx *= f; dy *= f;
        a.x -= dx; a.y -= dy; b.x += dx; b.y += dy;
      }
    // springs
    for (const l of links) {
      const a = byId.get(l.source), b = byId.get(l.target);
      const dx = b.x - a.x, dy = b.y - a.y;
      const d = Math.hypot(dx, dy) || 0.01;
      const target = l.mentioned ? 120 : 85;
      const k = (l.mentioned ? 0.03 : 0.015) * alpha;
      const m = ((d - target) / d) * k;
      a.x += dx * m; a.y += dy * m; b.x -= dx * m; b.y -= dy * m;
    }
    // gravity keeps islands on screen
    for (const n of nodes) {
      n.x -= n.x * 0.035 * alpha;
      n.y -= n.y * 0.035 * alpha;
    }
    // collision (labels included)
    for (let i = 0; i < nodes.length; i++)
      for (let j = i + 1; j < nodes.length; j++) {
        const a = nodes[i], b = nodes[j];
        const dx = b.x - a.x, dy = b.y - a.y;
        const d = Math.hypot(dx, dy) || 0.01;
        const min = pad(a) + pad(b);
        if (d < min) {
          const push = ((min - d) / d) * 0.5;
          a.x -= dx * push; a.y -= dy * push; b.x += dx * push; b.y += dy * push;
        }
      }
  }

  const xs = nodes.map((n) => n.x), ys = nodes.map((n) => n.y);
  const m = 70;
  return {
    minX: Math.min(...xs) - m,
    minY: Math.min(...ys) - m,
    width: Math.max(...xs) - Math.min(...xs) + m * 2,
    height: Math.max(...ys) - Math.min(...ys) + m * 2 + 24,
  };
}

/* ------------------------------------------------------------------ */
/* Component                                                           */
/* ------------------------------------------------------------------ */

export default function RelationshipMap({ characters = [], onSelectCharacter }) {
  const { nodes, links, box } = useMemo(() => {
    const g = buildGraph(characters);
    const b = layout(g.nodes, g.links);
    return { ...g, box: b };
  }, [characters]);

  const byId = useMemo(() => new Map(nodes.map((n) => [n.id, n])), [nodes]);
  const neighbours = useMemo(() => {
    const m = new Map(nodes.map((n) => [n.id, new Set()]));
    for (const l of links) {
      m.get(l.source).add(l.target);
      m.get(l.target).add(l.source);
    }
    return m;
  }, [nodes, links]);

  const [hoverId, setHoverId] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [query, setQuery] = useState("");
  const [showShared, setShowShared] = useState(true);
  const [view, setView] = useState(null); // {x, y, w, h}
  const svgRef = useRef(null);
  const drag = useRef(null);

  useEffect(() => setView({ x: box.minX, y: box.minY, w: box.width, h: box.height }), [box]);

  const focusId = hoverId || selectedId;
  const focusSet = focusId ? new Set([focusId, ...neighbours.get(focusId)]) : null;
  const q = query.trim().toLowerCase();
  const matchSet = q ? new Set(nodes.filter((n) => [n.name, ...(n.aliases || [])].some((s) => s.toLowerCase().includes(q))).map((n) => n.id)) : null;
  const zoom = view ? box.width / view.w : 1;
  const selected = selectedId ? byId.get(selectedId) : null;

  const visibleLinks = links.filter((l) => l.mentioned || showShared);

  // ---- pan & zoom ----
  const toSvg = (clientX, clientY) => {
    const r = svgRef.current.getBoundingClientRect();
    return { x: view.x + ((clientX - r.left) / r.width) * view.w, y: view.y + ((clientY - r.top) / r.height) * view.h };
  };
  const zoomBy = (factor, cx, cy) => {
    setView((v) => {
      const w = Math.min(Math.max(v.w * factor, box.width / 6), box.width * 1.6);
      const h = (w / v.w) * v.h;
      const px = cx ?? v.x + v.w / 2, py = cy ?? v.y + v.h / 2;
      return { x: px - ((px - v.x) * w) / v.w, y: py - ((py - v.y) * h) / v.h, w, h };
    });
  };
  const onWheel = (e) => {
    if (!view) return;
    const p = toSvg(e.clientX, e.clientY);
    zoomBy(e.deltaY > 0 ? 1.12 : 1 / 1.12, p.x, p.y);
  };
  useEffect(() => {
    const el = svgRef.current;
    if (!el) return undefined;
    const block = (e) => e.preventDefault();
    el.addEventListener("wheel", block, { passive: false });
    return () => el.removeEventListener("wheel", block);
  }, []);
  const onPointerDown = (e) => {
    if (e.target.closest(".rm-node")) return;
    drag.current = { x: e.clientX, y: e.clientY, view, moved: false };
    e.currentTarget.setPointerCapture(e.pointerId);
  };
  const onPointerMove = (e) => {
    const d = drag.current;
    if (!d) return;
    const r = svgRef.current.getBoundingClientRect();
    const dx = ((e.clientX - d.x) / r.width) * d.view.w;
    const dy = ((e.clientY - d.y) / r.height) * d.view.h;
    if (Math.abs(dx) + Math.abs(dy) > 2) d.moved = true;
    setView({ ...d.view, x: d.view.x - dx, y: d.view.y - dy });
  };
  const onPointerUp = () => {
    if (drag.current && !drag.current.moved) setSelectedId(null); // click on empty space clears
    drag.current = null;
  };
  const centerOn = (n) => setView((v) => ({ ...v, x: n.x - v.w / 2, y: n.y - v.h / 2 }));

  const onSearch = (e) => {
    e.preventDefault();
    const first = nodes.find((n) => matchSet?.has(n.id));
    if (first) {
      setSelectedId(first.id);
      centerOn(first);
    }
  };

  if (!nodes.length) return null;

  return (
    <div className="rm">
      <div className="rm-toolbar">
        <form className="rm-search" onSubmit={onSearch} role="search">
          <Icon name="search" size={14} />
          <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Find a character" aria-label="Find a character on the map" />
        </form>
        <label className="rm-toggle">
          <input type="checkbox" checked={showShared} onChange={(e) => setShowShared(e.target.checked)} />
          <span>Show shared chapters</span>
        </label>
        <span className="rm-hint label-mono">Scroll to zoom · drag to move · click a character</span>
        <div className="rm-zoom" role="group" aria-label="Zoom">
          <button onClick={() => zoomBy(1 / 1.25)} aria-label="Zoom in"><Icon name="plus" size={14} /></button>
          <button onClick={() => zoomBy(1.25)} aria-label="Zoom out"><span aria-hidden="true">−</span></button>
          <button onClick={() => setView({ x: box.minX, y: box.minY, w: box.width, h: box.height })} aria-label="Fit everyone">Fit</button>
        </div>
      </div>

      <div className="rm-body">
        <div className="rm-stage">
          {view && (
            <svg
              ref={svgRef}
              className="rm-svg"
              viewBox={`${view.x} ${view.y} ${view.w} ${view.h}`}
              onWheel={onWheel}
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
              role="img"
              aria-label={`Relationship map of ${nodes.length} characters`}
            >
              <g className="rm-links">
                {visibleLinks.map((l) => {
                  const a = byId.get(l.source), b = byId.get(l.target);
                  const on = focusSet && focusSet.has(l.source) && focusSet.has(l.target) && (l.source === focusId || l.target === focusId);
                  const off = focusSet && !on;
                  // gentle curve: control point offset perpendicular to the segment
                  const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
                  const dx = b.x - a.x, dy = b.y - a.y;
                  const cx = mx - dy * 0.12, cy = my + dx * 0.12;
                  return (
                    <path
                      key={`${l.source}|${l.target}`}
                      d={`M${a.x},${a.y} Q${cx},${cy} ${b.x},${b.y}`}
                      className={`rm-link ${l.mentioned ? "is-mentioned" : "is-shared"} ${on ? "is-on" : ""} ${off ? "is-off" : ""}`}
                    />
                  );
                })}
              </g>

              <g className="rm-nodes">
                {nodes.map((n) => {
                  const seal = sealFor(n.id);
                  const dim = (focusSet && !focusSet.has(n.id)) || (matchSet && !matchSet.has(n.id));
                  const active = n.id === focusId;
                  const showLabel = n.lead || active || (focusSet && focusSet.has(n.id)) || zoom > 1.6 || matchSet?.has(n.id);
                  return (
                    <g
                      key={n.id}
                      className={`rm-node ${n.lead ? "is-lead" : ""} ${dim ? "is-dim" : ""} ${active ? "is-active" : ""} ${selectedId === n.id ? "is-selected" : ""}`}
                      transform={`translate(${n.x},${n.y})`}
                      onPointerEnter={() => setHoverId(n.id)}
                      onPointerLeave={() => setHoverId(null)}
                      onClick={() => setSelectedId((s) => (s === n.id ? null : n.id))}
                      onDoubleClick={() => onSelectCharacter?.(n.id)}
                      tabIndex={0}
                      role="button"
                      aria-label={`${n.name}${n.lead ? ", lead" : ""}. ${n.degree} connections.`}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") onSelectCharacter?.(n.id);
                        if (e.key === " ") {
                          e.preventDefault();
                          setSelectedId((s) => (s === n.id ? null : n.id));
                        }
                      }}
                    >
                      <circle className="rm-halo" r={n.r + 7} />
                      <circle r={n.r} fill={`url(#rm-grad-${n.id})`} className="rm-seal" />
                      <defs>
                        <radialGradient id={`rm-grad-${n.id}`} cx="35%" cy="30%" r="75%">
                          <stop offset="0%" stopColor={seal.ink} stopOpacity="1" />
                          <stop offset="100%" stopColor={seal.deep} />
                        </radialGradient>
                      </defs>
                      <text className="rm-initials" dy="0.35em" fontSize={n.lead ? 13 : 9}>
                        {initials(n.name)}
                      </text>
                      {showLabel && (
                        <text className="rm-label" y={n.r + 16} fontSize={n.lead ? 13 : 11}>
                          {n.name}
                        </text>
                      )}
                    </g>
                  );
                })}
              </g>
            </svg>
          )}

          <div className="rm-legend" aria-hidden="true">
            <span><i className="rm-dot is-lead" /> Lead</span>
            <span><i className="rm-dot" /> Supporting</span>
            <span><i className="rm-line" /> Named in relationships</span>
            {showShared && <span><i className="rm-line is-shared" /> Same chapter</span>}
          </div>

        </div>

        <AnimatePresence>
          {selected && (
            <motion.aside
              className="rm-panel"
              key={selected.id}
              initial={{ opacity: 0, x: 16 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: 16 }}
              transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
            >
              <div className="rm-panel-head">
                <span className="seal rm-panel-seal" style={{ "--seal": sealFor(selected.id).ink, "--seal-deep": sealFor(selected.id).deep }}>
                  {initials(selected.name)}
                </span>
                <div>
                  <p className="label-mono rm-panel-role">{selected.lead ? "Lead" : "Supporting"} · {selected.degree} connections</p>
                  <h4>{selected.name}</h4>
                </div>
                <button className="icon-btn" onClick={() => setSelectedId(null)} aria-label="Close">
                  <Icon name="close" size={14} />
                </button>
              </div>
              {selected.personality_summary && <p className="rm-panel-text">{selected.personality_summary}</p>}
              {selected.key_relationships && (
                <>
                  <p className="label-mono rm-panel-label">Relationships</p>
                  <p className="rm-panel-text">{tidyList(selected.key_relationships)}</p>
                </>
              )}
              {neighbours.get(selected.id).size > 0 && (
                <>
                  <p className="label-mono rm-panel-label">Connected to</p>
                  <div className="rm-chips">
                    {[...neighbours.get(selected.id)]
                      .map((id) => byId.get(id))
                      .sort((a, b) => Number(b.lead) - Number(a.lead))
                      .slice(0, 12)
                      .map((o) => (
                        <button key={o.id} className="rm-chip" onClick={() => { setSelectedId(o.id); centerOn(o); }}>
                          {o.name}
                        </button>
                      ))}
                  </div>
                </>
              )}
              <button className="rm-talk" onClick={() => onSelectCharacter?.(selected.id)}>
                Talk to {selected.name.split(" ")[0]} <Icon name="send" size={14} />
              </button>
            </motion.aside>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
