# 🎹 Harmonium Harmony AI

An intelligent, vocal-following Harmonium accompaniment engine. This project takes a raw vocal recording and a bank of harmonium notes, then synthesizes a harmonium track that follows the singer with physical realism and musical intelligence.

---

## ✨ Features

* **0.1s Sliding Window Stabilizer**: Uses a `scipy` median filter to detect the "average intent" of a singer. This ignores vocal cracks and micro-jitters that typically cause digital instruments to "stutter."
* **Minimum Commitment Logic**: Once a harmonium note is triggered, the system commits to it for at least **0.1 seconds** (the `min_frames` logic). This prevents "zipper noise" and mimics the physical inertia of harmonium reeds.
* **Automatic Sa-Pa Detection**: Analyzes the vocal's chromagram to identify the **Tonic (Sa)** and **Fifth (Pa)**. It then generates a continuous, low-volume background drone. This helps in giving our full harmonium version a continuous melody.
* **Stationary Noise Reduction**: Automatically removes 75% of "bellows hiss" and background air noise from the harmonium samples while preserving the rich, warm harmonics of the reeds.
* **Seamless Crossfading**: Implements linear crossfades between note transitions to ensure a "legato" feel rather than abrupt digital clips.


---

## 🛠 How the Logic Works

### 1. The Sliding Window Average
Unlike a static split, our sliding window moves at the audio sampling rate. It calculates the **median** pitch over a 0.2s window. We use the median specifically because it is robust against outliers (like a voice crack), whereas a standard average would be "pulled" by the outlier.

### 2. Silence Resilience
The system is designed to be "sticky." If a singer takes a quick breath or a majority of the 0.2s window is silent, the system ignores the silence and maintains the previous pitch until a new, stable note is detected or a 2-second "hold" threshold is reached.

---

## 🚀 Getting Started

### 1. Prerequisites
Ensure you have **Python 3.8+** and **FFmpeg** installed on your system.

### 2. Installation
```bash
git clone [https://github.com/yourusername/harmonium-harmony.git](https://github.com/yourusername/harmonium-harmony.git)
cd harmonium-harmony
pip install -r requirements.txt
