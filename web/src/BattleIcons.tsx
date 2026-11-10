const cropArt: Record<string, string> = {
  corn: "M8 16V9a4 4 0 0 1 8 0v7M11 8h2m-2 3h2m-2 3h2M12 21c-5-1-7-5-7-9 3 1 5 3 7 7 2-4 4-6 7-7 0 4-2 8-7 9Z",
  indigo: "M7 21C12 17 14 11 15 4M13 13C7 14 5 11 5 8c4-1 7 1 8 5Zm1-4c0-4 3-6 6-6 0 4-2 6-6 6Zm-4 8c4-4 8-4 11-3-2 4-6 5-11 3Z",
  sugar: "M6 21 11 4m0 17 5-15M8 14l3 1m-1-7 3 1m0 6 3 1m-1-7 3 1M13 6c2-3 4-4 7-4m-8 5C9 4 7 4 4 4",
  tobacco: "M6 20C4 14 8 6 20 4c0 9-4 15-12 15M4 22l12-13m-7 8v-5m4 1 4 1",
  coffee: "M10 4c3 2 2 7-1 11-2 3-5 4-7 2s-1-6 1-9 5-5 7-4Zm-1 1c0 3-3 4-4 7s0 4-1 6m14-8c3 0 5 3 5 6s-3 6-6 6-5-3-5-6 3-6 6-6Zm2 1c0 3-4 3-5 6-1 1-1 3-1 4",
};

const buildingArt: Record<string, { tone: string; path: string }> = {
  small_indigo_plant: { tone: "indigo", path: "M3 20h18M5 20V9l7-5 7 5v11M9 20v-6h6v6m-6-9h6M5 9h14" },
  large_indigo_plant: { tone: "indigo", path: "M2 20h20M3 20V9l5-4 5 4v11m0-9 4-3 4 3v9M6 12h4m-4 4h4m6-2h2m-2 3h2" },
  small_sugar_mill: { tone: "sugar", path: "M2 20h20M4 20V9l5-4 5 4v11m-10-11h10m0 6h3m-9-3h2m-2 5h2M17 12v6m-3-3h6m1 0a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z" },
  large_sugar_mill: { tone: "sugar", path: "M2 20h20M3 20V9l5-4 5 4v11m-10-11h10m-7 3h4m-4 4h4m6-9V4h3v7m-2 1v7m-3-4h7m1 0a5 5 0 1 1-10 0 5 5 0 0 1 10 0Z" },
  tobacco_storage: { tone: "tobacco", path: "M3 20h18M4 20V9l8-5 8 5v11M4 9h16m-13 3h10M9 14v4m3-4v4m3-4v4" },
  coffee_roaster: { tone: "coffee", path: "M3 20h18M5 20V11l5-4 6 4v9m0-9h3V5h-3v6m1-8h3M9 20v-5a2 2 0 0 1 4 0v5" },
  factory: { tone: "civic", path: "M2 20h20M4 20V11l6-4v4l6-4v4h4v9m-3-9V4h3v7M7 15h2m3 0h2m3 0h1" },
};

function Glyph({ tone, path }: { tone: string; path: string }) {
  return <svg className={"battle-glyph battle-tone-" + tone} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={path} />
  </svg>;
}

export function CropIcon({ kind }: { kind: string }) {
  const known = Object.hasOwn(cropArt, kind);
  return <Glyph tone={known ? kind : "quarry"} path={known ? cropArt[kind] : "M12 21v-8m0 2C6 15 4 11 4 7c5 0 8 3 8 8Zm0-2c0-5 3-8 8-8 0 5-3 8-8 8Z"} />;
}

export function BuildingIcon({ kind }: { kind: string }) {
  const art = Object.hasOwn(buildingArt, kind) ? buildingArt[kind] : {
    tone: "civic",
    path: "M3 20h18M5 20V9m14 11V9M3 9l9-5 9 5H3Zm6 11v-7m6 7v-7",
  };
  return <Glyph tone={art.tone} path={art.path} />;
}

export function QuarryIcon() {
  return <Glyph tone="quarry" path="M2 19l4-8h5l4 8H2Zm8-8 3-6h5l4 8h-9m2 6 3-6h4l1 6h-8Z" />;
}

export function WorkerIcon() {
  return <svg className="battle-worker-glyph" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
    <circle cx="8" cy="4.25" r="2.5" />
    <path d="M3 14v-2a5 5 0 1 1 10 0v2H3Z" />
  </svg>;
}
