"""PixelBatch Studio — Multithreaded Open-Source Batch Image Processing Desktop App."""

from __future__ import annotations

import io
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from PIL import Image, ImageDraw, ImageEnhance, ImageOps

APP_DIR = Path(__file__).parent
IN_DIR = APP_DIR / "sample_inputs"
OUT_DIR = APP_DIR / "processed_outputs"
PRESETS_FILE = APP_DIR / "presets.json"
IN_DIR.mkdir(exist_ok=True)
OUT_DIR.mkdir(exist_ok=True)

app = FastAPI(title="PixelBatch Studio", version="1.0.0")


def init_defaults() -> None:
    if not PRESETS_FILE.exists():
        PRESETS_FILE.write_text(
            json.dumps(
                {
                    "Web Optimized WebP": {"width": 1200, "fmt": "WEBP", "quality": 82, "brightness": 1.0, "contrast": 1.05, "rotate": 0, "strip_exif": True, "watermark": ""},
                    "E-Commerce Watermarked JPG": {"width": 1000, "fmt": "JPEG", "quality": 85, "brightness": 1.04, "contrast": 1.06, "rotate": 0, "strip_exif": True, "watermark": "PixelBatch Studio"},
                    "Lossless Archival PNG": {"width": 1600, "fmt": "PNG", "quality": 95, "brightness": 1.0, "contrast": 1.0, "rotate": 0, "strip_exif": False, "watermark": ""},
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    samples = [
        ("product_camera_01.png", (30, 58, 110), (14, 165, 233)),
        ("studio_interior_02.png", (28, 78, 70), (16, 185, 129)),
        ("hero_campaign_03.png", (92, 36, 98), (236, 72, 153)),
    ]
    for name, c1, c2 in samples:
        p = IN_DIR / name
        if not p.exists():
            im = Image.new("RGB", (1400, 900), c1)
            d = ImageDraw.Draw(im)
            for y in range(900):
                t = y / 899
                d.line([(0, y), (1400, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
            d.rounded_rectangle([160, 140, 1240, 760], radius=36, outline=(255, 255, 255), width=6)
            im.save(p, "PNG")


init_defaults()


def _process_one(
    src: Path,
    width: int,
    fmt: str,
    quality: int,
    brightness: float,
    contrast: float,
    rotate: int,
    flip_h: bool,
    watermark: str,
    prefix: str,
    strip_exif: bool,
) -> Dict[str, Any]:
    fmt_u = fmt.upper()
    ext = {"WEBP": ".webp", "JPEG": ".jpg", "PNG": ".png", "TIFF": ".tiff"}.get(fmt_u, ".webp")
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        if rotate % 360 != 0:
            im = im.rotate(-rotate, expand=True)
        if flip_h:
            im = ImageOps.mirror(im)
        if width > 0 and im.width > width:
            nh = max(1, int(im.height * (width / im.width)))
            im = im.resize((width, nh), Image.Resampling.LANCZOS)
        if abs(brightness - 1.0) > 1e-3:
            im = ImageEnhance.Brightness(im).enhance(brightness)
        if abs(contrast - 1.0) > 1e-3:
            im = ImageEnhance.Contrast(im).enhance(contrast)
        if watermark.strip():
            draw = ImageDraw.Draw(im)
            draw.rectangle([16, im.height - 44, min(im.width - 16, 280), im.height - 14], fill=(15, 23, 42))
            draw.text((26, im.height - 36), watermark.strip(), fill=(248, 250, 252))
        out_name = f"{prefix}{src.stem}{ext}"
        out_path = OUT_DIR / out_name
        save_kw: Dict[str, Any] = {}
        if fmt_u in ("JPEG", "WEBP"):
            save_kw["quality"] = max(1, min(100, quality))
        if fmt_u == "PNG":
            save_kw["optimize"] = True
        if strip_exif:
            im = Image.fromarray(__import__("numpy").array(im))
        im.save(out_path, fmt_u, **save_kw)
        return {
            "source": src.name,
            "output": out_name,
            "dimensions": f"{im.width}x{im.height}",
            "size_kb": round(out_path.stat().st_size / 1024, 1),
        }


@app.get("/api/state")
def get_state() -> Dict[str, Any]:
    ins, outs = [], []
    for p in sorted(IN_DIR.iterdir()):
        if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".tiff"):
            with Image.open(p) as im:
                ins.append({"name": p.name, "width": im.width, "height": im.height, "size_kb": round(p.stat().st_size / 1024, 1)})
    for p in sorted(OUT_DIR.iterdir()):
        if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".tiff"):
            with Image.open(p) as im:
                outs.append({"name": p.name, "width": im.width, "height": im.height, "size_kb": round(p.stat().st_size / 1024, 1)})
    presets = json.loads(PRESETS_FILE.read_text(encoding="utf-8"))
    return {"inputs": ins, "outputs": outs, "presets": presets}


@app.post("/api/upload")
async def upload_img(file: UploadFile = File(...)) -> Dict[str, Any]:
    dest = IN_DIR / Path(file.filename).name
    dest.write_bytes(await file.read())
    return {"uploaded": dest.name}


@app.post("/api/process")
def process_batch(
    width: int = Form(1000),
    fmt: str = Form("WEBP"),
    quality: int = Form(82),
    brightness: float = Form(1.04),
    contrast: float = Form(1.05),
    rotate: int = Form(0),
    flip_h: bool = Form(False),
    watermark: str = Form("PixelBatch Studio"),
    prefix: str = Form("opt_"),
    strip_exif: bool = Form(True),
) -> Dict[str, Any]:
    targets = [p for p in sorted(IN_DIR.iterdir()) if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".tiff")]
    if not targets:
        raise HTTPException(status_code=400, detail="No input images found")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(
            pool.map(
                lambda p: _process_one(p, width, fmt, quality, brightness, contrast, rotate, flip_h, watermark, prefix, strip_exif),
                targets,
            )
        )
    return {"processed": len(results), "results": results}


@app.get("/api/img/in/{name}")
def serve_in(name: str):
    return FileResponse(str(IN_DIR / Path(name).name))


@app.get("/api/img/out/{name}")
def serve_out(name: str):
    return FileResponse(str(OUT_DIR / Path(name).name))


@app.get("/api/export-zip")
def export_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in OUT_DIR.iterdir():
            if p.is_file():
                zf.write(p, p.name)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/zip", headers={"Content-Disposition": "attachment; filename=pixelbatch_export.zip"})


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return """<!doctype html>
<html lang="en" data-theme="dark">
<head><meta charset="utf-8"/><title>PixelBatch Studio</title>
<style>
:root[data-theme="dark"]{--bg:#0f0b14;--panel:#191221;--card:#241a30;--border:#3c2c4f;--text:#faf5ff;--muted:#a78bfa;--accent:#ec4899;}
:root[data-theme="light"]{--bg:#f8fafc;--panel:#ffffff;--card:#f1f5f9;--border:#cbd5e1;--text:#0f172a;--muted:#475569;--accent:#db2777;}
*{box-sizing:border-box;font-family:'Segoe UI',system-ui,sans-serif;}
body{margin:0;background:var(--bg);color:var(--text);padding:24px 32px;}
.top{display:flex;justify-content:space-between;align-items:center;margin-bottom:20px;}
.brand{font-size:24px;font-weight:800;display:flex;align-items:center;gap:10px;}
.dot{width:13px;height:13px;border-radius:50%;background:var(--accent);box-shadow:0 0 12px var(--accent);}
.grid{display:grid;grid-template-columns:360px 1fr;gap:20px;}
.panel{background:var(--panel);border:1px solid var(--border);border-radius:14px;padding:20px;margin-bottom:18px;}
label{display:block;font-size:12px;color:var(--muted);margin:9px 0 4px;}
input,select{width:100%;background:var(--bg);color:var(--text);border:1px solid var(--border);padding:8px 10px;border-radius:8px;font-size:13px;}
.btn{background:var(--accent);color:#fff;border:none;padding:10px 16px;border-radius:8px;font-weight:700;cursor:pointer;font-size:13px;width:100%;margin-top:12px;}
.btn.sec{background:var(--card);color:var(--text);border:1px solid var(--border);width:auto;margin-top:0;}
.thumbs{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:14px;}
.tcard{background:var(--card);border:1px solid var(--border);border-radius:12px;overflow:hidden;font-size:12px;}
.tcard img{width:100%;height:130px;object-fit:cover;display:block;}
.tcard .meta{padding:10px;}
</style></head>
<body>
<div class="top">
  <div class="brand"><span class="dot"></span>PixelBatch Studio <span style="font-size:13px;font-weight:500;color:var(--muted);">Multithreaded Batch Image Processor</span></div>
  <button class="btn sec" onclick="document.documentElement.setAttribute('data-theme',document.documentElement.getAttribute('data-theme')==='dark'?'light':'dark')">Toggle Light / Dark</button>
</div>
<div class="grid">
  <div class="panel">
    <h3 style="margin-top:0;">Processing Controls</h3>
    <label>Preset</label><select id="presetSel" onchange="applyPreset()"></select>
    <label>Max Width (px)</label><input id="wIn" type="number" value="1000"/>
    <label>Output Format</label><select id="fIn"><option>WEBP</option><option>JPEG</option><option>PNG</option><option>TIFF</option></select>
    <label>Quality (1-100)</label><input id="qIn" type="number" value="82"/>
    <label>Brightness / Contrast</label>
    <div style="display:flex;gap:8px;"><input id="bIn" type="number" step="0.05" value="1.04"/><input id="cIn" type="number" step="0.05" value="1.05"/></div>
    <label>Rotate (deg)</label><select id="rIn"><option value="0">0°</option><option value="90">90°</option><option value="180">180°</option><option value="270">270°</option></select>
    <label>Filename Prefix</label><input id="pIn" value="opt_"/>
    <label>Watermark Text</label><input id="wmIn" value="PixelBatch Studio"/>
    <button class="btn" onclick="runBatch()">Process Batch (4 Threads)</button>
    <a class="btn" href="/api/export-zip" style="display:block;text-align:center;text-decoration:none;background:#334155;">Download Processed ZIP</a>
    <div id="status" style="margin-top:12px;color:#34d399;font-size:13px;font-weight:600;"></div>
  </div>
  <div>
    <div class="panel"><h3 style="margin-top:0;">Original Images (Preserved)</h3><div class="thumbs" id="inGrid"></div></div>
    <div class="panel"><h3 style="margin-top:0;">Processed Output Preview</h3><div class="thumbs" id="outGrid"></div></div>
  </div>
</div>
<script>
let presets={};
async function load(){
  const d=await fetch('/api/state').then(r=>r.json());
  presets=d.presets;
  const sel=document.getElementById('presetSel');
  if(!sel.options.length) sel.innerHTML=Object.keys(presets).map(k=>`<option>${k}</option>`).join('');
  document.getElementById('inGrid').innerHTML=d.inputs.map(i=>`<div class="tcard"><img src="/api/img/in/${encodeURIComponent(i.name)}"/><div class="meta"><b>${i.name}</b><br/>${i.width}×${i.height} • ${i.size_kb} KB</div></div>`).join('');
  document.getElementById('outGrid').innerHTML=d.outputs.map(i=>`<div class="tcard"><img src="/api/img/out/${encodeURIComponent(i.name)}?t=${Date.now()}"/><div class="meta"><b>${i.name}</b><br/>${i.width}×${i.height} • ${i.size_kb} KB</div></div>`).join('')||'<div style="color:var(--muted);font-size:13px;">Run batch processing to preview outputs.</div>';
}
function applyPreset(){
  const p=presets[document.getElementById('presetSel').value]; if(!p) return;
  wIn.value=p.width; fIn.value=p.fmt; qIn.value=p.quality; bIn.value=p.brightness; cIn.value=p.contrast; rIn.value=p.rotate; wmIn.value=p.watermark;
}
async function runBatch(){
  const fd=new FormData();
  fd.append('width',wIn.value); fd.append('fmt',fIn.value); fd.append('quality',qIn.value);
  fd.append('brightness',bIn.value); fd.append('contrast',cIn.value); fd.append('rotate',rIn.value);
  fd.append('prefix',pIn.value); fd.append('watermark',wmIn.value);
  const r=await fetch('/api/process',{method:'POST',body:fd}).then(x=>x.json());
  document.getElementById('status').textContent=`Processed ${r.processed} image(s) cleanly.`;
  load();
}
load();
</script></body></html>"""


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8207)
