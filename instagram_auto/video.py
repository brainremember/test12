"""ffmpeg로 릴스 영상 만들기/규격 맞추기.

릴스 규격(Meta 문서): MP4/MOV, moov atom 앞쪽(faststart), H.264 + AAC(48kHz 이하, 128kbps),
23~60fps, 가로 최대 1920px, 9:16 권장, 3초~15분, 300MB 이하.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

FPS = 30
SIZE = (1080, 1920)
ENCODE = ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
          "-r", str(FPS), "-g", str(FPS * 2), "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
          "-ac", "2", "-movflags", "+faststart"]


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg가 필요합니다. (macOS: brew install ffmpeg / Windows: winget install ffmpeg)")
    return exe


def _run(args: list[str]) -> None:
    r = subprocess.run([_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error", *args],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg 실패: {r.stderr.strip()[-800:]}")


def probe(path: Path) -> dict:
    exe = shutil.which("ffprobe")
    if not exe:
        return {}
    r = subprocess.run([exe, "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                        "-of", "json", str(path)], capture_output=True, text=True)
    return json.loads(r.stdout or "{}")


def has_audio(path: Path) -> bool:
    return any(s.get("codec_type") == "audio" for s in probe(path).get("streams", []))


def duration(path: Path) -> float:
    return float(probe(path).get("format", {}).get("duration", 0) or 0)


def slideshow(frames: list[Path], durations: list[float], out: Path,
              music: Path | None = None, fade: float = 0.4) -> Path:
    """이미지 프레임 → 살짝 줌인 + 크로스페이드 전환되는 9:16 영상."""
    if len(frames) != len(durations):
        raise ValueError("frames와 durations 길이가 다릅니다.")
    w, h = SIZE
    args: list[str] = []
    for f, d in zip(frames, durations):
        args += ["-loop", "1", "-framerate", str(FPS), "-t", f"{d + fade:.2f}", "-i", str(f)]

    filters = []
    for i, d in enumerate(durations):
        n = int((d + fade) * FPS)
        filters.append(
            f"[{i}:v]scale={w * 2}:{h * 2},zoompan=z='min(zoom+0.0005,1.05)':d={n}"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={FPS},setsar=1,format=yuv420p[v{i}]"
        )
    last, offset = "v0", 0.0
    for i in range(1, len(frames)):
        offset += durations[i - 1]
        filters.append(f"[{last}][v{i}]xfade=transition=fade:duration={fade}:offset={offset:.2f}[x{i}]")
        last = f"x{i}"
    total = sum(durations) + fade

    a_idx = len(frames)
    if music:
        args += ["-stream_loop", "-1", "-i", str(music)]
        filters.append(f"[{a_idx}:a]afade=t=out:st={max(total - 1.5, 0):.2f}:d=1.5[a]")
    else:
        # 오디오 트랙이 없으면 처리 실패하는 경우가 있어 무음 트랙을 넣는다
        args += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
        filters.append(f"[{a_idx}:a]anull[a]")

    _run([*args, "-filter_complex", ";".join(filters), "-map", f"[{last}]", "-map", "[a]",
          "-t", f"{total:.2f}", *ENCODE, str(out)])
    return out


def normalize(src: Path, out: Path, music: Path | None = None) -> Path:
    """직접 찍은 영상을 릴스 규격(1080x1920, H.264/AAC, faststart)으로 변환."""
    w, h = SIZE
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
          f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1")
    args = ["-i", str(src)]
    if music:
        args += ["-stream_loop", "-1", "-i", str(music), "-map", "0:v:0", "-map", "1:a:0", "-shortest"]
    elif has_audio(src):
        args += ["-map", "0:v:0", "-map", "0:a:0"]
    else:
        args += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
                 "-map", "0:v:0", "-map", "1:a:0", "-shortest"]
    _run([*args, "-vf", vf, *ENCODE, str(out)])

    d = duration(out)
    if d and not 3 <= d <= 900:
        raise RuntimeError(f"릴스 길이는 3초~15분이어야 합니다 (현재 {d:.1f}초).")
    if out.stat().st_size > 300 * 1024 * 1024:
        raise RuntimeError("릴스 파일은 300MB 이하여야 합니다.")
    return out


def extract_cover(video: Path, out: Path, at: float = 0.5) -> Path:
    _run(["-ss", f"{at:.2f}", "-i", str(video), "-frames:v", "1", "-q:v", "2", str(out)])
    return out
