"""Pillow로 1080x1350(4:5) 캐러셀 카드 이미지를 렌더링."""
from __future__ import annotations

import glob
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .config import Profile, env

W, H = 1080, 1350
PAD = 96

_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
    "C:/Windows/Fonts/malgunbd.ttf",
    "C:/Windows/Fonts/malgun.ttf",
]


def _font_path() -> str:
    custom = env("FONT_PATH")
    if custom and Path(custom).exists():
        return custom
    for c in _FONT_CANDIDATES:
        if Path(c).exists():
            return c
    found = glob.glob("/usr/share/fonts/**/*[Nn]oto*CJK*", recursive=True)
    if found:
        return found[0]
    raise FileNotFoundError("한글 폰트를 찾을 수 없습니다. .env의 FONT_PATH에 .ttf/.ttc 경로를 지정하세요.")


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(_font_path(), size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    """한글은 띄어쓰기가 적어도 줄바꿈되도록 글자 단위로 감싼다."""
    lines: list[str] = []
    for para in text.split("\n"):
        line = ""
        for ch in para:
            if draw.textlength(line + ch, font=font) > max_w and line:
                # 가능하면 단어 경계에서 자르기
                cut = line.rfind(" ")
                if cut > len(line) * 0.5:
                    lines.append(line[:cut])
                    line = line[cut + 1:] + ch
                else:
                    lines.append(line)
                    line = ch
            else:
                line += ch
        lines.append(line)
    return lines


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _background(colors: list[str], w: int = W, h: int = H) -> Image.Image:
    top, bottom = _hex(colors[0]), _hex(colors[1] if len(colors) > 1 else colors[0])
    img = Image.new("RGB", (w, h), top)
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = (y / h) ** 1.8 * 0.55
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))
    return img


def _draw_block(draw, lines, font, y, fill, spacing=1.35) -> int:
    for ln in lines:
        draw.text((PAD, y), ln, font=font, fill=fill)
        y += int(font.size * spacing)
    return y


def render_slides(slides: list[dict], profile: Profile, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    colors = profile.brand_colors or ["#1E1B3A", "#8B5CF6", "#F472B6"]
    accent = _hex(colors[2] if len(colors) > 2 else colors[-1])
    bg = _background(colors)
    total = len(slides)
    paths: list[Path] = []

    for i, s in enumerate(slides, start=1):
        img = bg.copy()
        d = ImageDraw.Draw(img)
        is_cover, is_last = i == 1, i == total
        max_w = W - PAD * 2

        # 상단: 계정명 + 페이지
        small = _font(34)
        d.text((PAD, 70), profile.account_name, font=small, fill=(220, 220, 235))
        page = f"{i}/{total}"
        d.text((W - PAD - d.textlength(page, font=small), 70), page, font=small, fill=(220, 220, 235))

        title_font = _font(92 if is_cover else 68)
        body_font = _font(46)
        t_lines = _wrap(d, s.get("title", ""), title_font, max_w)
        b_lines = _wrap(d, s.get("body", ""), body_font, max_w)

        t_h = len(t_lines) * int(title_font.size * 1.25)
        b_h = len(b_lines) * int(body_font.size * 1.5)
        y = (H - (t_h + 60 + b_h)) // 2 if is_cover else 260

        d.rectangle([PAD, y - 36, PAD + 120, y - 26], fill=accent)
        y = _draw_block(d, t_lines, title_font, y, (255, 255, 255), 1.25) + 60
        _draw_block(d, b_lines, body_font, y, (230, 230, 242), 1.5)

        # 하단 안내
        hint = "저장하고 천천히 보세요 →" if is_cover else ("댓글로 알려주세요" if is_last else "옆으로 넘기기 →")
        d.text((PAD, H - 120), hint, font=_font(36), fill=accent)

        p = out_dir / f"slide_{i:02d}.jpg"
        img.save(p, "JPEG", quality=92)
        paths.append(p)
    return paths


# ---------------- 릴스(9:16) 프레임 ----------------
RW, RH = 1080, 1920
# 릴스 화면에서 하단(캡션·버튼)과 우측(좋아요 등) UI가 가리는 영역을 피한다
SAFE_TOP, SAFE_BOTTOM, SAFE_RIGHT = 250, 420, 160


def render_reel_frames(scenes: list[dict], profile: Profile, out_dir: Path) -> list[Path]:
    """scene = {"text": 화면 자막, "sub": 보조 문구(선택)} → 1080x1920 JPG 프레임."""
    out_dir.mkdir(parents=True, exist_ok=True)
    colors = profile.brand_colors or ["#1E1B3A", "#8B5CF6", "#F472B6"]
    accent = _hex(colors[2] if len(colors) > 2 else colors[-1])
    bg = _background(colors, RW, RH)
    paths: list[Path] = []
    max_w = RW - PAD - SAFE_RIGHT

    for i, sc in enumerate(scenes, start=1):
        img = bg.copy()
        d = ImageDraw.Draw(img)
        d.text((PAD, SAFE_TOP - 100), profile.account_name, font=_font(38), fill=(220, 220, 235))

        main_font = _font(104 if i == 1 else 84)
        sub_font = _font(50)
        m_lines = _wrap(d, sc.get("text", ""), main_font, max_w)
        s_lines = _wrap(d, sc.get("sub", ""), sub_font, max_w) if sc.get("sub") else []
        m_h = len(m_lines) * int(main_font.size * 1.25)
        s_h = len(s_lines) * int(sub_font.size * 1.5) + (50 if s_lines else 0)
        area_top, area_bottom = SAFE_TOP, RH - SAFE_BOTTOM
        y = area_top + max(0, (area_bottom - area_top - m_h - s_h) // 2)

        d.rectangle([PAD, y - 40, PAD + 140, y - 28], fill=accent)
        y = _draw_block(d, m_lines, main_font, y, (255, 255, 255), 1.25) + 50
        _draw_block(d, s_lines, sub_font, y, (230, 230, 242), 1.5)

        p = out_dir / f"frame_{i:02d}.jpg"
        img.save(p, "JPEG", quality=92)
        paths.append(p)
    return paths
