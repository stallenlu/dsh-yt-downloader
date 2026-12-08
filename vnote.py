#!/usr/bin/env python3
"""
视频 → 结构化 Markdown 笔记
- 用 faster-whisper 本地转写（含时间戳）
- 用 ffmpeg 按语义分段抽取关键帧截图
- 产出结构合理、可追溯时间点的 Markdown 文档
"""
import argparse, json, os, re, subprocess, sys, hashlib
from pathlib import Path

def _find_ffmpeg():
    """优先 VNOTE_FFMPEG，其次插件自带 vendor/bin，最后 PATH 里的 ffmpeg。"""
    override = os.environ.get("VNOTE_FFMPEG", "").strip()
    if override:
        return override
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (
        os.path.join(here, "vendor", "bin", exe),
        os.path.join(os.path.expanduser("~"), ".pyffmpeg", "bin", exe),
    ):
        if os.path.isfile(candidate):
            return candidate
    return "ffmpeg"


FFMPEG = _find_ffmpeg()
MODEL = os.environ.get("VNOTE_MODEL", "small")


def ts(sec):
    sec = int(sec or 0)
    return f"{sec//3600:02d}:{(sec%3600)//60:02d}:{sec%60:02d}"


def extract_audio(video, wav):
    cmd = [FFMPEG, "-y", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)]
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg 抽音频失败: " + (r.stderr or "").strip()[-300:])


def transcribe(wav):
    from faster_whisper import WhisperModel
    model = WhisperModel(MODEL, device="cpu", compute_type="int8")
    segments, info = model.transcribe(str(wav), beam_size=5, vad_filter=True, language=None)
    segs = [{"start": s.start, "end": s.end, "text": s.text.strip()} for s in segments if s.text.strip()]
    return segs, {"language": info.language, "duration": info.duration}


def pick_keyframes(segs, max_shots=12, min_gap=20):
    """按时间均匀＋文本长度权重挑关键帧时间点。"""
    if not segs: return []
    candidates = []
    for s in segs:
        dur = max(0.1, s["end"] - s["start"])
        candidates.append((s["start"], len(s["text"]) / dur, s["text"]))
    step = max(1, len(candidates) // max_shots)
    picks, last = [], -1e9
    for i in range(0, len(candidates), step):
        t = candidates[i][0]
        if t - last >= min_gap:
            picks.append(candidates[i]); last = t
        if len(picks) >= max_shots: break
    return picks


def grab_frame(video, time_sec, out):
    cmd = [FFMPEG, "-y", "-ss", str(time_sec), "-i", str(video), "-frames:v", "1", "-q:v", "3", str(out)]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return out.exists()


def sentence_split(text):
    parts = re.split(r"(?<=[.!?。！？])\s+", text.strip())
    return [p for p in parts if p]


def build_md(video, segs, info, shots, outdir):
    title = Path(video).stem[:80]
    lines = [f"# {title}", "", f"> 来源视频：`{Path(video).name}`", f"> 时长：{ts(info['duration'])} ｜ 语言：{info.get('language','?')} ｜ 转写：faster-whisper {MODEL}", "", "## 概览", "", f"本文由视频语音自动转写整理，共 {len(segs)} 个语音片段，按时间顺序编排。文中截图为对应时间点的关键帧，可回看原视频核对。", "", "## 关键截图", ""]
    for i, (t, _, txt) in enumerate(shots, 1):
        img = f"shots/frame-{i:02d}-{int(t)}s.jpg"
        lines.append(f"### 截图 {i} — {ts(t)}")
        lines.append(f"![{ts(t)}]({img})")
        lines.append(f"*对应语音：{txt[:80]}*")
        lines.append("")
    lines += ["## 逐段转写", ""]
    shot_map = {int(t): i+1 for i, (t, _, _) in enumerate(shots)}
    for s in segs:
        t = int(s["start"])
        marker = f" 📷 见截图 {shot_map[t]}" if t in shot_map else ""
        lines.append(f"**[{ts(s['start'])} – {ts(s['end'])}]**{marker}")
        lines.append(s["text"])
        lines.append("")
    md = outdir / "笔记.md"
    md.write_text("\n".join(lines), encoding="utf-8")
    (outdir / "transcript.json").write_text(json.dumps({"segments": segs, "info": info}, ensure_ascii=False, indent=2), encoding="utf-8")
    return md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--out", default=None)
    ap.add_argument("--max-shots", type=int, default=12)
    ap.add_argument("--model", default=None)
    args = ap.parse_args()
    global MODEL
    if args.model: MODEL = args.model
    video = Path(args.video)
    outdir = Path(args.out) if args.out else video.parent / (video.stem[:40] + "_笔记")
    (outdir / "shots").mkdir(parents=True, exist_ok=True)
    wav = outdir / "audio.wav"
    print("STEP 1/4 抽取音频…", flush=True)
    extract_audio(video, wav)
    print("STEP 2/4 本地转写…", flush=True)
    segs, info = transcribe(wav)
    print(f"  转写完成 {len(segs)} 段，语言={info['language']}", flush=True)
    print("STEP 3/4 抽取关键帧…", flush=True)
    shots = pick_keyframes(segs, args.max_shots)
    kept = []
    for i, (t, w, txt) in enumerate(shots, 1):
        if grab_frame(video, t, outdir / "shots" / f"frame-{i:02d}-{int(t)}s.jpg"):
            kept.append((t, w, txt))
    shots = kept
    print("STEP 4/4 生成 Markdown…", flush=True)
    md = build_md(video, segs, info, shots, outdir)
    wav.unlink(missing_ok=True)
    print("DONE " + str(md), flush=True)

if __name__ == "__main__":
    main()