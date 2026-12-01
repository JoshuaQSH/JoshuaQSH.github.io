(() => {
  "use strict";
  const root = document.getElementById("poetry-atlas");
  const node = id => document.getElementById("atlas-" + id);
  const poems = JSON.parse(node("data").textContent);
  const entries = [...root.querySelectorAll("[data-poem]")];
  const byRegion = new Map(), byCity = new Map(), bySite = new Map();
  const cityKey = p => p.region + "/" + p.city;
  const siteKey = p => p.lat + "," + p.lng;
  const byId = new Map();
  poems.forEach((poem, i) => {
    byId.set(poem.id, i);
    for (const [groups, key] of [[byRegion, poem.region], [byCity, cityKey(poem)], [bySite, siteKey(poem)]]) {
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(i);
    }
  });
  let active = 0, map, regions;
  const markers = new Map();
  const overview = [[18, 73], [54, 135.2]];
  function el(tag, content, className) {
    const item = document.createElement(tag);
    item.textContent = content;
    if (className) item.className = className;
    return item;
  }
  function frameChina() {
    map.fitBounds(overview, {padding: [15, 16], animate: false});
  }
  function onNarrowScreen() {
    return window.matchMedia("(max-width: 680px)").matches;
  }
  function revealPoem() {
    if (onNarrowScreen()) node("reader").scrollIntoView({block: "start"});
  }
  function regionStyle(feature) {
    const current = feature.properties.id === poems[active].region;
    return {weight: current ? 1.8 : 0.85, color: current ? "#943b31" : "#607668",
      fillColor: current ? "#e88366" : "#dbe8c5", fillOpacity: current ? 0.38 : 0.12};
  }
  function syncMap(focus) {
    const selected = markers.get(siteKey(poems[active]));
    if (!selected) return;
    markers.forEach(marker => {
      const isCurrent = marker === selected;
      marker.getElement()?.classList.toggle("current", isCurrent);
      marker.setZIndexOffset(isCurrent ? 1000 : 0);
      if (isCurrent) marker.openTooltip();
      else marker.closeTooltip();
    });
    regions?.setStyle(regionStyle);
    if (focus && !map.getBounds().pad(-0.12).contains(selected.getLatLng())) {
      map.panTo(selected.getLatLng(), {animate: false});
    }
  }
  function read(index, {focus = true, updateHash = true} = {}) {
    active = (index + poems.length) % poems.length;
    const p = poems[active];
    const location = el("span", [...new Set([p.province, p.city, p.place])].join("  /  "));
    node("location").replaceChildren(el("i", "", "atlas-dot"), location);
    const title = el("h2", p.title);
    const meta = el("p", p.era + " · " + p.author + (p.excerpt ? "　节选" : ""), "atlas-byline");
    const verse = el("div", "", "atlas-verse");
    p.lines.forEach(line => verse.append(el("p", line)));
    const source = el("a", "查阅原文 ↗", "atlas-source");
    source.href = p.source;
    source.target = "_blank";
    source.rel = "noopener noreferrer";
    node("poem").replaceChildren(title, meta, verse, el("h3", "释读"), el("p", p.reading, "atlas-reading"), source);
    const local = byCity.get(cityKey(p));
    node("related").hidden = local.length < 2;
    if (local.length > 1) {
      node("city-label").textContent = p.city + "诗词 · " + local.length + "篇";
      node("city-poems").replaceChildren(...local.map(i => new Option(poems[i].title + " · " + poems[i].author, poems[i].id)));
      node("city-poems").value = p.id;
    }
    node("page").textContent = String(active + 1).padStart(2, "0") + "  /  " + poems.length;
    entries.forEach(a => {
      if (a.dataset.poem === p.id) a.setAttribute("aria-current", "true");
      else a.removeAttribute("aria-current");
    });
    if (updateHash) history.replaceState(null, "", "#poem-" + p.id);
    syncMap(focus);
  }
  function readHash() {
    const index = byId.get(location.hash.slice("#poem-".length));
    if (index !== undefined) read(index, {updateHash: false});
  }
  read(0, {updateHash: false});
  readHash();
  window.addEventListener("hashchange", readHash);
  node("city-poems").addEventListener("change", event => read(byId.get(event.target.value)));
  node("prev").addEventListener("click", () => read(active - 1));
  node("next").addEventListener("click", () => read(active + 1));
  for (const link of entries) link.addEventListener("click", event => {
    if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    read(byId.get(link.dataset.poem));
    node(onNarrowScreen() ? "reader" : "work").scrollIntoView({block: "start"});
  });
  node("search").addEventListener("input", event => {
    const query = event.target.value.trim().toLowerCase();
    let shown = 0;
    for (const link of entries) {
      const p = poems[byId.get(link.dataset.poem)];
      link.hidden = ![p.province, p.city, p.place, p.title, p.author, p.era].join(" ").toLowerCase().includes(query);
      if (!link.hidden) shown++;
    }
    node("empty").hidden = shown !== 0;
  });

  const work = node("work"), expand = node("expand");
  const dialog = document.createElement("dialog");
  dialog.className = "atlas-presentation";
  dialog.setAttribute("aria-label", "展开地图");
  work.after(dialog);
  function resizeMap() {
    if (!map) return;
    map.invalidateSize({animate: false});
  }
  expand.addEventListener("click", () => {
    if (dialog.open) { dialog.close(); return; }
    dialog.append(work);
    dialog.showModal();
    expand.textContent = "收起地图 ×";
    expand.setAttribute("aria-pressed", "true");
    expand.focus();
    resizeMap();
  });
  dialog.addEventListener("close", () => {
    dialog.before(work);
    expand.textContent = "展开地图";
    expand.setAttribute("aria-pressed", "false");
    expand.focus({preventScroll: true});
    resizeMap();
  });
  async function draw() {
    map = L.map(node("map"), {zoomControl: false, attributionControl: false, zoomSnap: 0.1,
      zoomDelta: 0.75, minZoom: 1.75, maxZoom: 9, maxBounds: [[0, 47], [66, 159]],
      maxBoundsViscosity: 0.85, scrollWheelZoom: false});
    frameChina();
    L.imageOverlay(root.dataset.relief, [[0, 47], [66, 159]], {alt: ""}).addTo(map);
    const labelPane = map.createPane("atlasLabelPane");
    labelPane.style.zIndex = 410;
    labelPane.style.pointerEvents = "none";
    for (const [name, lat, lng] of [["青藏高原", 32.3, 88.6], ["塔里木盆地", 39.2, 82.1],
      ["内蒙古高原", 43.3, 112.5], ["黄海", 35.6, 124], ["东海", 28.6, 126], ["南海", 17.2, 114]]) {
      L.marker([lat, lng], {pane: "atlasLabelPane", interactive: false, keyboard: false,
        icon: L.divIcon({className: "atlas-terrain-label", html: el("span", name), iconSize: [80, 20], iconAnchor: [40, 10]})}).addTo(map);
    }
    L.control.scale({position: "bottomleft", imperial: false, maxWidth: 74}).addTo(map);
    node("plus").onclick = () => map.zoomIn();
    node("minus").onclick = () => map.zoomOut();
    node("home").onclick = frameChina;
    node("locate").onclick = () => {
      map.setView(markers.get(siteKey(poems[active])).getLatLng(), Math.max(6, map.getZoom()), {animate: false});
      if (onNarrowScreen()) node("work").scrollIntoView({block: "start"});
    };
    map.on("zoomend", () => {
      node("plus").disabled = map.getZoom() >= map.getMaxZoom();
      node("minus").disabled = map.getZoom() <= map.getMinZoom();
    });
    new ResizeObserver(resizeMap).observe(node("map"));
    bySite.forEach((indexes, key) => {
      const p = poems[indexes[0]];
      const count = indexes.length > 1 ? " · " + indexes.length + "篇" : "";
      const label = [...new Set([p.province, p.place])].join(" · ") + count;
      const marker = L.marker([p.lat, p.lng], {title: label, alt: label, riseOnHover: true,
        icon: L.divIcon({className: "atlas-pin", iconSize: [22, 22], iconAnchor: [11, 11]})});
      marker.bindTooltip(el("span", p.place + count), {direction: "top", offset: [0, -7], className: "atlas-pin-label"});
      marker.on("click", () => { read(indexes.includes(active) ? active : indexes[0]); revealPoem(); });
      marker.on("mouseout blur", () => { if (indexes.includes(active)) marker.openTooltip(); });
      markers.set(key, marker.addTo(map));
    });
    syncMap(false);
    const response = await fetch(root.dataset.regions);
    if (!response.ok) throw new Error(String(response.status));
    regions = L.geoJSON(await response.json(), {style: regionStyle, onEachFeature(feature, layer) {
      const indexes = byRegion.get(feature.properties.id);
      if (!indexes) return;
      layer.bindTooltip(el("span", poems[indexes[0]].province), {sticky: true, className: "atlas-pin-label"});
      layer.on("mouseover", () => layer.setStyle({weight: 1.8, fillOpacity: 0.28}));
      layer.on("mouseout", () => layer.setStyle(regionStyle(feature)));
      layer.on("click", () => {
        read(indexes.includes(active) ? active : indexes[0], {focus: false});
        map.fitBounds(layer.getBounds(), {maxZoom: 6.5, padding: [22, 22], animate: false});
        revealPoem();
      });
    }}).addTo(map);
  }
  draw().catch(() => { node("map-error").hidden = false; });
})();
