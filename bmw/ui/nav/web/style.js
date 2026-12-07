// MapLibre-stijl voor een Protomaps-basemap (vector, schema v4), in het E46-thema: oranje op zwart.
// Laagnamen volgen het Protomaps-schema: earth, water, landuse, landcover, roads, buildings, boundaries, places.
function buildStyle(pmtilesUrl, base, night) {
  const c = night ? {
    bg: "#000000", land: "#070504", water: "#0B0F14", park: "#0A0D07", building: "#120A07",
    minor: "#2B1610", medium: "#4A2415", major: "#8A3A1A", highway: "#FF4A1C",
    casing: "#000000", label: "#B8532F", labelHalo: "#000000", boundary: "#3A1D12",
  } : {
    bg: "#EAE6DF", land: "#EAE6DF", water: "#A9C6DB", park: "#CFE0BE", building: "#D6CFC4",
    minor: "#FFFFFF", medium: "#FFFFFF", major: "#F7D68A", highway: "#F2A33A",
    casing: "#C9C1B4", label: "#444444", labelHalo: "#FFFFFF", boundary: "#B0A89A",
  };
  const road = (id, kinds, color, widths, extra) => ({
    id, type: "line", source: "protomaps", "source-layer": "roads",
    filter: ["all", ["in", ["get", "kind"], ["literal", kinds]], ...(extra || [])],
    layout: { "line-cap": "round", "line-join": "round" },
    paint: { "line-color": color, "line-width": ["interpolate", ["exponential", 1.6], ["zoom"], ...widths] },
  });
  return {
    version: 8,
    glyphs: base + "/app/fonts/{fontstack}/{range}.pbf",
    sources: {
      protomaps: { type: "vector", url: "pmtiles://" + pmtilesUrl },
    },
    layers: [
      { id: "bg", type: "background", paint: { "background-color": c.bg } },
      { id: "earth", type: "fill", source: "protomaps", "source-layer": "earth", paint: { "fill-color": c.land } },
      { id: "landcover", type: "fill", source: "protomaps", "source-layer": "landcover",
        paint: { "fill-color": c.park, "fill-opacity": 0.7 } },
      { id: "landuse", type: "fill", source: "protomaps", "source-layer": "landuse",
        filter: ["in", ["get", "kind"], ["literal", ["park", "forest", "wood", "nature_reserve", "grassland", "cemetery", "golf_course", "recreation_ground"]]],
        paint: { "fill-color": c.park } },
      { id: "water", type: "fill", source: "protomaps", "source-layer": "water", paint: { "fill-color": c.water } },
      { id: "buildings", type: "fill", source: "protomaps", "source-layer": "buildings", minzoom: 14,
        paint: { "fill-color": c.building } },
      { id: "boundaries", type: "line", source: "protomaps", "source-layer": "boundaries",
        paint: { "line-color": c.boundary, "line-dasharray": [3, 2], "line-width": 1 } },
      road("road-minor-casing", ["minor_road", "other"], c.casing, [12, 0.5, 18, 14]),
      road("road-minor", ["minor_road", "other"], c.minor, [12, 0.3, 18, 10]),
      road("road-medium", ["medium_road"], c.medium, [8, 0.5, 18, 18]),
      road("road-major", ["major_road"], c.major, [6, 0.5, 18, 22]),
      road("road-highway", ["highway"], c.highway, [5, 0.8, 18, 26]),
      { id: "road-labels", type: "symbol", source: "protomaps", "source-layer": "roads", minzoom: 13,
        filter: ["has", "name"],
        layout: { "symbol-placement": "line", "text-field": ["get", "name"], "text-font": ["Noto Sans Regular"],
                  "text-size": 12 },
        paint: { "text-color": c.label, "text-halo-color": c.labelHalo, "text-halo-width": 1.5 } },
      { id: "places", type: "symbol", source: "protomaps", "source-layer": "places",
        filter: ["==", ["get", "kind"], "locality"],
        layout: { "text-field": ["get", "name"], "text-font": ["Noto Sans Medium"],
                  "text-size": ["interpolate", ["linear"], ["zoom"], 6, 12, 14, 18] },
        paint: { "text-color": c.label, "text-halo-color": c.labelHalo, "text-halo-width": 1.5 } },
    ],
  };
}
