import io
import numpy as np
import pandas as pd
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from danisman.tavsiye import FiltreDanismani, kayit_olustur

app = FastAPI(title="EKG Gürültü Filtreleme Danışmanı API")

# Ön yüzün (React/HTML) API'ye sorunsuz bağlanabilmesi için CORS ayarları
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Geliştirme aşamasında her yere açık
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Modelleri uygulama başlarken hafızaya yükle
MODEL_YOLU = "ciktilar/model.json"
ORTAM_MODEL_YOLU = "ciktilar/ortam_modeli.json"

try:
    danisman = FiltreDanismani.yukle(MODEL_YOLU, ORTAM_MODEL_YOLU)
    print("Modeller başarıyla yüklendi!")
except Exception as e:
    print(f"Model yüklenirken hata oluştu: {e}")
    danisman = None


from fastapi.responses import FileResponse

@app.get("/")
def read_root():
    return FileResponse("index.html")


@app.post("/api/tavsiye")
async def tavsiye_al(
    file: UploadFile = File(...),
    fs: float = Form(250.0),
    referans_var: bool = Form(False)
):
    """
    Kullanıcıdan bir EKG sinyali (CSV) alır, modeli çalıştırır ve tavsiyeyi döner.
    CSV formatı beklentisi: Tek sütun EKG verisi veya ilk sütun EKG, ikinci sütun Referans.
    """
    if danisman is None:
        raise HTTPException(status_code=500, detail="Modeller yüklenemedi.")

    if not file.filename.endswith(('.csv', '.txt')):
        raise HTTPException(status_code=400, detail="Lütfen sadece .csv veya .txt dosyası yükleyin.")

    try:
        # Dosyayı belleğe al ve pandas ile oku
        contents = await file.read()
        df = pd.read_csv(io.StringIO(contents.decode('utf-8')), header=None)
        
        # İlk sütunu ana EKG sinyali kabul edelim
        sinyal = df.iloc[:, 0].values
        
        # Eğer referans var işaretlendiyse ve dosyada 2. sütun varsa al
        referans = None
        if referans_var and df.shape[1] > 1:
            referans = df.iloc[:, 1].values

        # Danışmanın beklediği Kayit yapısını oluştur
        kayit = kayit_olustur(sinyal=sinyal, fs=fs, referans=referans)

        # Modeli çalıştırıp tavsiye al
        tavsiye = danisman.tavsiye_et(kayit)

        # Front-end'e dönecek JSON formatı
        return {
            "durum": "basarili",
            "tavsiye": {
                "yontem_adi": tavsiye.yontem_adi,
                "yontem_aciklamasi": tavsiye.yontem_aciklamasi,
                "ortam_tahmini": tavsiye.ortam_tahmini,
                "ortam_guveni": tavsiye.ortam_guveni,
                "gerekce": tavsiye.gerekce,
                "alternatifler": [{"ad": alt[0], "skor": alt[1]} for alt in tavsiye.alternatifler],
            },
            "grafik_verisi": sinyal[:1000].tolist() 
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Sinyal işlenirken bir hata oluştu: {str(e)}")
