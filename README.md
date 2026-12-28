# PixelBatch Studio

![PixelBatch Studio Banner](assets/banner.png)

**Multithreaded open-source batch image processor for Windows: resize, convert, watermark, rotate, strip EXIF & export.**

## Screenshots

![Main Interface](assets/screenshot_01.png)

## Features
- Multithreaded batch image processing using ThreadPoolExecutor
- Resize, format conversion (WEBP, JPEG, PNG, TIFF), quality compression, brightness/contrast & rotation
- Custom watermarking, filename prefixing, EXIF stripping, and saved JSON presets
- Preserves original source images by default with before/after preview and ZIP export
- Light and dark desktop UI themes

## Architecture
```mermaid
flowchart LR
    UI[Desktop WebView / Browser UI] --> API[FastAPI Local Engine 127.0.0.1:8207]
    API --> Core[Core Processing & Storage Layer]
    Core --> Disk[Local Files / SQLite / Exports]
```

## Quick Start (Windows)
```bash
git clone https://github.com/mdrakibasr/pixelbatch-studio.git
cd pixelbatch-studio
pip install -r requirements.txt
python app.py
```
Or double-click `Launch_pixelbatch-studio.bat` to open as a standalone Windows desktop window.

## Testing
```bash
python tests/test_app.py
```

## Known Limitations
- RAW camera formats (CR2/NEF/ARW) require optional external decoders like rawpy.

## Security & Privacy
- Binds strictly to `127.0.0.1` (local loopback only).
- See [SECURITY.md](SECURITY.md) for reporting guidelines.

## License
MIT License — see [LICENSE](LICENSE).
