# Christmas cinematic grade

Batch color grade for 11 St. Petersburg Christmas-night photos.

## Look
- Deeper warm amber blacks / honey stone midtones
- Stronger gold punch on fairy lights
- Soft ice accents on cool LEDs (restrained)
- YOLO person detect → heavy crowd motion-blur
- Soft bloom, film grain, vignette
- Extra **2.39:1** cinema crops

## Run
```bash
pip install ultralytics opencv-python-headless pillow numpy
python3 process_christmas.py
```

Outputs land in `output/` (`*_full`, `*_web`, `*_cinema`, `*_compare`), plus Desktop `инста/` and `/opt/cursor/artifacts/`.

Open `gallery.html` for a download grid.
