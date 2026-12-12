// Usage: node sensitivity.js <dashboard.html> — how big a positivity jump triggers Watch / Act now
const fs = require("fs");
const page = fs.readFileSync(process.argv[2], "utf8");
const blob = page.match(/<script>const DATA=([\s\S]*?);<\/script>/)[1];
const calc = page.match(/\/\*CALC_START\*\/([\s\S]*?)\/\*CALC_END\*\//)[1];
const DATA = JSON.parse(blob.replace(/<\\\//g, "</"));
const C = new Function("DATA", calc + "; return C;")(DATA);
const net = C.network({ ty: null, ag: null, dx: null });
const rec = net.rows.map(r => r.w.recent.res).sort((a, b) => a - b), prev = net.rows.map(r => r.w.prev.res).sort((a, b) => a - b);
const q = (a, f) => a[Math.floor(f * (a.length - 1))];
console.log("tests with a result per community, last 13 weeks: min", rec[0], "median", q(rec, .5), "max", rec[rec.length - 1], "| previous 12 months median", q(prev, .5));
const base = 0.426, m = net.m;
for (const n of [10, q(rec, .5), 40, 80]) {
  const np = Math.round(n * 4), kp = Math.round(np * base);
  let watch = null, act = null;
  for (let k = 0; k <= n; k++) {
    const pv = 1 - C.pGreater(k + .5, n - k + .5, kp + .5, np - kp + .5);
    if (watch == null && pv <= C.ALPHA) watch = k;
    if (act == null && pv <= C.ALPHA / m) act = k;   // top of the BH list: q = pv * m
  }
  console.log(`recent n=${n} (previous ${np} at ${Math.round(base * 100)}%): Watch from ${watch}/${n} = ${Math.round(watch / n * 100)}%, Act now from ${act == null ? "never" : act + "/" + n + " = " + Math.round(act / n * 100) + "%"} (if it is the only signal)`);
}
