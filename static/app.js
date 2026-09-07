/* Yerel ve bağımlılıksız çizim. Grafik seyreltmesi her kovadaki uçları korur. */
(() => {
  'use strict';
  function envelope(x, y, maxPoints = 1600) {
    if (x.length <= maxPoints) return x.map((t, i) => [t, y[i]]);
    const out = [], size = Math.ceil(x.length / (maxPoints / 2));
    for (let a = 0; a < x.length; a += size) {
      let lo = a, hi = a;
      for (let i = a; i < Math.min(a + size, x.length); i++) {
        if (y[i] < y[lo]) lo = i;
        if (y[i] > y[hi]) hi = i;
      }
      for (const i of lo <= hi ? [lo, hi] : [hi, lo]) out.push([x[i], y[i]]);
    }
    return out;
  }
  function makeCSV(data) {
    const g = data.grafik, unit = data.kayit.birim === 'mV' ? 'mV' : 'au';
    return `time_s,raw_${unit},filtered_${unit}\n` + g.zaman_s.map((t, i) => `${t},${g.ham[i]},${g.filtreli[i]}`).join('\n');
  }
  if (typeof module !== 'undefined') module.exports = { envelope, makeCSV };
  if (typeof document === 'undefined') return;
  const $ = id => document.getElementById(id);
  // Dosya önizlemesinde /api çağrısı yapılamaz. Sessiz ve etkisiz düğmeler
  // yerine çalışan uygulamanın adresini göster; CORS'u gevşetme.
  if (window.location.protocol === 'file:') {
    $('connectionNotice').hidden = false;
    for (const id of ['fileInput', 'demoBtn', 'analyzeBtn', 'mapping']) $(id).disabled = true;
    $('status').textContent = 'Analiz, yukarıdaki EKG uygulamasını aç bağlantısında kullanılabilir.';
    $('versionLabel').textContent = 'Dosya önizlemesi';
    return;
  }
  let currentFile = null, preview = null, result = null, serial = 0, controller = null, busy = false;
  const human = s => String(s).replaceAll('_', ' ');
  const number = (n, digits = 2) => Number(n).toLocaleString('tr-TR', {maximumFractionDigits: digits});
  function message(text = '') { $('error').textContent = text; $('error').hidden = !text; }
  function setBusy(value, text = '') {
    busy = value;
    $('analyzeBtn').disabled = value || !preview;
    $('mapping').disabled = value || !preview;
    for (const id of ['methodInput', 'csvBtn', 'reportBtn']) $(id).disabled = value;
    $('status').textContent = text;
    $('results').setAttribute('aria-busy', String(value));
  }
  function clearResult() {
    result = null; $('results').hidden = true; $('emptyState').hidden = !!preview;
    $('status').textContent = '';
  }
  async function jsonRequest(url, options = {}) {
    let response;
    try { response = await fetch(url, options); }
    catch (err) {
      if (err.name === 'AbortError') throw err;
      throw new Error('Yerel analiz hizmetine bağlanılamadı. Uygulamayı ./baslat.sh ile başlatıp tekrar dene.');
    }
    let data;
    try { data = await response.json(); } catch { throw new Error('Sunucu geçerli yanıt vermedi. Yerel uygulamanın çalıştığını kontrol edin.'); }
    if (!response.ok) {
      const error = Array.isArray(data.detail) ? data.detail.map(d => d.msg).join(' · ') : data.detail;
      throw new Error(error || 'İşlem tamamlanamadı.');
    }
    return data;
  }
  function addOption(select, value, text) {
    const option = document.createElement('option'); option.value = value; option.textContent = text; select.append(option);
  }
  function updateDuration() {
    if (!preview) return;
    const fs = Number($('fsInput').value), seconds = preview.satir_sayisi / fs;
    $('durationNote').textContent = `Toplam ${number(seconds)} saniye. Her analiz 10 saniyelik pencereyi işler (en az 4 saniye).`;
    $('startInput').max = Math.max(0, seconds - 4);
  }
  async function loadFile(file) {
    const id = ++serial;
    controller?.abort(); controller = new AbortController();
    preview = null; currentFile = null; clearResult(); message();
    $('previewPanel').hidden = true; $('mapping').disabled = true;
    if (!file) { $('fileName').textContent = 'Henüz dosya seçilmedi.'; setBusy(false); return false; }
    $('fileName').textContent = file.name;
    if (file.size > 8 * 1024 * 1024) { message('Dosya en fazla 8 MB olabilir.'); setBusy(false); return false; }
    setBusy(true, 'Dosya ve sütunlar okunuyor…');
    try {
      const form = new FormData(); form.append('file', file);
      const data = await jsonRequest('/api/onizle', {method: 'POST', body: form, signal: controller.signal});
      if (id !== serial) return false;
      preview = data; currentFile = file;
      for (const field of ['ecgColumn', 'timeColumn', 'refColumn']) $(field).replaceChildren();
      addOption($('ecgColumn'), '', 'EKG sütununu seçin');
      addOption($('timeColumn'), -1, 'Yok'); addOption($('refColumn'), -1, 'Sütun seçin');
      for (const col of data.sutunlar) {
        const label = `${col.indeks + 1}. ${col.ad}${col.eksik_sayisi ? ' · eksik değer var' : ''}`;
        for (const field of ['ecgColumn', 'timeColumn', 'refColumn']) addOption($(field), col.indeks, label);
      }
      $('ecgColumn').value = data.ekg_adayi ?? '';
      $('timeColumn').value = data.zaman_adayi;
      const timeCol = data.sutunlar.find(c => c.indeks === data.zaman_adayi);
      $('fsInput').value = timeCol?.fs_tahmini && timeCol.fs_tahmini >= 100 && timeCol.fs_tahmini <= 2000 ? Number(timeCol.fs_tahmini.toPrecision(8)) : 250;
      $('refType').value = 'yok'; $('refFields').hidden = true; $('startInput').value = 0;
      $('unitInput').value = 'mV';
      const table = $('previewTable'), head = table.querySelector('thead'), body = table.querySelector('tbody');
      head.replaceChildren(); body.replaceChildren();
      const tr = document.createElement('tr');
      for (const col of data.sutunlar) { const th = document.createElement('th'); th.textContent = col.ad; tr.append(th); }
      head.append(tr);
      for (const row of data.ornekler) {
        const rowEl = document.createElement('tr');
        for (const value of row) { const td = document.createElement('td'); td.textContent = value === null ? '—' : number(value, 5); rowEl.append(td); }
        body.append(rowEl);
      }
      $('previewCount').textContent = `· ${number(data.satir_sayisi, 0)} örnek / ${data.sutunlar.length} sütun`;
      $('previewPanel').hidden = false; $('previewPanel').open = true; $('emptyState').hidden = true;
      updateDuration(); return true;
    } catch (err) {
      if (id === serial && err.name !== 'AbortError') message(err.message);
      return false;
    } finally { if (id === serial) setBusy(false); }
  }
  async function analyze(method = 'otomatik') {
    if (!currentFile || !preview || busy || !$('uploadForm').reportValidity()) return;
    const id = ++serial; controller?.abort(); controller = new AbortController(); message();
    setBusy(true, 'Seçili pencere analiz ediliyor ve filtre uygulanıyor…');
    const form = new FormData(); form.append('file', currentFile);
    const fields = {fs:'fsInput', ekg_sutunu:'ecgColumn', zaman_sutunu:'timeColumn', referans_turu:'refType', baslangic_s:'startInput', birim:'unitInput'};
    for (const [key, field] of Object.entries(fields)) form.append(key, $(field).value);
    form.append('referans_sutunu', $('refType').value === 'yok' ? '-1' : $('refColumn').value);
    form.append('yontem', method);
    try {
      const data = await jsonRequest('/api/tavsiye', {method:'POST', body:form, signal:controller.signal});
      if (id !== serial) return;
      result = data; showResults(method); $('previewPanel').open = false;
      $('status').textContent = 'Analiz tamamlandı.';
    } catch (err) {
      if (id === serial && err.name !== 'AbortError') { clearResult(); message(err.message); }
    } finally { if (id === serial) setBusy(false, result ? 'Analiz tamamlandı.' : ''); }
  }
  function list(id, values) {
    $(id).replaceChildren();
    for (const value of values) { const li = document.createElement('li'); li.textContent = value; $(id).append(li); }
  }
  function showResults(method) {
    const a = result.tavsiye, k = result.kayit;
    $('results').hidden = false; $('emptyState').hidden = true;
    $('filterName').textContent = human(a.uygulanan_yontem);
    $('filterDesc').textContent = a.yontem_aciklamasi;
    $('decisionNote').textContent = method !== 'otomatik' ? 'Seçtiğin yöntem uygulandı; ham sinyal karşılaştırma için korundu.'
      : a.otomatik_secim_dogrulandi ? 'Danışmanın seçtiği yöntem uygulandı.'
      : 'Otomatik seçim doğrulamayı geçmedi; ham sinyal korundu. Yöntem karşılaştırmasından bir filtre seçebilirsin.';
    $('windowMeta').textContent = `Kayıt içi ${number(k.baslangic_s)}–${number(k.bitis_s)} s · ${number(k.fs)} Hz · ${k.birim}`;
    $('modelMeta').textContent = `Model ${result.model_id} · ${k.kanal}`;
    $('methodInput').replaceChildren(); addOption($('methodInput'), 'otomatik', a.otomatik_secim_dogrulandi ? `Danışman seçsin · ${human(a.yontem_adi)}` : 'Otomatik · ham sinyali koru');
    for (const m of result.yontemler) addOption($('methodInput'), m.ad, human(m.ad));
    $('methodInput').value = method;
    const isGain = a.skor_turu === 'beklenen_kazanc';
    $('scoreHeader').textContent = isGain ? 'Deneysel kazanç tahmini' : 'Deneysel kalite tahmini';
    $('scoreNote').textContent = a.otomatik_secim_dogrulandi
      ? 'Ham sinyale göre modelin beklediği bileşik kalite farkı; ölçülmüş SNR artışı değildir.'
      : 'Model otomatik seçim için doğrulamayı geçmedi. Aşağıdaki deneysel tahminler ölçülmüş başarı değildir. Karşılaştırmak için bir filtre seçebilirsin.';
    $('alternatives').replaceChildren();
    for (const item of a.alternatifler) {
      const tr = document.createElement('tr'), name = document.createElement('td'), score = document.createElement('td');
      name.textContent = human(item.ad); score.textContent = `${item.skor > 0 && isGain ? '+' : ''}${number(item.skor)} dB`;
      tr.append(name, score); $('alternatives').append(tr);
    }
    list('rationale', a.gerekce); list('warnings', result.uyarilar);
    $('environment').textContent = `${human(a.ortam_tahmini || 'Bilinmiyor')}. ${a.ortam_notu}`;
    $('zoomInput').value = '10'; $('panInput').value = 0; drawAll();
  }
  function draw(canvas, xs, ys, xlabel, ylabel) {
    if (!xs.length) return;
    const width = Math.max(280, canvas.clientWidth), height = canvas.clientHeight, ratio = window.devicePixelRatio || 1;
    canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio);
    const ctx = canvas.getContext('2d'); ctx.scale(ratio, ratio);
    const left = 62, right = width - 16, top = 18, bottom = height - 45;
    let min = Infinity, max = -Infinity;
    for (const series of ys) for (const value of series) { min = Math.min(min, value); max = Math.max(max, value); }
    const padding = (max - min || 1) * .08; min -= padding; max += padding;
    const xmin = xs[0], xmax = xs.at(-1), xmap = x => left + (x - xmin) / (xmax - xmin || 1) * (right - left);
    const ymap = y => bottom - (y - min) / (max - min) * (bottom - top);
    ctx.font = '12px system-ui'; ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const y = top + (bottom - top) * i / 4;
      ctx.strokeStyle = '#e5e9f1'; ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(right, y); ctx.stroke();
      ctx.fillStyle = '#5c6880'; ctx.textAlign = 'right'; ctx.fillText(number(max - (max - min) * i / 4), left - 8, y + 4);
      const x = left + (right - left) * i / 4;
      ctx.textAlign = 'center'; ctx.fillText(number(xmin + (xmax - xmin) * i / 4, 2), x, bottom + 20);
    }
    ctx.fillStyle = '#5c6880'; ctx.textAlign = 'left'; ctx.fillText(ylabel, left, 11);
    ctx.textAlign = 'center'; ctx.fillText(xlabel, (left + right) / 2, height - 4);
    ctx.save(); ctx.beginPath(); ctx.rect(left, top, right - left, bottom - top); ctx.clip();
    ys.forEach((values, index) => {
      ctx.strokeStyle = index === 0 ? '#939ead' : '#4f46e5'; ctx.lineWidth = index === 0 ? 1 : 1.7;
      ctx.beginPath(); envelope(xs, values, Math.ceil((right - left) * 2)).forEach(([x, y], i) => i ? ctx.lineTo(xmap(x), ymap(y)) : ctx.moveTo(xmap(x), ymap(y))); ctx.stroke();
    });
    ctx.restore();
  }
  function drawAll() {
    if (!result || $('results').hidden) return;
    const k = result.kayit, g = result.grafik, span = Math.min(Number($('zoomInput').value), k.bitis_s - k.baslangic_s);
    $('panInput').max = Math.max(0, k.bitis_s - k.baslangic_s - span);
    $('panInput').disabled = Number($('panInput').max) <= 0;
    const offset = Math.min(Number($('panInput').value), Number($('panInput').max));
    const begin = Math.round(offset * k.fs), end = Math.min(g.ham.length, Math.round((offset + span) * k.fs));
    $('viewRange').textContent = `${number(g.zaman_s[begin])}–${number(g.zaman_s[end - 1] + 1 / k.fs)} s`;
    draw($('signalChart'), g.zaman_s.slice(begin, end), [g.ham.slice(begin, end), g.filtreli.slice(begin, end)], 'Zaman (s)', k.birim);
    const p = result.spektrum; draw($('spectrumChart'), p.hz, [p.ham_db, p.filtreli_db], 'Frekans (Hz)', 'PSD (dB/Hz)');
  }
  function save(name, body, type) {
    const url = URL.createObjectURL(new Blob([body], {type})), a = document.createElement('a');
    a.href = url; a.download = name; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  $('fileInput').addEventListener('change', e => loadFile(e.target.files[0]));
  $('uploadForm').addEventListener('submit', e => {e.preventDefault(); analyze();});
  // Sayısal alan düzenlenirken eski sonucu kaldır. Bunu yalnızca blur/change
  // sırasında yapmak sayfayı mousedown ile mouseup arasında kaydırıp Analiz
  // düğmesine yapılan ilk tıklamayı boşa düşürebilir.
  for (const event of ['input', 'change']) {
    $('mapping').addEventListener(event, () => {clearResult(); updateDuration();});
  }
  $('refType').addEventListener('change', () => {$('refFields').hidden = $('refType').value === 'yok';});
  $('timeColumn').addEventListener('change', () => {
    const col = preview?.sutunlar.find(c => c.indeks === Number($('timeColumn').value));
    if (col?.fs_tahmini && col.fs_tahmini >= 100 && col.fs_tahmini <= 2000) $('fsInput').value = Number(col.fs_tahmini.toPrecision(8));
    updateDuration();
  });
  $('methodInput').addEventListener('change', () => analyze($('methodInput').value));
  for (const id of ['zoomInput', 'panInput']) $(id).addEventListener('input', drawAll);
  new ResizeObserver(drawAll).observe($('signalChart'));
  $('csvBtn').addEventListener('click', () => {if (result && !busy) save(`ekg_${result.kayit.baslangic_s}s_${result.tavsiye.uygulanan_yontem}.csv`, makeCSV(result), 'text/csv;charset=utf-8');});
  $('reportBtn').addEventListener('click', () => {if (result && !busy) save('ekg_analiz.json', JSON.stringify({...result, grafik:undefined, spektrum:undefined}, null, 2), 'application/json');});
  $('demoBtn').addEventListener('click', async () => {
    if (busy) return;
    const requestedAt = serial;
    try {
      const response = await fetch('/api/ornek');
      if (!response.ok) throw new Error('Örnek dosya alınamadı.');
      const blob = await response.blob();
      if (requestedAt !== serial) return;
      if (await loadFile(new File([blob], 'ornek_ekg_250hz.csv', {type:'text/csv'}))) await analyze();
    } catch (err) {message(err.message);}
  });
  jsonRequest('/api/durum').then(data => {$('versionLabel').textContent = `${data.surum} · Model ${data.model_id}`;}).catch(() => {$('versionLabel').textContent = 'Model bilgisi alınamadı.';});
})();
