"""Sistemin her katmaninda dolasan degismez (immutable) kayit yapisi."""

from dataclasses import dataclass, field, replace

import numpy as np


@dataclass(frozen=True)
class Kayit:
    """Bir EKG olcumu ve onunla ilgili bilinen her sey.

    sinyal   : gurultulu (olculen) EKG
    fs       : ornekleme frekansi (Hz)
    referans : ANC icin ikinci kanal; cihazda yoksa None
    temiz    : ground truth; yalnizca simulasyonda bilinir, gercek olcumde None
    ortam_adi: simulasyonda uretildigi ortamin adi; gercek olcumde None
    """

    sinyal: np.ndarray
    fs: float
    referans: np.ndarray | None = None
    temiz: np.ndarray | None = None
    ortam_adi: str | None = None
    ek_bilgi: dict = field(default_factory=dict)

    @property
    def referans_var(self):
        return self.referans is not None

    @property
    def sure_s(self):
        return len(self.sinyal) / self.fs

    def sinyalle(self, yeni_sinyal):
        """Sinyali degistirilmis yeni bir kayit dondurur (yerinde degistirmez)."""
        return replace(self, sinyal=np.asarray(yeni_sinyal, dtype=float))
