"""Yerel EKG analizi: açık kanal eşleme ve gerçek filtre çıktısı."""
from contextlib import asynccontextmanager
import hashlib
import logging
from pathlib import Path

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from danisman.dogrulama import kaydi_dogrula
from danisman.filtreler import uygun_yontemler
from danisman.spektrum import guc_spektrumu
from danisman.sinyal.ekg_kaynak import sentetik_ekg
from danisman.tavsiye import FiltreDanismani, kayit_olustur
from danisman.web_girdi import MAKS_DOSYA_BAYT, csv_oku, kanallari_sec, sutun_onizle

ROOT = Path(__file__).resolve().parent
LOGGER = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app):
    gain_path = ROOT / "ciktilar/kazanc_modeli.json"
    app.state.danisman = FiltreDanismani.yukle(
        ROOT / "ciktilar/model.json", ROOT / "ciktilar/ortam_modeli.json",
        gain_path if gain_path.exists() else None)
    paths = [ROOT / "ciktilar/model.json", ROOT / "ciktilar/ortam_modeli.json"]
    if gain_path.exists():
        paths.append(gain_path)
    app.state.model_id = hashlib.sha256(b"".join(p.read_bytes() for p in paths)).hexdigest()[:12]
    yield


app = FastAPI(title="EKG Filtre Danışmanı", lifespan=lifespan)


class YuklemeSiniri:
    """Content-Length olmasa da multipart gövdesinin sınırını uygular."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        total = 0
        async def limited_receive():
            nonlocal total
            message = await receive()
            total += len(message.get("body", b""))
            if total > MAKS_DOSYA_BAYT + 64 * 1024:
                raise StarletteHTTPException(413, "Dosya en fazla 8 MB olabilir.")
            return message
        await self.app(scope, limited_receive, send)


app.add_middleware(YuklemeSiniri)


@app.middleware("http")
async def guvenli_yanit(request, call_next):
    size = request.headers.get("content-length")
    if size and size.isdecimal() and int(size) > MAKS_DOSYA_BAYT + 64 * 1024:
        return JSONResponse(status_code=413, content={"detail": "Dosya en fazla 8 MB olabilir."})
    origin = request.headers.get("origin")
    if request.method == "POST" and origin and origin != str(request.base_url).rstrip("/"):
        return JSONResponse(status_code=403, content={"detail": "İsteği uygulamanın kendi sayfasından gönderin."})
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def ana_sayfa():
    return FileResponse(ROOT / "index.html")


@app.get("/api/durum")
def durum(request: Request):
    advisor = request.app.state.danisman
    info = {"model_id": request.app.state.model_id, "surum": advisor.ustveri.get("surum", "v1"),
            "kazanc_modeli": advisor.kazanc_modeli is not None}
    if advisor.kazanc_modeli:
        meta = advisor.kazanc_modeli.veri["ustveri"]
        from danisman.model.kazanc import dagitim_degerlendir
        info["degerlendirme"] = {k: meta[k] for k in ("test_n", "test", "sabit_test", "sinir")}
        info["otomatik_secim"] = dagitim_degerlendir(meta)
    return info


def dosyayi_oku(file):
    content = file.file.read(MAKS_DOSYA_BAYT + 1)
    if len(content) > MAKS_DOSYA_BAYT:
        raise HTTPException(413, "Dosya en fazla 8 MB olabilir.")
    return csv_oku(content, file.filename)


@app.post("/api/onizle")
def onizle(file: UploadFile = File(...)):
    try:
        return sutun_onizle(*dosyayi_oku(file))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/ornek")
def ornek():
    time = np.arange(7500) / 250
    x = sentetik_ekg(time, 72) + .12 * np.sin(2 * np.pi * .25 * time) + .06 * np.sin(2 * np.pi * 50 * time)
    body = "time_s,ecg_mV\n" + "\n".join(f"{t:.4f},{v:.8f}" for t, v in zip(time, x))
    return Response(body, media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="ornek_ekg_250hz.csv"'})


@app.post("/api/tavsiye")
def tavsiye_al(
    request: Request,
    file: UploadFile = File(...),
    fs: float = Form(250),
    ekg_sutunu: int | None = Form(None),
    zaman_sutunu: int = Form(-1),
    referans_sutunu: int = Form(-1),
    referans_turu: str = Form("yok"),
    referans_var: bool = Form(False),
    baslangic_s: float = Form(0),
    yontem: str = Form("otomatik"),
    birim: str = Form("mV"),
):
    try:
        if not np.isfinite(fs) or not 100 <= fs <= 2000:
            raise ValueError("Örnekleme frekansı 100–2000 Hz arasında olmalı.")
        if not np.isfinite(baslangic_s) or baslangic_s < 0:
            raise ValueError("Pencere başlangıcı sıfır veya pozitif olmalı.")
        if birim not in ("mV", "uV", "V", "a.u."):
            raise ValueError("Geçerli bir genlik birimi seçin.")
        if referans_turu not in ("yok", "sebeke", "hareket"):
            raise ValueError("Referans türünü şebeke veya hareket sensörü olarak seçin.")
        ref_requested = referans_var or referans_turu != "yok" or referans_sutunu >= 0
        if ref_requested and (referans_turu == "yok" or referans_sutunu < 0):
            raise ValueError("Referansın hem sütununu hem sensör türünü seçin. İkinci EKG derivasyonu referans değildir.")
        df, names, _ = dosyayi_oku(file)
        signal, ref, channel = kanallari_sec(df, ekg_sutunu, zaman_sutunu, referans_sutunu, fs)
        total_s = len(signal) / fs
        if baslangic_s >= total_s:
            raise ValueError("Pencere başlangıcı kayıt süresinin içinde olmalı.")
        start = int(round(baslangic_s * fs))
        end = min(len(signal), start + int(round(10 * fs)))
        scale = {"mV": 1., "uV": .001, "V": 1000., "a.u.": 1.}[birim]
        record = kayit_olustur(signal[start:end] * scale, fs,
                              None if ref is None else ref[start:end], referans_turu)
        kaydi_dogrula(record)
        advisor = request.app.state.danisman
        advice = advisor.tavsiye_et(record)
        methods = {m.ad: m for m in uygun_yontemler(record)}
        applied = advice.yontem_adi if yontem == "otomatik" else yontem
        if applied not in methods:
            raise ValueError("Seçilen filtre bu kayıt için uygulanabilir değil.")
        result = methods[applied].uygula(record)
        if result.shape != record.sinyal.shape or not np.all(np.isfinite(result)):
            raise ValueError("Filtre kararlı bir sonuç üretemedi. Farklı bir yöntem seçin.")
        f, raw_psd = guc_spektrumu(record.sinyal, fs)
        _, filtered_psd = guc_spektrumu(result, fs)
        timestamps = (df.iloc[start:end, zaman_sutunu].to_numpy(dtype=float)
                      if zaman_sutunu >= 0 else np.arange(start, end) / fs)
        warnings = ["Temiz referans bilinmediği için gerçek SNR kazancı ve pişmanlık hesaplanmaz.",
                    "Çevrimdışı filtreleme: dalga biçimi korunumu ve tanısal uygunluk ayrıca değerlendirilmelidir."]
        if len(record.sinyal) < 10 * fs:
            warnings.append("Kayıt sonundaki pencere 10 saniyeden kısa; eğitim penceresinden farklı.")
        if advice.model_kaynagi == "karar_agaci":
            warnings.append("Bu örnekleme hızı veya referanslı kayıt için sentetik verilerle eğitilen karar ağacı kullanıldı.")
        return {
            "durum": "basarili", "model_id": request.app.state.model_id,
            "tavsiye": {"yontem_adi": advice.yontem_adi, "uygulanan_yontem": applied,
                "yontem_aciklamasi": methods[applied].aciklama,
                "ortam_tahmini": advice.ortam_tahmini,
                "ortam_notu": "Sentetik ortam sınıflarına benzerlik; ölçüm yerinin doğrulanmış tahmini değildir.",
                "gerekce": advice.gerekce, "skor_turu": advice.skor_turu,
                "model_kaynagi": advice.model_kaynagi,
                "deneysel_yontem_adi": advice.deneysel_yontem_adi,
                "otomatik_secim_dogrulandi": advice.otomatik_secim_dogrulandi,
                "alternatifler": [{"ad": a, "skor": s} for a, s in advice.alternatifler]},
            "kayit": {"fs": fs, "birim": "a.u." if birim == "a.u." else "mV", "kanal": names[channel],
                "toplam_sure_s": total_s, "baslangic_s": start / fs, "bitis_s": end / fs,
                "zaman_kaynagi": "dosyadaki_saniye" if zaman_sutunu >= 0 else "ornek_indeksi",
                "zaman_baslangici_s": float(df.iloc[0, zaman_sutunu]) if zaman_sutunu >= 0 else 0.,
                "ornek_sayisi": len(result), "referans_turu": referans_turu},
            "grafik": {"zaman_s": timestamps.tolist(),
                "ham": record.sinyal.tolist(), "filtreli": result.tolist()},
            "spektrum": {"hz": f.tolist(), "ham_db": (10 * np.log10(raw_psd + 1e-20)).tolist(),
                "filtreli_db": (10 * np.log10(filtered_psd + 1e-20)).tolist()},
            "yontemler": [{"ad": a, "aciklama": m.aciklama} for a, m in methods.items()],
            "uyarilar": warnings,
        }
    except (ValueError, KeyError) as exc:
        raise HTTPException(422, str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        LOGGER.exception("EKG analizi başarısız")
        raise HTTPException(500, "Analiz tamamlanamadı. Sunucu günlüğünü kontrol edin.") from exc


app.mount("/static", StaticFiles(directory=ROOT / "static", check_dir=False), name="static")
