"""Instagram Graph API는 '공개 URL'의 이미지만 받으므로, 로컬 이미지를 공개 URL로 만든다."""
from __future__ import annotations

import base64
from pathlib import Path

import requests

from .config import OUTPUT_DIR, env


def public_url(path: Path) -> str:
    base = env("PUBLIC_BASE_URL")
    if base:
        # output/ 폴더를 그대로 웹 서버(S3, GitHub Pages 등)에 동기화해 둔 경우
        rel = path.resolve().relative_to(OUTPUT_DIR.resolve()).as_posix()
        return f"{base.rstrip('/')}/{rel}"

    key = env("IMGBB_API_KEY")
    if key:
        with open(path, "rb") as f:
            payload = {"key": key, "image": base64.b64encode(f.read()).decode()}
        r = requests.post("https://api.imgbb.com/1/upload", data=payload, timeout=60)
        r.raise_for_status()
        return r.json()["data"]["url"]

    raise RuntimeError("이미지 공개 URL 방법이 없습니다. .env에 IMGBB_API_KEY 또는 PUBLIC_BASE_URL을 설정하세요.")
