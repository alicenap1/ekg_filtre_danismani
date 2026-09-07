const assert = require('node:assert/strict');
const {envelope, makeCSV} = require('../static/app.js');
const xs = Array.from({length: 10000}, (_, i) => i / 1000);
const ys = xs.map(() => 0); ys[5051] = 8; ys[8048] = -7;
const points = envelope(xs, ys, 800);
assert.ok(points.length <= 800);
assert.ok(points.some(([x, y]) => y === 8));
assert.ok(points.some(([x, y]) => y === -7));
assert.ok(points.every((p, i) => !i || p[0] >= points[i-1][0]));
const data = {kayit: {birim: 'mV'}, grafik:{zaman_s:[10,10.004],ham:[2,3],filtreli:[1,1.5]}};
assert.equal(makeCSV(data), 'time_s,raw_mV,filtered_mV\n10,2,1\n10.004,3,1.5');
console.log('Grafik uç değerleri ve CSV zaman/değer eşleşmesi doğrulandı.');

// Dosyayı doğrudan açmak artık eksik script ve sessiz düğmeler üretmemeli.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {pathToFileURL, fileURLToPath} = require('node:url');
const root = path.resolve(__dirname, '..');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const base = pathToFileURL(path.join(root, 'index.html'));
for (const match of html.matchAll(/<(?:script|link)\b[^>]*(?:src|href)="([^"]+)"/g)) {
  assert.ok(fs.existsSync(fileURLToPath(new URL(match[1], base))), `Dosyada bulunamayan kaynak: ${match[1]}`);
}
const nodes = new Map();
let calls = 0;
vm.runInNewContext(fs.readFileSync(path.join(root, 'static/app.js'), 'utf8'), {
  window: {location: {protocol:'file:'}},
  document: {getElementById(id) {if (!nodes.has(id)) nodes.set(id, {hidden:true, disabled:false}); return nodes.get(id);}},
  fetch() {calls++; throw new Error('Dosya önizlemesi API çağırmamalı.');}
});
assert.equal(nodes.get('connectionNotice').hidden, false);
assert.equal(nodes.get('analyzeBtn').disabled, true);
assert.equal(nodes.get('demoBtn').disabled, true);
assert.equal(calls, 0);
console.log('Doğrudan dosya açılışında kaynaklar ve uygulamaya yönlendirme doğrulandı.');
