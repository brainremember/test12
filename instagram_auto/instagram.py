"""Instagram Graph API(Content Publishing)로 단일 이미지/캐러셀 게시."""
from __future__ import annotations

import time
from pathlib import Path

import requests

from .config import env


class InstagramError(RuntimeError):
    pass


class InstagramClient:
    def __init__(self) -> None:
        self.user_id = env("IG_USER_ID")
        self.token = env("IG_ACCESS_TOKEN")
        if not self.user_id or not self.token:
            raise InstagramError(".env에 IG_USER_ID와 IG_ACCESS_TOKEN을 설정하세요.")
        host = env("IG_GRAPH_HOST", "graph.facebook.com")
        self.version = env("IG_API_VERSION", "v23.0")
        self.base = f"https://{host}/{self.version}"

    def _req(self, method: str, path: str, **params) -> dict:
        params["access_token"] = self.token
        r = requests.request(method, f"{self.base}/{path}", data=params if method == "POST" else None,
                             params=params if method == "GET" else None, timeout=60)
        data = r.json()
        if r.status_code >= 400 or "error" in data:
            raise InstagramError(f"{path}: {data.get('error', data)}")
        return data

    def _wait_ready(self, container_id: str, timeout: int = 300, interval: int = 3) -> None:
        start = time.time()
        while time.time() - start < timeout:
            status = self._req("GET", container_id, fields="status_code").get("status_code")
            if status == "FINISHED":
                return
            if status in ("ERROR", "EXPIRED"):
                raise InstagramError(f"컨테이너 {container_id} 상태: {status}")
            time.sleep(interval)
        raise InstagramError(f"컨테이너 {container_id} 처리 시간 초과")

    def _publish(self, container_id: str, timeout: int = 300, interval: int = 3) -> str:
        self._wait_ready(container_id, timeout, interval)
        return self._req("POST", f"{self.user_id}/media_publish", creation_id=container_id)["id"]

    def post_image(self, image_url: str, caption: str, alt_text: str = "") -> str:
        params = {"image_url": image_url, "caption": caption}
        if alt_text:
            params["alt_text"] = alt_text
        cid = self._req("POST", f"{self.user_id}/media", **params)["id"]
        return self._publish(cid)

    def post_carousel(self, image_urls: list[str], caption: str) -> str:
        if not 2 <= len(image_urls) <= 10:
            raise InstagramError("캐러셀은 2~10장이어야 합니다.")
        children = []
        for url in image_urls:
            children.append(self._req("POST", f"{self.user_id}/media",
                                      image_url=url, is_carousel_item="true")["id"])
        for c in children:
            self._wait_ready(c)
        cid = self._req("POST", f"{self.user_id}/media", media_type="CAROUSEL",
                        children=",".join(children), caption=caption)["id"]
        return self._publish(cid)

    def post_reel(self, video_path: Path, caption: str, cover_url: str = "", thumb_offset_ms: int | None = None,
                  share_to_feed: bool = True, audio_name: str = "") -> str:
        """로컬 영상 파일을 재개 가능 업로드(rupload.facebook.com)로 올린 뒤 릴스로 게시.
        영상은 별도 호스팅이 필요 없다."""
        params = {"media_type": "REELS", "upload_type": "resumable", "caption": caption,
                  "share_to_feed": "true" if share_to_feed else "false"}
        if cover_url:
            params["cover_url"] = cover_url
        elif thumb_offset_ms is not None:
            params["thumb_offset"] = str(thumb_offset_ms)
        if audio_name:
            params["audio_name"] = audio_name[:50]
        container = self._req("POST", f"{self.user_id}/media", **params)
        cid = container["id"]
        upload_uri = container.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{self.version}/{cid}"

        size = video_path.stat().st_size
        with open(video_path, "rb") as f:
            r = requests.post(upload_uri, data=f, timeout=600, headers={
                "Authorization": f"OAuth {self.token}",
                "offset": "0",
                "file_size": str(size),
            })
        body = r.json() if r.content else {}
        if r.status_code >= 400 or not body.get("success", False):
            raise InstagramError(f"영상 업로드 실패: {body or r.text[:300]}")
        # 영상 처리에는 수 분이 걸릴 수 있다
        return self._publish(cid, timeout=900, interval=10)

    def permalink(self, media_id: str) -> str:
        return self._req("GET", media_id, fields="permalink").get("permalink", "")
