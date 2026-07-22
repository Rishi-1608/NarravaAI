export function SkeletonLine({ width = "100%", height = 12 }) {
  return <div className="skeleton" style={{ width, height, borderRadius: 6 }} />;
}

export function SkeletonCircle({ size = 40 }) {
  return <div className="skeleton" style={{ width: size, height: size, borderRadius: "50%" }} />;
}

export function SkeletonCharacterCard() {
  return (
    <div className="skeleton-card">
      <SkeletonCircle size={48} />
      <div style={{ flex: 1, display: "flex", flexDirection: "column", gap: 8 }}>
        <SkeletonLine width="55%" height={14} />
        <SkeletonLine width="85%" height={11} />
        <SkeletonLine width="70%" height={11} />
      </div>
    </div>
  );
}
