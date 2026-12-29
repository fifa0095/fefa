# Clip Studio MCP

ให้ Claude Code (รวมถึงตอนรันเป็น agent ใน Orca) ทำคลิป 3D พร้อมเสียงพากย์

    คุณ → Orca → Claude Code → clip-studio → Blender (ภาพ) + ElevenLabs (เสียง) → ffmpeg → คลิป .mp4

## ติดตั้ง (บนเครื่องที่มี Blender)

ต้องมี Python 3.10+, Blender, ffmpeg (ที่มี ffprobe และ libass) และ ElevenLabs API key

    cd clip-studio
    python -m venv .venv
    .venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip

ตั้ง `ELEVENLABS_API_KEY` เป็น environment variable ของเครื่อง ห้ามใส่ key ลงไฟล์ใน repo
แล้วเพิ่มเข้า Claude Code โดยใช้ path เต็ม:

    claude mcp add --scope user clip-studio -e BLENDER_PATH=/path/to/blender -- /path/to/clip-studio/.venv/bin/python /path/to/clip-studio/server.py

Windows ใช้ `.venv\Scripts\python.exe` และ `blender.exe`
macOS: `/Applications/Blender.app/Contents/MacOS/Blender`

## เครื่องมือ

| Tool | หน้าที่ |
|---|---|
| `check_setup` | ตรวจความพร้อม |
| `list_voices` | ดูเสียงที่มี |
| `create_voiceover` | ข้อความ → เสียงพากย์ (เสียเครดิต) |
| `create_demo_scene` | ฉาก 3D ตัวอย่าง |
| `render_scene` | .blend → mp4 |
| `combine_clip` | ภาพ + เสียง + ซับ → คลิป |

ไฟล์ออกที่ `output/` (เปลี่ยนได้ด้วย `CLIP_OUTPUT_DIR`) ชื่อซ้ำจะเขียนทับ
เปลี่ยนโมเดลเสียงได้ด้วย `ELEVENLABS_MODEL` (ค่าเริ่มต้น `eleven_v3`)

server นี้ไม่ได้ปั้นโมเดล ให้ใช้ไฟล์ .blend ที่มีอยู่ ให้ Claude Code เขียนสคริปต์ Blender หรือใช้ร่วมกับ Blender MCP
