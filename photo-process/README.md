# Night grades

Two batch looks for the same 12 St. Petersburg night originals:

1. **Cyan night** (`process_cyan.py`) — cold cyan/black cinematic street reference  
   crushed blacks, ice highlights, bloom, strong vignette  
2. **Spilled Blood** (`process_batch.py`) — warm amber / navy architecture reference

## Run

```bash
python3 process_cyan.py
python3 process_batch.py
```

Needs `opencv-python-headless`, `pillow`, `numpy`.

Inputs: `input/reference_cyan.jpg` / `input/reference.jpg` + `input/source_01.jpg` …  
Outputs: `cyan_night_*` / `spb_night_*` (+ contact sheets).

## Gallery

Open [`gallery.html`](gallery.html) — switch between Cyan and Спас на Крови.
