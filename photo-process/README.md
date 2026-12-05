# Night grade — Savior on Spilled Blood

Batch color grade for St. Petersburg night photos toward the cinematic look of the uploaded **Church of the Savior on Spilled Blood** reference:

- deep navy / crushed blacks
- warm amber lamps vs cool accents
- light bloom, edge vignette, light film grain
- soft LAB match to the reference + teal/orange push

## Run

```bash
python3 process_batch.py
```

Needs `opencv-python-headless`, `pillow`, `numpy`.

Inputs: `input/reference.jpg` + `input/source_01.jpg` …  
Outputs: `output/spb_night_NN_{full,web,compare}.jpg` and `contact_sheet.jpg`.

## Gallery

Open [`gallery.html`](gallery.html) for web previews.
