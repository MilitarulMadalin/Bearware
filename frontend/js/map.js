// BearWare – partea de hartă ArcGIS (Marta)
// Task-uri: T1 hartă, T2 strat observații, T3 popup, T20 date GeoJSON,
//           T5 zone de evitare, T6 rutare care ocolește urșii, T16 hartă de densitate.
//
// Pagina se deschide printr-un server local (nu cu dublu-click), altfel fișierul
// data/sightings.geojson nu poate fi citit. Vezi README-ul din frontend.

const [
  esriConfig,
  GeoJSONLayer,
  GraphicsLayer,
  Graphic,
  FeatureSet,
  RouteParameters,
  route,
  geodesicBufferOperator,
  HeatmapRenderer,
  UniqueValueRenderer,
  networkService,
] = await $arcgis.import([
  "@arcgis/core/config.js",
  "@arcgis/core/layers/GeoJSONLayer.js",
  "@arcgis/core/layers/GraphicsLayer.js",
  "@arcgis/core/Graphic.js",
  "@arcgis/core/rest/support/FeatureSet.js",
  "@arcgis/core/rest/support/RouteParameters.js",
  "@arcgis/core/rest/route.js",
  "@arcgis/core/geometry/operators/geodesicBufferOperator.js",
  "@arcgis/core/renderers/HeatmapRenderer.js",
  "@arcgis/core/renderers/UniqueValueRenderer.js",
  "@arcgis/core/rest/networkService.js",
]);

// ---------------------------------------------------------------------------
// Setări
// ---------------------------------------------------------------------------
const ROUTE_URL =
  "https://route-api.arcgis.com/arcgis/rest/services/World/Route/NAServer/Route_World";
const RAZA_EVITARE_M = 500; // raza zonei de evitare din jurul unei observații
const ZILE_RECENTE = 30; // o observație e „recentă” dacă are cel mult 30 de zile

const CULOARE_URS = [200, 30, 30]; // roșu
const CULOARE_URME = [240, 140, 20]; // portocaliu

// Cheia ArcGIS vine din js/arcgis-config.js (variabila globală esriConfig).
// O copiem explicit în configurația SDK-ului și o trimitem la fiecare cerere de rutare,
// altfel serviciul de rutare cere autentificare cu un cont ArcGIS.
const API_KEY = esriConfig.apiKey || window.esriConfig?.apiKey || null;
if (API_KEY) {
  esriConfig.apiKey = API_KEY;
} else {
  console.warn("Lipsește cheia ArcGIS: creează js/arcgis-config.js după modelul arcgis-config.example.js");
}

// ---------------------------------------------------------------------------
// T1 – harta (componenta <arcgis-map> din index.html)
// ---------------------------------------------------------------------------
const mapElement = document.querySelector("arcgis-map");
await mapElement.viewOnReady();
const view = mapElement.view;

// ---------------------------------------------------------------------------
// T2 + T3 + T20 – stratul cu observații, citit din fișierul GeoJSON
// ---------------------------------------------------------------------------
const simbol = (culoare, marime) => ({
  type: "simple-marker",
  style: "circle",
  color: culoare,
  size: marime,
  outline: { color: [255, 255, 255], width: 1.5 },
});

// Simboluri diferite pentru urs și pentru urme, după câmpul "type"
const rendererNormal = new UniqueValueRenderer({
  field: "type",
  uniqueValueInfos: [
    { value: "bear", label: "Urs", symbol: simbol(CULOARE_URS, 14) },
    { value: "track", label: "Urme de urs", symbol: simbol(CULOARE_URME, 10) },
  ],
});

// T16 – harta de densitate (heatmap): zonele cu multe observații apar roșii
const rendererDensitate = new HeatmapRenderer({
  radius: 25,
  maxDensity: 0.02,
  minDensity: 0,
  colorStops: [
    { ratio: 0, color: "rgba(255, 255, 255, 0)" },
    { ratio: 0.2, color: "rgba(255, 220, 120, 0.6)" },
    { ratio: 0.5, color: "rgba(250, 140, 30, 0.8)" },
    { ratio: 1, color: "rgba(200, 20, 20, 1)" },
  ],
});

// T3 – conținutul popup-ului: tip, dată, descriere, autor și poza (dacă există)
function continutPopup({ graphic }) {
  const a = graphic.attributes;
  const data = new Date(a.observed_at).toLocaleString("ro-RO", {
    day: "numeric",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
  const div = document.createElement("div");
  div.className = "popup-observatie";
  div.innerHTML = `
    <p><strong>Data:</strong> ${data}</p>
    <p>${a.description || ""}</p>
    <p class="popup-autor">Raportat de ${a.user_name || "anonim"}</p>
    ${a.photo_url ? `<img src="${a.photo_url}" alt="Fotografie observație" width="250">` : ""}
  `;
  return div;
}

const observatiiLayer = new GeoJSONLayer({
  url: "data/sightings.geojson",
  title: "Observații urși",
  outFields: ["*"],
  renderer: rendererNormal,
  popupTemplate: {
    title: "{expression/tip}",
    expressionInfos: [
      { name: "tip", expression: "IIf($feature.type == 'bear', 'Urs', 'Urme de urs')" },
    ],
    content: continutPopup,
  },
});

// Straturi grafice: zonele de evitare, punctele de start/destinație și traseul
const zoneLayer = new GraphicsLayer({ title: "Zone de evitare", visible: true });
const traseuLayer = new GraphicsLayer({ title: "Traseu" });

mapElement.map.addMany([zoneLayer, observatiiLayer, traseuLayer]);

// ---------------------------------------------------------------------------
// T5 – zone de evitare: un cerc de 500 m în jurul fiecărei observații recente
// ---------------------------------------------------------------------------
async function citesteObservatii() {
  const rezultat = await observatiiLayer.queryFeatures({
    where: observatiiLayer.definitionExpression || "1=1",
    outFields: ["*"],
    returnGeometry: true,
    outSpatialReference: view.spatialReference, // același sistem de coordonate ca harta
  });
  return rezultat.features;
}

function esteRecenta(observedAt, zile = ZILE_RECENTE) {
  const varstaMs = Date.now() - new Date(observedAt).getTime();
  return varstaMs <= zile * 24 * 60 * 60 * 1000;
}

async function construiesteZoneEvitare(raza = RAZA_EVITARE_M, zile = ZILE_RECENTE) {
  // Operatorii geodezici trebuie încărcați o singură dată înainte de folosire
  if (!geodesicBufferOperator.isLoaded()) {
    await geodesicBufferOperator.load();
  }

  const recente = (await citesteObservatii()).filter((f) =>
    esteRecenta(f.attributes.observed_at, zile)
  );

  // Cercul geodezic ține cont de curbura Pământului (500 m reali pe teren)
  const poligoane = recente.map((f) =>
    geodesicBufferOperator.execute(f.geometry, raza, { unit: "meters" })
  );

  zoneLayer.removeAll();
  zoneLayer.addMany(
    poligoane.map(
      (p) =>
        new Graphic({
          geometry: p,
          symbol: {
            type: "simple-fill",
            color: [220, 30, 30, 0.2],
            outline: { color: [220, 30, 30, 0.8], width: 1 },
          },
        })
    )
  );

  return poligoane;
}

// ---------------------------------------------------------------------------
// T6 – traseu care ocolește zonele de evitare
// ---------------------------------------------------------------------------
const panou = document.getElementById("panou-traseu");
const mesaj = document.getElementById("mesaj-traseu");
const listaIndicatii = document.getElementById("indicatii-traseu");
const btnStart = document.getElementById("btn-start");
const btnDestinatie = document.getElementById("btn-destinatie");
const btnTraseu = document.getElementById("btn-traseu");
const btnFaraBariere = document.getElementById("btn-fara-bariere");
const btnSterge = document.getElementById("btn-sterge-traseu");
const btnZone = document.getElementById("btn-zone");
const btnDensitate = document.getElementById("btn-densitate");

let modSelectie = null; // "start" | "destinatie" | null
let punctStart = null;
let punctDestinatie = null;

function arataMesaj(text, tip = "info") {
  mesaj.textContent = text;
  mesaj.className = `mesaj mesaj-${tip}`;
}

function deseneazaPuncte() {
  traseuLayer.removeAll();
  if (punctStart) {
    traseuLayer.add(
      new Graphic({ geometry: punctStart, symbol: simbol([30, 140, 60], 16) })
    );
  }
  if (punctDestinatie) {
    traseuLayer.add(
      new Graphic({ geometry: punctDestinatie, symbol: simbol([40, 70, 200], 16) })
    );
  }
  btnTraseu.disabled = !(punctStart && punctDestinatie);
}

btnStart.addEventListener("click", () => {
  modSelectie = "start";
  arataMesaj("Dă click pe hartă unde pornești.");
});

btnDestinatie.addEventListener("click", () => {
  modSelectie = "destinatie";
  arataMesaj("Dă click pe hartă unde vrei să ajungi.");
});

// Click pe hartă: alege start/destinație sau, la nevoie, deschide formularul de raportare
mapElement.addEventListener("arcgisViewClick", (event) => {
  const punct = event.detail.mapPoint;
  if (modSelectie === "start") {
    punctStart = punct;
  } else if (modSelectie === "destinatie") {
    punctDestinatie = punct;
  } else {
    return; // fără mod activ, click-ul deschide doar popup-ul observației
  }
  modSelectie = null;
  deseneazaPuncte();
  arataMesaj(
    punctStart && punctDestinatie
      ? "Apasă „Traseu sigur”."
      : "Alege și celălalt punct."
  );
});

// Modul de deplasare „pe jos” al serviciului de rutare (dacă îl găsim)
let modPeJos = null;
async function gasesteModPeJos() {
  if (modPeJos !== null) return modPeJos;
  try {
    const descriere = await networkService.fetchServiceDescription(ROUTE_URL, API_KEY);
    modPeJos =
      descriere.supportedTravelModes.find((m) => m.name === "Walking Time") ||
      descriere.supportedTravelModes.find((m) => /walk/i.test(m.name)) ||
      undefined;
  } catch {
    modPeJos = undefined;
  }
  return modPeJos;
}

async function calculeazaTraseu(cuBariere = true) {
  if (!punctStart || !punctDestinatie) return;
  if (!API_KEY) {
    arataMesaj("Lipsește cheia ArcGIS. Pune fișierul js/arcgis-config.js și reîncarcă pagina.", "eroare");
    return;
  }
  arataMesaj("Se calculează traseul...");
  btnFaraBariere.hidden = true;
  listaIndicatii.innerHTML = "";

  const bariere = cuBariere ? await construiesteZoneEvitare() : [];

  const parametri = new RouteParameters({
    apiKey: API_KEY, // cheia trimisă direct, ca să nu apară fereastra de login ArcGIS
    stops: new FeatureSet({
      features: [new Graphic({ geometry: punctStart }), new Graphic({ geometry: punctDestinatie })],
    }),
    polygonBarriers: new FeatureSet({
      features: bariere.map((p) => new Graphic({ geometry: p })),
    }),
    returnDirections: true,
    directionsLanguage: "ro",
    directionsLengthUnits: "kilometers",
    outSpatialReference: view.spatialReference,
  });
  const mod = await gasesteModPeJos();
  if (mod) parametri.travelMode = mod;

  try {
    const raspuns = await route.solve(ROUTE_URL, parametri);
    const rezultat = raspuns.routeResults[0];

    deseneazaPuncte();
    rezultat.route.symbol = { type: "simple-line", color: [20, 110, 220], width: 4 };
    traseuLayer.add(rezultat.route);
    view.goTo(rezultat.route.geometry.extent.expand(1.3));

    const km = (rezultat.route.attributes.Total_Kilometers ?? 0).toFixed(1);
    arataMesaj(
      cuBariere
        ? `Traseu sigur găsit (${km} km), ocolește ${bariere.length} zone cu urși.`
        : `Traseu FĂRĂ ocolirea urșilor (${km} km). Atenție pe drum!`,
      cuBariere ? "ok" : "atentie"
    );

    for (const pas of rezultat.directions?.features ?? []) {
      const li = document.createElement("li");
      const lungime = pas.attributes.length ? ` (${pas.attributes.length.toFixed(2)} km)` : "";
      li.textContent = pas.attributes.text + lungime;
      listaIndicatii.appendChild(li);
    }
  } catch (eroare) {
    console.error("Eroare la rutare:", eroare);
    const text = String(eroare?.message || eroare);
    if (/token|api key|apikey|403|498|499/i.test(text)) {
      arataMesaj("Cheia API ArcGIS lipsește sau nu are acces la rutare. Vezi js/arcgis-config.js.", "eroare");
    } else if (cuBariere) {
      arataMesaj("Nu există traseu sigur între aceste puncte: zonele cu urși blochează drumul.", "eroare");
      btnFaraBariere.hidden = false;
    } else {
      arataMesaj("Nu s-a găsit niciun traseu între aceste puncte.", "eroare");
    }
  }
}

btnTraseu.addEventListener("click", () => calculeazaTraseu(true));
btnFaraBariere.addEventListener("click", () => calculeazaTraseu(false));

btnSterge.addEventListener("click", () => {
  punctStart = null;
  punctDestinatie = null;
  modSelectie = null;
  listaIndicatii.innerHTML = "";
  btnFaraBariere.hidden = true;
  deseneazaPuncte();
  arataMesaj("Alege un punct de start și o destinație.");
});

// Butonul care arată / ascunde zonele de evitare
btnZone.addEventListener("click", async () => {
  zoneLayer.visible = !zoneLayer.visible;
  if (zoneLayer.visible && zoneLayer.graphics.length === 0) {
    await construiesteZoneEvitare();
  }
  btnZone.textContent = zoneLayer.visible ? "Ascunde zonele de evitare" : "Arată zonele de evitare";
});

// T16 – comutare între simboluri și harta de densitate
btnDensitate.addEventListener("click", () => {
  const eDensitate = observatiiLayer.renderer === rendererDensitate;
  observatiiLayer.renderer = eDensitate ? rendererNormal : rendererDensitate;
  btnDensitate.textContent = eDensitate ? "Hartă de densitate" : "Simboluri normale";
});

// ---------------------------------------------------------------------------
// Funcții folosite de restul aplicației (filtrele lui Mădălin, API-ul la M3)
// ---------------------------------------------------------------------------
// Filtrează observațiile de pe hartă: tip = "bear" | "track" | null, zile = 7 | 30 | null
function aplicaFiltru({ tip = null, zile = null } = {}) {
  const conditii = [];
  if (tip) conditii.push(`type = '${tip === "bear" ? "bear" : "track"}'`);
  if (zile) {
    const deLa = new Date(Date.now() - zile * 24 * 60 * 60 * 1000).toISOString();
    conditii.push(`observed_at >= '${deLa}'`);
  }
  observatiiLayer.definitionExpression = conditii.join(" AND ");
}

window.BearMap = {
  view,
  observatiiLayer,
  aplicaFiltru,
  construiesteZoneEvitare,
  citesteObservatii,
};

// La pornire: arătăm zonele de evitare și centrăm harta pe observații
await observatiiLayer.when();
await construiesteZoneEvitare();
view.goTo(observatiiLayer.fullExtent.expand(1.2));
arataMesaj("Alege un punct de start și o destinație.");
