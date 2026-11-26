"""환경변수(.env)와 계정 프로필(profile.json) 로딩."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

OUTPUT_DIR = ROOT / "output"
QUEUE_PATH = ROOT / "queue.json"


@dataclass
class Profile:
    account_name: str = "@my_account"
    niche: str = "자기계발"
    target_audience: str = "20~30대 직장인"
    tone: str = "친근하고 간결한 존댓말"
    cta_keyword: str = "자료"
    cta_offer: str = "체크리스트"
    brand_colors: list[str] = field(default_factory=lambda: ["#1E1B3A", "#8B5CF6", "#F472B6"])
    language: str = "ko"
    hashtag_count: int = 12
    posting_times: list[str] = field(default_factory=lambda: ["12:00", "19:30"])

    @classmethod
    def load(cls, path: str | Path | None = None) -> "Profile":
        path = Path(path) if path else ROOT / "profile.json"
        if not path.exists():
            path = ROOT / "profile.example.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()
