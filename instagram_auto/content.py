"""Claude로 게시글(후킹·본문·CTA, 캐러셀 슬라이드, 캡션, 해시태그)과 주간 콘텐츠 계획을 생성."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import anthropic

from .config import Profile

MODEL = "claude-opus-5-5"

POST_SCHEMA = {
    "type": "object",
    "properties": {
        "hook": {"type": "string", "description": "첫 슬라이드/첫 줄에 들어갈 강력한 후킹 문장 (25자 이내)"},
        "body_points": {"type": "array", "items": {"type": "string"}},
        "cta": {"type": "string", "description": "댓글/저장/팔로우 유도 문장"},
        "slides": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                },
                "required": ["title", "body"],
                "additionalProperties": False,
            },
        },
        "caption": {"type": "string"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "alt_text": {"type": "string"},
    },
    "required": ["hook", "body_points", "cta", "slides", "caption", "hashtags", "alt_text"],
    "additionalProperties": False,
}

PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "day_offset": {"type": "integer", "description": "오늘=0 기준 며칠 뒤"},
                    "time": {"type": "string", "description": "HH:MM"},
                    "topic": {"type": "string"},
                    "angle": {"type": "string", "description": "어떤 관점/형식으로 풀지"},
                },
                "required": ["day_offset", "time", "topic", "angle"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["items"],
    "additionalProperties": False,
}

SYSTEM = """당신은 인스타그램 성장 전문 콘텐츠 디렉터입니다.
목표: 저장·공유·댓글이 많이 나오는 캐러셀(카드뉴스) 게시물을 만듭니다.

원칙:
- 구조는 HOOK → BODY → CTA. 첫 슬라이드는 스크롤을 멈추게 하는 후킹 한 문장.
- 각 슬라이드는 제목 1줄 + 본문 2~4줄, 한 슬라이드에 한 가지 메시지만.
- 마지막 슬라이드는 CTA (예: "댓글에 '{키워드}' 남기면 {혜택} 보내드려요").
- 계정의 말투를 그대로 따르고, 과장·허위 수치·검증 불가한 약속은 쓰지 않습니다.
- 캡션은 첫 줄에 후킹, 줄바꿈으로 읽기 쉽게, 마지막에 CTA. 해시태그는 캡션에 넣지 말고 hashtags 배열에만 '#' 포함해 넣습니다.
- alt_text는 시각장애인을 위한 이미지 설명입니다."""


@dataclass
class Post:
    topic: str
    hook: str
    body_points: list[str]
    cta: str
    slides: list[dict]
    caption: str
    hashtags: list[str]
    alt_text: str

    def full_caption(self) -> str:
        tags = " ".join(h if h.startswith("#") else f"#{h}" for h in self.hashtags)
        text = f"{self.caption.strip()}\n\n{tags}".strip()
        return text[:2200]  # 인스타 캡션 최대 길이

    def to_dict(self) -> dict:
        return asdict(self)


def _client() -> anthropic.Anthropic:
    return anthropic.Anthropic()


def _call_json(system: str, prompt: str, schema: dict) -> dict:
    client = _client()
    with client.beta.messages.stream(
        model=MODEL,
        max_tokens=16000,
        system=system,
        thinking={"type": "adaptive"},
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": schema}},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        response = stream.get_final_message()

    if response.stop_reason == "refusal":
        raise RuntimeError("Claude가 요청을 거절했습니다. 주제를 바꿔 다시 시도하세요.")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("응답이 max_tokens에서 잘렸습니다.")
    text = next(b.text for b in response.content if b.type == "text")
    return json.loads(text)


def _profile_block(p: Profile) -> str:
    return (
        f"계정: {p.account_name}\n"
        f"분야: {p.niche}\n"
        f"타깃: {p.target_audience}\n"
        f"말투: {p.tone}\n"
        f"CTA 키워드: '{p.cta_keyword}' / 제공 혜택: {p.cta_offer}\n"
        f"언어: {p.language}"
    )


def generate_post(topic: str, profile: Profile, slide_count: int = 7, angle: str = "") -> Post:
    prompt = (
        f"[계정 정보]\n{_profile_block(profile)}\n\n"
        f"[주제]\n{topic}\n"
        + (f"[관점]\n{angle}\n" if angle else "")
        + f"\n슬라이드는 정확히 {slide_count}장(1장=후킹 표지, 마지막=CTA)으로, "
        f"해시태그는 {profile.hashtag_count}개(대형·중형·소형 섞어서) 만들어 주세요."
    )
    data = _call_json(SYSTEM, prompt, POST_SCHEMA)
    return Post(topic=topic, **data)


def generate_plan(profile: Profile, days: int = 7, posts_per_day: int = 1, theme: str = "") -> list[dict]:
    times = ", ".join(profile.posting_times)
    prompt = (
        f"[계정 정보]\n{_profile_block(profile)}\n\n"
        f"앞으로 {days}일 동안 하루 {posts_per_day}개씩 올릴 캐러셀 게시물 계획을 짜 주세요.\n"
        f"day_offset은 1부터 {days}까지, 시간은 다음 중에서 고르세요: {times}.\n"
        "주제는 서로 겹치지 않게, 저장/공유를 부르는 정보형·공감형·체크리스트형을 섞어 주세요."
        + (f"\n이번 주 테마: {theme}" if theme else "")
    )
    return _call_json(SYSTEM, prompt, PLAN_SCHEMA)["items"]
