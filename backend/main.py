import os
import math
import shutil
import uuid
import logging
from pathlib import Path

import numpy as np
import librosa
import soundfile as sf
import scipy.signal
import scipy.ndimage
import noisereduce as nr
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

# Import the process function from your process_harmonium.py
from process_harmonium import process as process_harmonium

# ── Setup & Logging ──────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("HarmonyAPI")

BASE_DIR = Path(__file__).resolve().parent
NOTES_DIR = BASE_DIR / "notes"
UPLOADS_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "output"

for d in [NOTES_DIR, UPLOADS_DIR, OUTPUT_DIR]:
    d.mkdir(exist_ok=True)

app = FastAPI(title="Harmonium Harmony API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Helpers ──────────────────────────────────────────────────────────

def _load_denoised_bank(sr: int = 22050) -> dict:
    bank = {}
    files = list(NOTES_DIR.glob("*.wav"))
    if not files:
        return {}
    
    logger.info(f"Loading and de-noising {len(files)} notes...")
    for f in files:
        name = f.stem.split("_")[0]
        y, _ = librosa.load(str(f), sr=sr, mono=True)
        # 75% Noise reduction to keep the reed tone but lose the hiss
        y_clean = nr.reduce_noise(y=y, sr=sr, prop_decrease=0.75, stationary=True)
        if name not in bank:
            bank[name] = y_clean
    return bank

def _detect_sa_pa(y, sr, hop_length):
    """Detects Sa (Tonic) and Pa (Fifth) using Chromagram energy."""
    chroma = librosa.feature.chroma_stft(y=y, sr=sr, hop_length=hop_length)
    chroma_sum = np.sum(chroma, axis=1)
    sa_idx = np.argmax(chroma_sum)
    pa_idx = (sa_idx + 7) % 12
    
    note_names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
    return note_names[sa_idx], note_names[pa_idx]

def _find_closest_note(freq: float, available_notes: list[str]) -> str | None:
    if freq <= 0 or np.isnan(freq): return None
    best, best_dist = None, float("inf")
    for n in available_notes:
        try:
            n_hz = librosa.note_to_hz(n)
            dist = abs(12 * math.log2(freq / n_hz))
            if dist < best_dist:
                best_dist, best = dist, n
        except: continue
    return best if best_dist <= 3.0 else None

# ── Endpoints ────────────────────────────────────────────────────────

@app.get("/api/status")
async def get_status():
    """Check if the harmonium is already processed and ready."""
    notes = list(NOTES_DIR.glob("*.wav"))
    return {
        "ready": len(notes) > 0,
        "note_count": len(notes),
        "notes": [n.stem for n in notes[:12]]
    }

@app.post("/api/upload-harmonium")
async def upload_harmonium(file: UploadFile = File(...)):
    """Uploads harmonium and triggers processing (clearing old notes first)."""
    dest = UPLOADS_DIR / "harmonium.m4a"
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    
    try:
        # The process function in process_harmonium.py should handle clearing NOTES_DIR
        saved = process_harmonium(str(dest), str(NOTES_DIR))
        return {"status": "ok", "notes_detected": len(saved)}
    except Exception as e:
        logger.error(f"Processing failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/mix")
async def mix_audio(
    file: UploadFile = File(...), 
    harmonium_vol: float = Form(0.5),
    voice_vol: float = Form(1.0)
):
    sr = 22050
    bank = _load_denoised_bank(sr)
    if not bank:
        raise HTTPException(status_code=400, detail="Note bank is empty. Upload harmonium first.")

    # 1. Load Vocal
    vocal_id = uuid.uuid4().hex[:8]
    vocal_path = UPLOADS_DIR / f"vocal_{vocal_id}.wav"
    with open(vocal_path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    y_voice, _ = librosa.load(str(vocal_path), sr=sr, mono=True)
    
    # 2. Pitch & Energy Analysis
    hop_length = 512
    fps = sr / hop_length
    
    # Using YIN instead of PYIN for speed to prevent ECONNRESET
    f0 = librosa.yin(y_voice, fmin=65, fmax=1100, sr=sr, hop_length=hop_length)
    rms = librosa.feature.rms(y=y_voice, hop_length=hop_length)[0]
    rms_thresh = np.max(rms) * 0.05

    # 3. Sa/Pa Detection
    sa_note, pa_note = _detect_sa_pa(y_voice, sr, hop_length)
    logger.info(f"Vocal Scale Detected: Sa={sa_note}, Pa={pa_note}")

    # 4. Advanced Sliding Window (Handling Silence)
    window_size = int(0.1 * fps)
    if window_size % 2 == 0: window_size += 1
    f0_stable = np.zeros_like(f0)
    
    half = window_size // 2
    for i in range(len(f0)):
        start, end = max(0, i - half), min(len(f0), i + half + 1)
        window = f0[start:end]
        # Only calculate average based on non-silent, valid pitches
        valid_pitches = window[(window > 0) & (rms[start:end] > rms_thresh)]
        
        if len(valid_pitches) < (len(window) * 0.4): # Majority silence rule
            f0_stable[i] = f0_stable[i-1] if i > 0 else 0
        else:
            f0_stable[i] = np.median(valid_pitches)

    # 5. Main Synthesis Loop
    available_notes = list(bank.keys())
    y_harm = np.zeros_like(y_voice)
    y_drone = np.zeros_like(y_voice)
    
    current_note, note_pos, current_age = None, 0, 0
    silence_frames, min_frames = 0, int(0.1 * fps)
    
    for i in range(len(f0)):
        f_start, f_end = i*hop_length, min((i+1)*hop_length, len(y_voice))
        chunk_len = f_end - f_start
        
        # Target Decision
        voice_active = rms[i] > rms_thresh
        det_note = _find_closest_note(f0_stable[i], available_notes) if voice_active else None
        
        target, gain = None, 1.0
        
        if current_note and current_age < min_frames:
            # Lock-in period (0.2s)
            target = current_note
            silence_frames = 0 if det_note else silence_frames + 1
        elif det_note:
            # Switch to new detected note
            target, silence_frames = det_note, 0
        elif current_note:
            # Silence Handling (Hold then Fade)
            silence_frames += 1
            if silence_frames < int(2.0 * fps): # 2s Drone Hold
                target = current_note
            elif silence_frames < int(3.0 * fps): # 1s Fade Trail
                target, gain = current_note, 1.0 - ((silence_frames - 2.0*fps)/fps)

        # Render Logic
        if target and target in bank:
            samples = bank[target]
            if target != current_note and current_note:
                # Smooth Crossfade
                fade = np.linspace(0, 1, chunk_len)
                idx = np.arange(0, chunk_len) % len(samples)
                y_harm[f_start:f_end] = samples[idx] * fade * gain
                note_pos, current_age = chunk_len, 1
            else:
                # Continuation
                idx = np.arange(note_pos, note_pos + chunk_len) % len(samples)
                y_harm[f_start:f_end] = samples[idx] * gain
                note_pos += chunk_len
                current_age += 1
            current_note = target
        else:
            current_note, current_age, note_pos = None, 0, 0

        # 6. Sa/Pa Drone (Low Volume Constant Bed)
        for d_note in [sa_note, pa_note]:
            if d_note in bank:
                d_samples = bank[d_note]
                # Offset Pa to avoid phase issues
                d_offset = 1000 if d_note == pa_note else 0
                d_idx = (f_start + d_offset) % len(d_samples)
                y_drone[f_start:f_end] += d_samples[np.arange(d_idx, d_idx+chunk_len)%len(d_samples)] * 0.80

    # 7. Final Mix & Normalization
    h_peak = np.max(np.abs(y_harm))
    if h_peak > 0: 
        y_harm = (y_harm / h_peak) * 0.7
    
    # Blend melody and drone (drone is at 20% of harmonium total)
    y_final_harm = y_harm + (y_drone * 0.2)
    y_mixed = (y_voice * voice_vol) + (y_final_harm * harmonium_vol)
    
    # Global normalization to prevent clipping
    peak = np.max(np.abs(y_mixed))
    if peak > 0.98:
        y_mixed /= peak

    out_name = f"mix_{uuid.uuid4().hex[:8]}.wav"
    out_path = OUTPUT_DIR / out_name
    sf.write(str(out_path), y_mixed, sr)
    
    vocal_path.unlink() # Cleanup upload
    
    return {
        "status": "success",
        "sa": sa_note,
        "pa": pa_note,
        "download_url": f"/api/download/{out_name}"
    }

@app.get("/api/download/{filename}")
async def download(filename: str):
    path = OUTPUT_DIR / filename
    if not path.exists():
        raise HTTPException(status_code=404)
    return FileResponse(str(path), media_type="audio/wav")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)