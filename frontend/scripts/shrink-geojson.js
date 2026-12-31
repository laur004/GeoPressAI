// Rotunjeste coordonatele si elimina punctele consecutive identice/foarte apropiate.
// Utilizare (din folderul frontend): node scripts/shrink-geojson.js
const fs = require('fs');
const src = '../data/romania_judete.geojson';
const dst = 'public/romania_judete.min.geojson';
const D = 3; // zecimale (~100 m) - suficient pentru o harta pe judete
const r = (n) => Number(n.toFixed(D));

const ring = (pts) => {
  const out = [];
  for (const [x, y] of pts) {
    const p = [r(x), r(y)];
    const last = out[out.length - 1];
    if (!last || last[0] !== p[0] || last[1] !== p[1]) out.push(p);
  }
  return out.length >= 4 ? out : pts.map(([x, y]) => [r(x), r(y)]);
};

const gj = JSON.parse(fs.readFileSync(src, 'utf8'));
for (const f of gj.features) {
  const g = f.geometry;
  if (g.type === 'Polygon') g.coordinates = g.coordinates.map(ring);
  else if (g.type === 'MultiPolygon') g.coordinates = g.coordinates.map((poly) => poly.map(ring));
}
fs.writeFileSync(dst, JSON.stringify(gj));
console.log('OK', (fs.statSync(dst).size / 1024 / 1024).toFixed(2), 'MB');
