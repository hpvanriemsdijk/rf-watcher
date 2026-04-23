from pathlib import Path

from fastapi.templating import Jinja2Templates

BASE = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE / "templates"))

_TAG_CLASS: dict[str, str] = {
    "neighbor": "rf-tag--green",
    "buurman": "rf-tag--green",
    "self": "rf-tag--green",
    "eigen": "rf-tag--green",
    "vehicle": "rf-tag--blue",
    "voertuig": "rf-tag--blue",
    "unknown": "rf-tag--red",
    "onbekend": "rf-tag--red",
    "suspect": "rf-tag--amber",
    "verdacht": "rf-tag--amber",
    "nightly": "rf-tag--amber",
    "nachtelijk": "rf-tag--amber",
    "sensor": "rf-tag--gray",
}


def tag_class(name: str) -> str:
    return _TAG_CLASS.get((name or "").strip().lower(), "rf-tag--default")


templates.env.filters["tag_class"] = tag_class
