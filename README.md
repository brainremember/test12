# 인스타그램 자동 게시 프로그램

주제만 주면 **Claude가 후킹 → 본문 → CTA 구조의 카드뉴스(캐러셀) 글을 쓰고**, 이미지를 만들고,
**Instagram Graph API로 자동 게시**합니다. 1주일치 콘텐츠 계획을 세워 예약 게시도 할 수 있습니다.

## 흐름

```
주제 ─▶ Claude (후킹/본문/CTA, 슬라이드, 캡션, 해시태그) ─▶ 1080x1350 카드 이미지
     ─▶ 이미지 공개 URL 업로드(imgbb 등) ─▶ Instagram Graph API 캐러셀 게시
```

## 준비물

1. **Instagram 비즈니스 또는 크리에이터 계정** (개인 계정은 API 게시 불가)
2. **Meta 개발자 앱**에서 발급한 `IG_USER_ID`, `IG_ACCESS_TOKEN`
   (권한: `instagram_basic`, `instagram_content_publish` 또는 Instagram 로그인 방식의 `instagram_business_content_publish`)
3. **Claude API 키** (`ANTHROPIC_API_KEY`)
4. **이미지 호스팅**: Graph API는 공개 URL 이미지만 받습니다. [imgbb](https://api.imgbb.com) 무료 키 또는 직접 운영하는 웹 주소(`PUBLIC_BASE_URL`)

## 설치

```bash
pip install -r requirements.txt
cp .env.example .env               # 키 입력
cp profile.example.json profile.json   # 내 계정 분야·말투·CTA 키워드·브랜드 색상 입력
```

## 사용법

```bash
# 1) 게시물 만들어 미리보기 (output/ 폴더에 이미지 + caption.txt 생성, 게시 안 함)
python main.py create "퇴근 후 30분이면 충분한 인스타 루틴"

# 2) 확인 후 게시
python main.py publish output/20261127-1930_퇴근-후-30분이면-충분한-인스타-루틴

# 생성과 동시에 바로 게시
python main.py create "주제" --publish

# 3) 1주일 콘텐츠 계획 → 글/이미지 미리 생성 → queue.json에 예약
python main.py plan --days 7 --per-day 1 --theme "릴스 조회수 올리는 법"
python main.py queue                # 예약 목록

# 4) 예약 시간이 지난 게시물 게시
python main.py run                  # 1회 (cron 용)
python main.py run --loop           # 계속 켜두기
```

cron 예시 (10분마다 확인):
```
*/10 * * * * cd /path/to/test12 && /usr/bin/python3 main.py run >> post.log 2>&1
```

## 파일 구조

| 파일 | 역할 |
|---|---|
| `instagram_auto/content.py` | Claude로 게시글·주간 계획 생성 (JSON 스키마 구조화 출력) |
| `instagram_auto/render.py` | 브랜드 색상 그라데이션 카드 이미지 렌더링 |
| `instagram_auto/hosting.py` | 이미지 → 공개 URL (imgbb / PUBLIC_BASE_URL) |
| `instagram_auto/instagram.py` | Graph API 단일 이미지·캐러셀 게시, 처리 상태 대기 |
| `main.py` | CLI, 예약 큐(queue.json) 관리 |

## 참고 / 제한

- Instagram API 게시 한도는 계정당 24시간에 게시물 약 50개입니다.
- 캐러셀은 2~10장입니다. 릴스(동영상) 자동 게시는 이 버전에 포함되지 않습니다.
- 생성된 `output/*/post.json`, `caption.txt`를 직접 수정한 뒤 `publish`하면 수정본이 올라갑니다
  (이미지 문구를 바꿨다면 슬라이드 이미지는 다시 만들어야 합니다).
