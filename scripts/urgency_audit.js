// Usage: node urgency_audit.js <dashboard.html> — urgency per community from the page's own code
const fs = require("fs");
const page = fs.readFileSync(process.argv[2], "utf8");
const blob = page.match(/<script>const DATA=([\s\S]*?);<\/script>/)[1];
const calc = page.match(/\/\*CALC_START\*\/([\s\S]*?)\/\*CALC_END\*\//)[1];
const DATA = JSON.parse(blob.replace(/<\\\//g, "</"));
const C = new Function("DATA", calc + "; return C;")(DATA);
const net = C.network({ ty: null, ag: null, dx: null }), counts = { act: 0, watch: 0, ok: 0 };
net.rows.forEach(r => { counts[r.lv]++; if (r.lv !== "ok") console.log(r.lv.padEnd(6), DATA.communities[r.i].name.padEnd(20), r.s.filter(x => x.level !== "ok").map(x => `${x.key} pv=${x.pv.toFixed(4)} q=${x.q.toFixed(3)}`).join(", ")); });
console.log(counts, "checks:", net.m, "expected below 5% by chance:", (net.m * C.ALPHA).toFixed(1));
console.log(JSON.stringify(net.rows.map(r => r.lv)));
