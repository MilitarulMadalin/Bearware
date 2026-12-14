# Harta ArcGIS – BearWare (Marta)

Task-uri: T1 hartă, T2 strat observații, T3 popup, T20 set de date GeoJSON,
T5 zone de evitare, T6 traseu care ocolește urșii, T16 hartă de densitate.

## Fișiere

| Fișier | Ce conține |
| --- | --- |
| `index.html` | pagina cu harta și panoul „Traseu sigur” |
| `js/map.js` | toată logica hărții |
| `css/map.css` | stilurile panoului de pe hartă |
| `data/sightings.geojson` | 18 observații de probă (Bucegi, Piatra Craiului) |
| `js/arcgis-config.example.js` | model pentru fișierul cu cheia ArcGIS |

## Cum pornești

1. Copiază `js/arcgis-config.example.js` în `js/arcgis-config.js` și pune cheia ta ArcGIS
   (developers.arcgis.com → API keys; privilegii: Basemaps și Routing).
   `arcgis-config.js` e în `.gitignore`, nu se urcă pe GitHub.
2. Din folderul `frontend` pornește un server local:
   `python -m http.server 8080`
3. Deschide http://localhost:8080/index.html
   (cu dublu-click pe fișier nu merge: browserul nu lasă pagina să citească fișierul GeoJSON).

## Ce testezi

1. Harta pornește pe Bucegi și Piatra Craiului cu 18 puncte: roșu = urs, portocaliu = urme.
2. Click pe un punct → popup cu tipul, data, descrierea și autorul.
3. În jurul observațiilor din ultimele 30 de zile apar cercuri roșii de 500 m (zone de evitare).
   Cele 4 observații din octombrie nu au cerc. Butonul „Ascunde zonele de evitare” le ascunde.
4. „Alege start” → click lângă Sinaia; „Alege destinație” → click în Bușteni; „Traseu sigur”.
   Traseul albastru ocolește cercurile, iar în panou apar indicațiile.
   Dacă zonele blochează drumul, apare „Nu există traseu sigur” și butonul pentru ruta fără ocolire.
5. „Hartă de densitate” comută punctele într-un heatmap.

## Pentru colegi

- Filtre (Mădălin): `window.BearMap.aplicaFiltru({ tip: "bear", zile: 7 })`,
  `tip` = `"bear"` / `"track"` / `null`, `zile` = `7` / `30` / `null`.
- La M3 stratul citește observațiile din API (`GET /sightings`) în loc de fișierul GeoJSON.
