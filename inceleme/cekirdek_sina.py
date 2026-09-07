"""Referans kanalı ve spektral integrasyon bulgularını tekrar üretir."""
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from danisman.tavsiye import FiltreDanismani, kayit_olustur
from danisman.sinyal.ekg_kaynak import sentetik_ekg
from danisman.ozellikler import _yuksek_frekans_gucu

advisor = FiltreDanismani.yukle(ROOT / "ciktilar/model.json", ROOT / "ciktilar/ortam_modeli.json")
x = sentetik_ekg(np.arange(2500) / 250, 72)
y, advice = advisor.filtrele(kayit_olustur(x, 250, referans=x))
reference = {
    "case": "EKG copied into reference channel", "method": advice.yontem_adi,
    "output_to_input_rms_ratio": float(np.sqrt(np.mean(y[250:] ** 2) / np.mean(x[250:] ** 2))),
}
frequencies = np.arange(0, 125.01, .25)
psd = np.ones_like(frequencies)
mask = (frequencies >= 45) & (frequencies <= .95 * 125)
for harmonic in (1, 2, 3):
    mask &= ~((frequencies >= 50 * harmonic - 1) & (frequencies <= 50 * harmonic + 1))
expected = float(psd[mask].sum() * .25)
actual = _yuksek_frekans_gucu(frequencies, psd, 250, 50)
spectrum = {"case": "Uniform PSD with excluded mains bins", "actual": actual,
            "expected_bin_sum": expected, "relative_error": actual / expected - 1}
out = ROOT / "inceleme/sonuclar"
out.mkdir(parents=True, exist_ok=True)
for name, result in (("referans_sinamasi", reference), ("spektrum_sinamasi", spectrum)):
    (out / f"{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))
