"""Clip Studio: MCP server ที่รวม Blender + ElevenLabs + ffmpeg เป็นคลิป 3D"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ.get("CLIP_OUTPUT_DIR", HERE / "output")).expanduser().resolve()
BLENDER = os.environ.get("BLENDER_PATH", "blender")
API = "https://api.elevenlabs.io"

mcp = MCPServer("clip-studio")


def out_path(name: str, ext: str) -> Path:
    clean = re.sub(r"[^\w\u0E00-\u0E7F-]+", "_", name).strip("_") or "clip"
    OUT.mkdir(parents=True, exist_ok=True)
    return OUT / f"{clean}{ext}"


def existing(path: str) -> Path:
    p = Path(path).expanduser().resolve()
    if not p.is_file():
        raise ToolError(f"ไม่พบไฟล์: {p}")
    return p


def run(cmd: list, cwd=None) -> str:
    # stdin/stdout ของ server ใช้คุย MCP จึงห้ามให้โปรแกรมลูกมาใช้ร่วม
    try:
        p = subprocess.run([str(c) for c in cmd], stdin=subprocess.DEVNULL, cwd=cwd,
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise ToolError(f"ไม่พบโปรแกรม {cmd[0]} กรุณาติดตั้ง หรือตั้ง BLENDER_PATH ให้ถูก") from None
    if p.returncode:
        raise ToolError(f"{cmd[0]} ล้มเหลว:\n{(p.stdout + p.stderr)[-1500:]}")
    return p.stdout


def blender(job: dict, blend: Path | None = None) -> None:
    run([BLENDER, "-b", *([blend] if blend else []), "--python-exit-code", "1",
         "--python", HERE / "blender_job.py", "--", json.dumps(job)])


def duration(path: Path) -> float:
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "csv=p=0", path]))


def elevenlabs(path: str, body: dict | None = None) -> bytes:
    key = os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise ToolError("ยังไม่ได้ตั้ง ELEVENLABS_API_KEY")
    req = urllib.request.Request(
        API + path, data=json.dumps(body).encode() if body else None,
        headers={"xi-api-key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise ToolError(f"ElevenLabs ตอบ {e.code}: {e.read().decode(errors='replace')[:500]}") from None
    except urllib.error.URLError as e:
        raise ToolError(f"ต่อ ElevenLabs ไม่ได้: {e.reason}") from None


def srt(text: str, seconds: float) -> str:
    """แบ่งซับทีละบรรทัด เวลาเฉลี่ยตามความยาวข้อความ (ไม่ได้จับจากเสียงจริง)"""
    def stamp(t):
        ms = round(t * 1000)
        return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    total, t, cues = sum(map(len, lines)), 0.0, []
    for i, line in enumerate(lines, 1):
        end = t + seconds * len(line) / total
        cues.append(f"{i}\n{stamp(t)} --> {stamp(end)}\n{line}\n")
        t = end
    return "\n".join(cues)


@mcp.tool()
def list_voices() -> list[dict]:
    """ดูเสียงใน ElevenLabs ของผู้ใช้ เพื่อเอา voice_id ไปใช้กับ create_voiceover"""
    data = json.loads(elevenlabs("/v1/voices"))
    return [{"voice_id": v["voice_id"], "name": v["name"], "labels": v.get("labels")}
            for v in data["voices"]]


@mcp.tool()
def create_voiceover(text: str, voice_id: str, name: str = "voice") -> dict:
    """สร้างเสียงพากย์จากข้อความด้วย ElevenLabs (เสียเครดิตทุกครั้งที่เรียก) คืน path และความยาววินาที"""
    path = out_path(name, ".mp3")
    model = os.environ.get("ELEVENLABS_MODEL", "eleven_v3")
    path.write_bytes(elevenlabs(
        f"/v1/text-to-speech/{urllib.parse.quote(voice_id, safe='')}?output_format=mp3_44100_128",
        {"text": text, "model_id": model}))
    return {"audio": str(path), "seconds": duration(path)}


@mcp.tool()
def create_demo_scene(seconds: float = 5, name: str = "demo") -> dict:
    """สร้างฉาก 3D ตัวอย่างพร้อมแอนิเมชัน ไว้ทดสอบระบบโดยไม่ต้องมีไฟล์ .blend"""
    if not 0.1 <= seconds <= 60:
        raise ToolError("seconds ต้องอยู่ระหว่าง 0.1 ถึง 60")
    path = out_path(name, ".blend")
    blender({"action": "demo", "seconds": seconds, "output": str(path)})
    return {"blend": str(path)}


@mcp.tool()
def render_scene(blend_file: str, name: str = "render", width: int = 1080, height: int = 1920,
                 cycles_samples: int = 0, max_frames: int = 0) -> dict:
    """เรนเดอร์แอนิเมชันจากไฟล์ .blend ที่บันทึกแล้วเป็น mp4 ไม่มีเสียง ค่าเริ่มต้นเป็นแนวตั้ง 9:16

    cycles_samples=0 ใช้ engine เดิมของไฟล์ ถ้ามากกว่า 0 ใช้ Cycles ตามจำนวนนั้น
    max_frames ใช้จำกัดจำนวนเฟรมเพื่อดูตัวอย่างก่อน (0 = ทั้งหมด) เรนเดอร์เต็มอาจใช้เวลานาน
    """
    if width % 2 or height % 2 or min(width, height) < 2:
        raise ToolError("width และ height ต้องเป็นเลขคู่บวก")
    blend, path = existing(blend_file), out_path(name, ".mp4")
    with tempfile.TemporaryDirectory() as frames:
        blender({"action": "render", "frames": frames, "width": width, "height": height,
                 "samples": cycles_samples, "max_frames": max_frames}, blend)
        info = json.loads(Path(frames, "info.json").read_text())
        run(["ffmpeg", "-y", "-framerate", info["fps"], "-start_number", info["start"],
             "-i", Path(frames, "%04d.png"), "-c:v", "libx264", "-crf", 18,
             "-pix_fmt", "yuv420p", path])
    return {"video": str(path), "seconds": duration(path)}


@mcp.tool()
def combine_clip(video: str, audio: str, name: str = "final", subtitle: str = "") -> dict:
    """รวมภาพกับเสียงพากย์เป็นคลิปสุดท้าย ถ้าเสียงยาวกว่าภาพจะค้างเฟรมสุดท้ายไว้

    subtitle: ข้อความซับ ขึ้นบรรทัดใหม่ = ขึ้นซับใหม่ (เวลาเป็นค่าประมาณ)
    """
    v, a, path = existing(video), existing(audio), out_path(name, ".mp4")
    if path == v:
        raise ToolError("ตั้ง name ให้ต่างจากไฟล์วิดีโอต้นทาง")
    voice = duration(a)
    length = max(duration(v), voice)
    filters = "tpad=stop_mode=clone:stop=-1"
    with tempfile.TemporaryDirectory() as tmp:
        if subtitle.strip():
            Path(tmp, "sub.srt").write_text(srt(subtitle, voice), encoding="utf-8")
            filters += ",subtitles=sub.srt:force_style='FontSize=14,Outline=2,MarginV=40'"
        run(["ffmpeg", "-y", "-i", v, "-i", a, "-map", "0:v", "-map", "1:a",
             "-vf", filters, "-af", "apad", "-t", f"{length:.3f}", "-c:v", "libx264", "-crf", 18,
             "-pix_fmt", "yuv420p", "-c:a", "aac", "-movflags", "+faststart", path], cwd=tmp)
    return {"clip": str(path), "seconds": duration(path)}


@mcp.tool()
def check_setup() -> dict:
    """ตรวจว่ามี Blender, ffmpeg และ API key พร้อมใช้หรือยัง (ไม่เสียเครดิต)"""
    return {"blender": shutil.which(BLENDER) or "ไม่พบ", "ffmpeg": shutil.which("ffmpeg") or "ไม่พบ",
            "ffprobe": shutil.which("ffprobe") or "ไม่พบ",
            "elevenlabs_key": bool(os.environ.get("ELEVENLABS_API_KEY")), "output": str(OUT)}


if __name__ == "__main__":
    mcp.run()
