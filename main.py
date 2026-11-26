"""인스타그램 자동 게시 CLI.

사용 예:
  python main.py create "퇴근 후 30분 인스타 루틴"            # 글+이미지 생성만 (미리보기)
  python main.py create "주제" --publish                       # 생성 후 바로 게시
  python main.py publish output/20261127-1930_xxx              # 생성해 둔 게시물 게시
  python main.py plan --days 7 --per-day 1                     # 1주 계획 생성 → queue.json (글+이미지 미리 생성)
  python main.py queue                                         # 예약 목록 보기
  python main.py run                                           # 예약 시간이 지난 게시물 게시 (cron용 1회 실행)
  python main.py run --loop                                    # 계속 실행하며 예약 게시
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from instagram_auto.config import OUTPUT_DIR, QUEUE_PATH, Profile
from instagram_auto.content import Post, generate_plan, generate_post
from instagram_auto.render import render_slides


def _slug(text: str) -> str:
    return re.sub(r"[^\w가-힣]+", "-", text).strip("-")[:30]


def build_post(topic: str, profile: Profile, slides: int, angle: str = "", when: datetime | None = None) -> Path:
    print(f"✍️  콘텐츠 생성 중: {topic}")
    post = generate_post(topic, profile, slide_count=slides, angle=angle)
    stamp = (when or datetime.now()).strftime("%Y%m%d-%H%M")
    out = OUTPUT_DIR / f"{stamp}_{_slug(topic)}"
    images = render_slides(post.slides, profile, out)
    (out / "post.json").write_text(json.dumps(post.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "caption.txt").write_text(post.full_caption(), encoding="utf-8")
    print(f"🖼️  이미지 {len(images)}장 → {out}")
    return out


def publish_dir(post_dir: Path) -> str:
    from instagram_auto.hosting import public_url
    from instagram_auto.instagram import InstagramClient

    post = Post(**json.loads((post_dir / "post.json").read_text(encoding="utf-8")))
    images = sorted(post_dir.glob("slide_*.jpg"))
    print(f"☁️  이미지 업로드 중 ({len(images)}장)")
    urls = [public_url(p) for p in images]
    ig = InstagramClient()
    caption = post.full_caption()
    media_id = ig.post_image(urls[0], caption, post.alt_text) if len(urls) == 1 else ig.post_carousel(urls[:10], caption)
    link = ig.permalink(media_id)
    (post_dir / "published.json").write_text(
        json.dumps({"media_id": media_id, "permalink": link, "at": datetime.now().isoformat()}, ensure_ascii=False),
        encoding="utf-8",
    )
    print(f"✅ 게시 완료: {link or media_id}")
    return media_id


# ---------------- 예약 큐 ----------------
def load_queue() -> list[dict]:
    return json.loads(QUEUE_PATH.read_text(encoding="utf-8")) if QUEUE_PATH.exists() else []


def save_queue(q: list[dict]) -> None:
    QUEUE_PATH.write_text(json.dumps(q, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_plan(args, profile: Profile) -> None:
    print("🗓️  콘텐츠 계획 생성 중...")
    items = generate_plan(profile, days=args.days, posts_per_day=args.per_day, theme=args.theme)
    today = datetime.now().replace(second=0, microsecond=0)
    q = load_queue()
    for it in items:
        hh, mm = map(int, it["time"].split(":"))
        when = (today + timedelta(days=it["day_offset"])).replace(hour=hh, minute=mm)
        entry = {"when": when.isoformat(), "topic": it["topic"], "angle": it["angle"], "status": "planned", "dir": ""}
        if not args.no_pregenerate:
            entry["dir"] = str(build_post(it["topic"], profile, args.slides, it["angle"], when))
            entry["status"] = "ready"
        q.append(entry)
        print(f"  • {when:%m/%d %H:%M}  {it['topic']}")
    save_queue(sorted(q, key=lambda e: e["when"]))
    print(f"📋 {len(items)}개 예약됨 → {QUEUE_PATH.name}  (output/ 폴더에서 미리보기 후 필요하면 수정하세요)")


def run_due(profile: Profile, slides: int) -> int:
    q = load_queue()
    now = datetime.now()
    done = 0
    for e in q:
        if e["status"] not in ("planned", "ready") or datetime.fromisoformat(e["when"]) > now:
            continue
        try:
            if not e["dir"]:
                e["dir"] = str(build_post(e["topic"], profile, slides, e.get("angle", "")))
            e["media_id"] = publish_dir(Path(e["dir"]))
            e["status"] = "published"
            done += 1
        except Exception as ex:  # noqa: BLE001 - 하나 실패해도 나머지는 계속
            e["status"] = "failed"
            e["error"] = str(ex)
            print(f"❌ 실패: {e['topic']} — {ex}", file=sys.stderr)
        save_queue(q)
    return done


def main() -> None:
    ap = argparse.ArgumentParser(description="Claude + Instagram Graph API 자동 게시")
    ap.add_argument("--profile", help="계정 프로필 JSON 경로 (기본: profile.json)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("create", help="주제로 게시물 생성")
    c.add_argument("topic")
    c.add_argument("--angle", default="")
    c.add_argument("--slides", type=int, default=7)
    c.add_argument("--publish", action="store_true", help="생성 후 바로 게시")

    p = sub.add_parser("publish", help="생성된 게시물 폴더를 게시")
    p.add_argument("post_dir")

    pl = sub.add_parser("plan", help="N일 콘텐츠 계획 + 예약")
    pl.add_argument("--days", type=int, default=7)
    pl.add_argument("--per-day", type=int, default=1)
    pl.add_argument("--theme", default="")
    pl.add_argument("--slides", type=int, default=7)
    pl.add_argument("--no-pregenerate", action="store_true", help="게시 시점에 글/이미지 생성")

    sub.add_parser("queue", help="예약 목록 보기")

    r = sub.add_parser("run", help="예약 시간이 된 게시물 게시")
    r.add_argument("--loop", action="store_true")
    r.add_argument("--interval", type=int, default=60, help="--loop 확인 간격(초)")
    r.add_argument("--slides", type=int, default=7)

    args = ap.parse_args()
    profile = Profile.load(args.profile)

    if args.cmd == "create":
        out = build_post(args.topic, profile, args.slides, args.angle)
        print("\n" + (out / "caption.txt").read_text(encoding="utf-8"))
        if args.publish:
            publish_dir(out)
    elif args.cmd == "publish":
        publish_dir(Path(args.post_dir))
    elif args.cmd == "plan":
        cmd_plan(args, profile)
    elif args.cmd == "queue":
        for e in load_queue():
            print(f"{e['when'][:16]}  [{e['status']:9}]  {e['topic']}")
    elif args.cmd == "run":
        while True:
            n = run_due(profile, args.slides)
            if n:
                print(f"{n}개 게시함")
            if not args.loop:
                break
            time.sleep(args.interval)


if __name__ == "__main__":
    main()
