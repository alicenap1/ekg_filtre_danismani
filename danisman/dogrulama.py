"""Dış ölçümler için ortak veri ve referans kanalı denetimleri."""

import numpy as np


def kaydi_dogrula(kayit, min_sure_s=4.0, referansi_denetle=True):
    if not np.isfinite(kayit.fs) or not 100 <= kayit.fs <= 2000:
        raise ValueError("Örnekleme frekansı 100–2000 Hz arasında olmalı.")
    sinyal = np.asarray(kayit.sinyal, dtype=float)
    if sinyal.ndim != 1 or len(sinyal) < max(2, int(min_sure_s * kayit.fs)):
        raise ValueError(f"EKG tek boyutlu ve en az {min_sure_s:g} saniye uzunluğunda olmalı.")
    if not np.all(np.isfinite(sinyal)):
        raise ValueError("EKG sütununda eksik, NaN veya sonsuz değer var. Veriyi düzeltip tekrar yükleyin.")
    if np.max(np.abs(sinyal)) > 1e9:
        raise ValueError("Sinyal genliği çok büyük. Sütun seçimini ve birimi kontrol edin.")
    if np.ptp(sinyal) <= max(1e-12, np.max(np.abs(sinyal)) * 1e-12):
        raise ValueError("Sinyal düz çizgi: EKG analizi için değişen bir ölçüm gerekli.")
    fark = np.diff(sinyal)
    if np.all(fark >= 0) or np.all(fark <= 0):
        raise ValueError("Seçilen sütun zaman veya sıralama sütununa benziyor. EKG sütununu seçin.")
    if kayit.referans is not None:
        ref = np.asarray(kayit.referans, dtype=float)
        if ref.shape != sinyal.shape or not np.all(np.isfinite(ref)):
            raise ValueError("Referans kanalı EKG ile aynı uzunlukta ve tüm değerleri sonlu olmalı.")
        if np.max(np.abs(ref)) > 1e9:
            raise ValueError("Referans genliği çok büyük. Sensör birimini kontrol edin.")
        if referansi_denetle:
            if np.std(ref) <= 1e-12:
                raise ValueError("Referans kanalı sabit; adaptif filtre için kullanılamaz.")
            if abs(float(np.corrcoef(sinyal, ref)[0, 1])) >= .98:
                raise ValueError("Referans EKG'nin kopyası veya çok benzeri. İkinci EKG derivasyonu gürültü referansı olarak kullanılamaz.")
    return sinyal
