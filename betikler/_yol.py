"""Betiklerin proje kokunu iceri aktarabilmesi icin ortak yol ayari."""

import sys
from pathlib import Path

PROJE_KOKU = Path(__file__).resolve().parent.parent
CIKTI_DIZINI = PROJE_KOKU / "ciktilar"

if str(PROJE_KOKU) not in sys.path:
    sys.path.insert(0, str(PROJE_KOKU))

CIKTI_DIZINI.mkdir(exist_ok=True)
