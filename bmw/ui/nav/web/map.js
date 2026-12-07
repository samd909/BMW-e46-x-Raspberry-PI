// Brug tussen Python en MapLibre. Python roept window.bmw.* aan; meldingen terug gaan via console.log("BMW:...").
(function () {
  const params = new URLSearchParams(location.search);
  const base = location.origin;
  const tiles = params.get("tiles");           // bv. /data/nl.pmtiles
  const startNight = params.get("night") !== "0";
  const msg = document.getElementById("msg");
  const say = (t) => { msg.textContent = t; msg.style.display = t ? "flex" : "none"; };
  const emit = (k, v) => console.log("BMW:" + k + ":" + v);

  if (!tiles) { say("GEEN KAART"); return; }
  if (!window.maplibregl || !window.pmtiles) { say("KAARTBIBLIOTHEEK ONTBREEKT"); return; }

  const protocol = new pmtiles.Protocol();
  maplibregl.addProtocol("pmtiles", protocol.tile);

  let night = startNight, follow = true, headingUp = true, lastPos = null;
  const map = new maplibregl.Map({
    container: "map", style: buildStyle(base + tiles, base, night),
    center: [5.47, 51.44], zoom: 13, minZoom: 5, maxZoom: 17, pitch: 0,
    attributionControl: false, fadeDuration: 0, dragRotate: false,
  });
  map.touchZoomRotate.disableRotation();

  const el = document.createElement("div");
  el.className = "me";
  el.innerHTML = '<svg viewBox="0 0 44 44"><path d="M22 4 L36 38 L22 30 L8 38 Z" fill="#FF4A1C" stroke="#000" stroke-width="2"/></svg>';
  const marker = new maplibregl.Marker({ element: el, rotationAlignment: "map", pitchAlignment: "map" });

  map.on("error", (e) => { emit("error", (e.error && e.error.message) || "kaartfout"); });
  map.on("dragstart", () => { if (follow) { follow = false; emit("follow", 0); } });
  map.on("load", () => emit("ready", 1));

  function zoomFor(speedKmh) {          // automatisch uitzoomen op hogere snelheid
    if (speedKmh > 100) return 13; if (speedKmh > 70) return 14; if (speedKmh > 30) return 15; return 16;
  }

  window.bmw = {
    setPosition(lat, lon, heading, speedKmh) {
      lastPos = { lat, lon, heading, speedKmh };
      // heading-up: pijl blijft recht omhoog op het scherm; north-up: pijl draait mee met de koers
      marker.setRotationAlignment(headingUp ? "viewport" : "map").setLngLat([lon, lat])
            .setRotation(headingUp ? 0 : heading).addTo(map);
      if (follow) {
        map.easeTo({ center: [lon, lat], bearing: headingUp ? heading : 0, zoom: zoomFor(speedKmh),
                     duration: 950, easing: (t) => t });
      }
    },
    setFollow(on) {
      follow = on; emit("follow", on ? 1 : 0);
      if (on && lastPos) this.setPosition(lastPos.lat, lastPos.lon, lastPos.heading, lastPos.speedKmh);
    },
    setHeadingUp(on) {
      headingUp = on;
      if (!on) map.easeTo({ bearing: 0, duration: 400 });
      if (lastPos) this.setPosition(lastPos.lat, lastPos.lon, lastPos.heading, lastPos.speedKmh);
    },
    zoomBy(d) { follow = false; emit("follow", 0); map.easeTo({ zoom: map.getZoom() + d, duration: 250 }); },
    setNight(on) {
      if (on === night) return;
      night = on; map.setStyle(buildStyle(base + tiles, base, night));
    },
  };
})();
