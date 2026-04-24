"""
process_harmonium.py
--------------------
Loads harmonium.m4a, denoises it, splits it into individual notes by
detecting silence gaps, identifies the dominant pitch of each segment,
maps it to the nearest musical note, and saves each as a WAV file.

Usage:
    python process_harmonium.py <path_to_harmonium.m4a>
"""

import sys
import io
import scipy.signal

# Force UTF-8 output on Windows to avoid charmap encoding errors
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')
import os
import math
import numpy as np
import librosa
import soundfile as sf
import noisereduce as nr

# ── Standard tuning frequencies (A4 = 440 Hz) ─────────────────────────
NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def hz_to_note(freq: float) -> str:
    """Convert a frequency in Hz to the nearest musical note name (e.g. 'C4')."""
    if freq <= 0:
        return "unknown"
    # Number of semitones from A4
    semitones = 12 * math.log2(freq / 440.0)
    # Round to nearest semitone
    semitones_rounded = round(semitones)
    # MIDI note number (A4 = 69)
    midi = 69 + semitones_rounded
    octave = (midi // 12) - 1
    note_idx = midi % 12
    return f"{NOTE_NAMES[note_idx]}{octave}"


def load_and_denoise(path: str, sr: int = 22050):
    """Load an audio file and apply noise reduction."""
    print(f"[1/4] Loading {path} ...")
    y, sr_orig = librosa.load(path, sr=sr, mono=True)
    print(f"       Loaded {len(y)} samples at {sr} Hz ({len(y)/sr:.1f}s)")

    print("[2/4] Denoising ...")
    y_denoised = nr.reduce_noise(y=y, sr=sr, prop_decrease=0.8, stationary=True)
    return y_denoised, sr


def split_by_pitch(y, sr, min_dur=0.2):
    """Split audio based on changes in the dominant pitch."""
    print("[3/4] Tracking pitch to find note boundaries...")
    
    hop_length = 512
    
    # 1. Extract fundamental frequency (f0) across the entire track
    f0, voiced_flag, _ = librosa.pyin(
        y, 
        fmin=librosa.note_to_hz("C2"), 
        fmax=librosa.note_to_hz("C7"), 
        sr=sr,
        hop_length=hop_length
    )
    
    # 2. Convert Hz to MIDI note numbers (to lock frequencies to piano keys)
    midi_notes = librosa.hz_to_midi(f0)
    
    # Replace unvoiced/NaN frames (if any) with 0
    midi_notes[np.isnan(midi_notes)] = 0
    
    # Round to the nearest musical half-step
    midi_notes = np.round(midi_notes)
    
    # 3. Smooth the track to remove micro-fluctuations, vibrato, or bad frames.
    # kernel_size=11 smooths over ~250ms of audio, ignoring split-second blips.
    smoothed_notes = scipy.signal.medfilt(midi_notes, kernel_size=11)
    
    # 4. Find boundaries where the note actually changes
    # np.diff finds the difference between consecutive frames; non-zero means a change.
    changes = np.where(np.diff(smoothed_notes) != 0)[0]
    
    intervals = []
    start_frame = 0
    min_frames = int((min_dur * sr) / hop_length)
    
    for change_frame in changes:
        # Check if the segment is long enough and isn't just unvoiced noise (0)
        if (change_frame - start_frame) >= min_frames:
            note_val = smoothed_notes[start_frame + 1] 
            if note_val > 0:
                start_sample = start_frame * hop_length
                end_sample = change_frame * hop_length
                intervals.append((start_sample, end_sample))
        start_frame = change_frame
        
    # Add the final tail segment
    if (len(smoothed_notes) - start_frame) >= min_frames and smoothed_notes[-1] > 0:
        start_sample = start_frame * hop_length
        end_sample = len(y)
        intervals.append((start_sample, end_sample))
        
    print(f"       Found {len(intervals)} distinct notes based on pitch changes.")
    return intervals



def identify_and_save(y, sr, intervals, out_dir):
    """For each segment, detect pitch, name it, and save as WAV."""
    print("[4/4] Identifying pitches and saving notes ...")
    os.makedirs(out_dir, exist_ok=True)

    note_count = {}
    saved = []

    for i, (start, end) in enumerate(intervals):
        segment = y[start:end]

        # Use pyin for robust pitch estimation
        f0, voiced_flag, _ = librosa.pyin(
            segment, fmin=librosa.note_to_hz("C2"), fmax=librosa.note_to_hz("C7"), sr=sr
        )

        # Take the median of voiced frames
        voiced_f0 = f0[voiced_flag] if voiced_flag is not None else f0[~np.isnan(f0)]
        if len(voiced_f0) == 0:
            voiced_f0 = f0[~np.isnan(f0)]
        if len(voiced_f0) == 0:
            print(f"       Segment {i}: no pitch detected - skipping")
            continue

        median_freq = float(np.median(voiced_f0))
        note_name = hz_to_note(median_freq)

        # Handle duplicate note names by appending a counter
        if note_name in note_count:
            note_count[note_name] += 1
            filename = f"{note_name}_{note_count[note_name]}.wav"
        else:
            note_count[note_name] = 1
            filename = f"{note_name}.wav"

        out_path = os.path.join(out_dir, filename)
        sf.write(out_path, segment, sr)
        saved.append((note_name, median_freq, out_path))
        print(f"       Segment {i}: {median_freq:.1f} Hz -> {note_name}  ->  {filename}")

    return saved


import shutil  # Add this at the top

# ... (keep all your existing functions: hz_to_note, load_and_denoise, etc.) ...

def process(input_path: str, notes_dir: str = None, denoised_path: str = None):
    """Full pipeline: load -> denoise -> split -> identify -> save."""
    base_dir = os.path.dirname(os.path.abspath(input_path))
    if notes_dir is None:
        notes_dir = os.path.join(base_dir, "notes")
    
    # ── NEW: CLEAR OLD NOTES ──
    if os.path.exists(notes_dir):
        print(f"[!] Cleaning out old notes in {notes_dir}...")
        shutil.rmtree(notes_dir)
    os.makedirs(notes_dir, exist_ok=True)
    # ──────────────────────────

    y, sr = load_and_denoise(input_path)
    
    if denoised_path is None:
        denoised_path = os.path.join(base_dir, "harmonium_denoised.wav")
    sf.write(denoised_path, y, sr)

    intervals = split_by_pitch(y, sr)
    saved = identify_and_save(y, sr, intervals, notes_dir)

    print(f"\n[DONE] {len(saved)} fresh notes saved to {notes_dir}")
    return saved

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python process_harmonium.py <path_to_harmonium.m4a>")
        sys.exit(1)
    process(sys.argv[1])
