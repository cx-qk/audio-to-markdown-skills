from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import torch
import whisper


MEDIA_EXTENSIONS = {
    ".aac", ".flac", ".m4a", ".mkv", ".mov", ".mp3", ".mp4",
    ".mpeg", ".mpg", ".ogg", ".opus", ".wav", ".webm", ".wma",
}
DEFAULT_PROMPT = (
    "This recording may contain Chinese, English, or mixed Chinese-English speech. "
    "Use natural punctuation and preserve names, product names, acronyms, and technical terms. "
    "录音可能包含中文、英文或中英混合内容。请使用自然标点，并准确保留人名、产品名、缩写和专业术语。"
)


def command_output(command: list[str]) -> str:
    result = subprocess.run(command, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def probe_duration(media_path: Path) -> float:
    value = command_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(media_path),
    ])
    return float(value)


def format_time(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def assert_outside_source(output: Path, work: Path, media_paths: list[Path]) -> None:
    for media_path in media_paths:
        source_dir = media_path.parent.resolve()
        for target in (output.resolve(), work.resolve()):
            if target == source_dir or source_dir in target.parents:
                raise SystemExit(
                    f"拒绝写入源目录：{target}\n请把 --output 和 --work 指向 {source_dir} 之外。"
                )


def ensure_chunks(media_path: Path, chunk_dir: Path, chunk_seconds: int) -> list[Path]:
    chunk_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(chunk_dir.glob("chunk-*.mp3"))
    if existing:
        return existing

    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(media_path),
        "-map", "0:a:0", "-ac", "1", "-ar", "16000", "-b:a", "64k",
        "-f", "segment", "-segment_time", str(chunk_seconds),
        "-reset_timestamps", "1", str(chunk_dir / "chunk-%03d.mp3"),
    ], check=True)
    chunks = sorted(chunk_dir.glob("chunk-*.mp3"))
    if not chunks:
        raise RuntimeError(f"FFmpeg 未能从 {media_path} 生成音频分块")
    return chunks


def group_segments(segments: list[dict], offset: float) -> list[dict]:
    paragraphs: list[dict] = []
    current: list[str] = []
    start: float | None = None
    end = 0.0
    for segment in segments:
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        if start is None:
            start = offset + float(segment["start"])
        current.append(text)
        end = offset + float(segment["end"])
        joined = "".join(current)
        if end - start >= 45 or len(joined) >= 220:
            paragraphs.append({"start": start, "end": end, "text": joined})
            current, start = [], None
    if current and start is not None:
        paragraphs.append({"start": start, "end": end, "text": "".join(current)})
    return paragraphs


def write_raw_markdown(
    output_path: Path,
    media_path: Path,
    duration: float,
    model_name: str,
    language_arg: str,
    completed: list[dict],
    expected_chunks: int,
    chunk_seconds: int,
) -> None:
    detected = sorted({str(item.get("language", "unknown")) for item in completed})
    status = "已完成" if len(completed) == expected_chunks else f"进行中 {len(completed)}/{expected_chunks}"
    lines = [
        f"# {media_path.stem}（原始转写）", "",
        f"- 源文件：`{media_path.name}`",
        f"- 音频时长：{format_time(duration)}",
        f"- Whisper 模型：`{model_name}`",
        f"- 语言参数：`{language_arg}`",
        f"- 检测语言：{', '.join(detected) if detected else '等待检测'}",
        f"- 状态：{status}",
        f"- 更新时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", "",
        "## 原始转写正文", "",
    ]
    for item in sorted(completed, key=lambda value: int(value["index"])):
        offset = int(item["index"]) * chunk_seconds
        for paragraph in group_segments(item["segments"], offset):
            lines += [
                f"### {format_time(paragraph['start'])}–{format_time(paragraph['end'])}",
                "", paragraph["text"], "",
            ]
    output_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def transcribe_one(model, media_path: Path, args: argparse.Namespace, device: str) -> None:
    duration = probe_duration(media_path)
    chunk_seconds = args.chunk_minutes * 60
    file_work = args.work.resolve() / media_path.stem
    chunk_dir = file_work / "chunks"
    result_dir = file_work / "results"
    result_dir.mkdir(parents=True, exist_ok=True)
    chunks = ensure_chunks(media_path, chunk_dir, chunk_seconds)
    raw_path = args.output.resolve() / f"{media_path.stem}.raw.md"
    completed: list[dict] = []

    for index, chunk_path in enumerate(chunks):
        checkpoint_path = result_dir / f"chunk-{index:03d}.json"
        if checkpoint_path.exists():
            completed.append(json.loads(checkpoint_path.read_text(encoding="utf-8")))
            continue
        print(f"[{media_path.name}] chunk {index + 1}/{len(chunks)}", flush=True)
        result = model.transcribe(
            str(chunk_path),
            language=None if args.language == "auto" else args.language,
            task="transcribe",
            fp16=device == "cuda",
            verbose=False,
            initial_prompt=args.prompt,
            condition_on_previous_text=True,
        )
        checkpoint = {
            "index": index,
            "source_chunk": chunk_path.name,
            "language": result.get("language", "unknown"),
            "text": result.get("text", ""),
            "segments": result.get("segments", []),
        }
        checkpoint_path.write_text(
            json.dumps(checkpoint, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        completed.append(checkpoint)
        write_raw_markdown(
            raw_path, media_path, duration, args.model, args.language,
            completed, len(chunks), chunk_seconds,
        )

    write_raw_markdown(
        raw_path, media_path, duration, args.model, args.language,
        completed, len(chunks), chunk_seconds,
    )
    print(f"RAW_TRANSCRIPT={raw_path}", flush=True)


def preflight() -> None:
    for executable in ("ffmpeg", "ffprobe"):
        location = shutil.which(executable)
        print(f"{executable}={location or 'MISSING'}")
    print(f"python={sys.executable}")
    print(f"whisper={getattr(whisper, '__version__', 'installed')}")
    print(f"torch={torch.__version__}")
    print(f"cuda_available={torch.cuda.is_available()}")
    if torch.cuda.is_available():
        print(f"cuda_device={torch.cuda.get_device_name(0)}")
    cache = Path.home() / ".cache" / "whisper"
    for model in sorted(cache.glob("*.pt")):
        print(f"cached_model={model.name}:{model.stat().st_size / (1024 ** 3):.2f}GiB")


def main() -> None:
    parser = argparse.ArgumentParser(description="Local FFmpeg + Whisper media transcription")
    parser.add_argument("media", nargs="*", type=Path)
    parser.add_argument("--output", type=Path, default=Path("transcripts"))
    parser.add_argument("--work", type=Path, default=Path(".transcription-work"))
    parser.add_argument("--model", default="large-v3-turbo")
    parser.add_argument("--language", default="auto", help="auto, zh, en, or another Whisper language code")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--chunk-minutes", type=int, default=30)
    parser.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    if args.check:
        preflight()
        return
    if not args.media:
        parser.error("provide at least one audio or video path, or use --check")
    media_paths = [path.resolve() for path in args.media]
    for media_path in media_paths:
        if not media_path.is_file():
            raise SystemExit(f"找不到媒体文件：{media_path}")
        if media_path.suffix.lower() not in MEDIA_EXTENSIONS:
            raise SystemExit(f"不支持的媒体扩展名：{media_path.suffix}")

    assert_outside_source(args.output, args.work, media_paths)
    args.output.resolve().mkdir(parents=True, exist_ok=True)
    args.work.resolve().mkdir(parents=True, exist_ok=True)
    device = "cuda" if args.device == "auto" and torch.cuda.is_available() else args.device
    if device == "auto":
        device = "cpu"
    print(f"Loading Whisper {args.model} on {device}...", flush=True)
    model = whisper.load_model(
        args.model, device=device,
        download_root=str(Path.home() / ".cache" / "whisper"),
    )
    for media_path in media_paths:
        transcribe_one(model, media_path, args, device)


if __name__ == "__main__":
    main()
