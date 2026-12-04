"""Katalog der Editionscover. Bilddateien liegen beim Deployment im Datenordner."""
import json
from pathlib import Path

from . import db

with (Path(__file__).resolve().parents[1] / "extra" / "editionscover.json").open(encoding="utf-8") as datei:
    KATALOG = json.load(datei)


def bild(edition):
    ordner = Path(db.data_dir()) / "cover"
    for endung in (".png", ".jpg"):
        name = edition + endung
        if (ordner / name).is_file():
            return "/cover/" + name
    return ""
