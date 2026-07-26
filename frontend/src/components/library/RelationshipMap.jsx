import { useMemo, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import "./relationship-map.css";

// Dynamic color hash for character node avatars
function getCharacterHue(name = "") {
  let hash = 0;
  for (let i = 0; i < name.length; i++) hash = name.charCodeAt(i) + ((hash << 5) - hash);
  const hues = ["#6366f1", "#ec4899", "#10b981", "#f59e0b", "#8b5cf6", "#06b6d4", "#f43f5e"];
  return hues[Math.abs(hash) % hues.length];
}

export default function RelationshipMap({ characters = [], onSelectCharacter }) {
  const [hoveredId, setHoveredId] = useState(null);
  const [selectedNodeId, setSelectedNodeId] = useState(null);
  const [hoveredEdge, setHoveredEdge] = useState(null);

  // Calculate circular layout coordinates for nodes in SVG 800x600 box
  const graph = useMemo(() => {
    if (!characters || characters.length === 0) return { nodes: [], links: [] };

    const width = 760;
    const height = 500;
    const centerX = width / 2;
    const centerY = height / 2;
    const radius = Math.min(width, height) * 0.36;

    const count = characters.length;
    const nodes = characters.map((c, i) => {
      const angle = (i * 2 * Math.PI) / count - Math.PI / 2;
      const x = centerX + radius * Math.cos(angle);
      const y = centerY + radius * Math.sin(angle);
      const color = getCharacterHue(c.name);
      return { ...c, x, y, angle, color };
    });

    const nodeMap = new Map(nodes.map((n) => [n.id, n]));
    const links = [];

    // Derive links by searching for mentioned character names in key_relationships
    nodes.forEach((source) => {
      if (!source.key_relationships) return;
      const relText = source.key_relationships.toLowerCase();

      nodes.forEach((target) => {
        if (source.id === target.id) return;
        const targetFirstName = target.name.split(" ")[0].toLowerCase();
        if (relText.includes(targetFirstName) || relText.includes(target.name.toLowerCase())) {
          // Avoid duplicate link pairs
          const pairKey = [source.id, target.id].sort().join("--");
          if (!links.some((l) => l.key === pairKey)) {
            links.push({
              key: pairKey,
              source,
              target,
              description: source.key_relationships,
            });
          }
        }
      });
    });

    return { nodes, links };
  }, [characters]);

  const activeId = hoveredId || selectedNodeId;

  return (
    <div className="relationship-map-container">
      <div className="map-header">
        <div>
          <span className="map-badge">Interactive Network</span>
          <h3>Character Relationship Map</h3>
        </div>
        <p className="map-hint">Hover or click nodes to reveal connections</p>
      </div>

      <div className="map-stage">
        <svg viewBox="0 0 760 500" className="map-svg">
          <defs>
            <radialGradient id="nodeGlow" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="rgba(99, 102, 241, 0.4)" />
              <stop offset="100%" stopColor="rgba(99, 102, 241, 0)" />
            </radialGradient>
          </defs>

          {/* Connection Lines */}
          <g className="links-layer">
            {graph.links.map((link) => {
              const isHighlighted =
                activeId && (link.source.id === activeId || link.target.id === activeId);
              const isDimmed = activeId && !isHighlighted;

              // Curved bezier path
              const midX = (link.source.x + link.target.x) / 2;
              const midY = (link.source.y + link.target.y) / 2;
              const pathD = `M ${link.source.x} ${link.source.y} Q 380 250 ${link.target.x} ${link.target.y}`;

              return (
                <g key={link.key} className="link-group">
                  <path
                    d={pathD}
                    className={`link-line ${isHighlighted ? "active" : ""} ${isDimmed ? "dimmed" : ""}`}
                    stroke={isHighlighted ? "#818cf8" : "rgba(255, 255, 255, 0.15)"}
                    strokeWidth={isHighlighted ? 3 : 1.5}
                    fill="none"
                    onMouseEnter={() => setHoveredEdge(link)}
                    onMouseLeave={() => setHoveredEdge(null)}
                  />
                </g>
              );
            })}
          </g>

          {/* Nodes Layer */}
          <g className="nodes-layer">
            {graph.nodes.map((node) => {
              const isSelected = selectedNodeId === node.id;
              const isHovered = hoveredId === node.id;
              const isConnected =
                activeId &&
                graph.links.some(
                  (l) =>
                    (l.source.id === activeId && l.target.id === node.id) ||
                    (l.target.id === activeId && l.source.id === node.id)
                );
              const isDimmed = activeId && activeId !== node.id && !isConnected;

              return (
                <g
                  key={node.id}
                  transform={`translate(${node.x}, ${node.y})`}
                  className={`node-group ${isDimmed ? "dimmed" : ""}`}
                  onMouseEnter={() => setHoveredId(node.id)}
                  onMouseLeave={() => setHoveredId(null)}
                  onClick={() => {
                    setSelectedNodeId(selectedNodeId === node.id ? null : node.id);
                    onSelectCharacter && onSelectCharacter(node.id);
                  }}
                  style={{ cursor: "pointer" }}
                >
                  {/* Glowing background on hover/active */}
                  {(isHovered || isSelected || isConnected) && (
                    <circle r="36" fill="url(#nodeGlow)" />
                  )}

                  <circle
                    r="24"
                    fill={node.color}
                    stroke={isHovered || isSelected ? "#ffffff" : "rgba(255, 255, 255, 0.3)"}
                    strokeWidth={isHovered || isSelected ? 3 : 1.5}
                    className="node-circle"
                  />

                  <text
                    textAnchor="middle"
                    dy="5"
                    fill="#ffffff"
                    fontSize="14"
                    fontWeight="700"
                    className="node-initial"
                  >
                    {node.name[0]}
                  </text>

                  <text
                    textAnchor="middle"
                    dy="42"
                    fill={isHovered || isSelected ? "#ffffff" : "var(--ink-700, #d1d5db)"}
                    fontSize="12"
                    fontWeight="600"
                    className="node-label"
                  >
                    {node.name}
                  </text>
                </g>
              );
            })}
          </g>
        </svg>

        {/* Hover Information Cards */}
        <AnimatePresence>
          {hoveredId && (
            <motion.div
              className="node-tooltip-card"
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 5 }}
            >
              {(() => {
                const char = graph.nodes.find((n) => n.id === hoveredId);
                if (!char) return null;
                return (
                  <div>
                    <h4>{char.name}</h4>
                    <p className="summary">{char.personality_summary || "Character in this manuscript."}</p>
                    {char.key_relationships && (
                      <p className="relationships">
                        <strong>Relationships:</strong> {char.key_relationships}
                      </p>
                    )}
                  </div>
                );
              })()}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
