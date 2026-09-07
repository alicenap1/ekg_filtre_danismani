"""Kaydedilmiş dış test özetinden inceleme grafiğini üretir."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
summary = json.loads((ROOT / "sonuclar/nstdb_ozet.json").read_text())
levels = [24, 18, 12, 6, 0, -6]
groups = [summary["by_snr"][str(level)] for level in levels]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                     "axes.spines.top": False, "axes.spines.right": False})
fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), layout="constrained")
fig.suptitle("EKG danışmanı · Bağımsız gürültü stres testi", fontsize=15, fontweight="bold")
for ax in axes:
    ax.set_xticks(range(6), [str(level) for level in levels])
    ax.set_xlabel("NSTDB nominal SNR düzeyi (dB) → daha zor")
    ax.grid(axis="y", alpha=.18)
    ax.set_axisbelow(True)
values = [g["mean_regret_db"] for g in groups]
axes[0].bar(range(6), values, color="#4f46e5", width=.65)
axes[0].set_title("En iyi uygulanabilir filtreye göre kayıp")
axes[0].set_ylabel("Ortalama pişmanlık (dB; düşük daha iyi)")
axes[0].set_ylim(0, max(values) * 1.27)
for i, v in enumerate(values):
    axes[0].text(i, v + .035, f"{v:.2f}", ha="center")
values = [100 * g["worse_than_raw_rate"] for g in groups]
axes[1].bar(range(6), values, color="#dc7040", width=.65)
axes[1].set_title("Ham sinyalden kötü sonuç verilen pencereler")
axes[1].set_ylabel("Kalite kaybı >0,5 dB olan pencere (%)")
axes[1].set_ylim(0, 60)
for i, v in enumerate(values):
    axes[1].text(i, v + 1, f"%{v:.1f}", ha="center")
fig.supxlabel("288 pencere · 2 kaynak kayıt · MLII / 360 Hz · Yeniden eğitim yok\n"
               "Kalite = SNR − 20 × bağıl R genlik hatası; klinik doğrulama değildir.", fontsize=9)
fig.savefig(ROOT / "sonuclar/nstdb_inceleme.png", dpi=160)
plt.close(fig)
