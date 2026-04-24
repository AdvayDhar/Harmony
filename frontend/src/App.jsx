import { useState, useCallback, useRef } from 'react'
import './App.css'

const API = ''

function App() {
  // ── State ─────────────────────────────────────────────────
  const [harmoniumFile, setHarmoniumFile] = useState(null)
  const [harmoniumStatus, setHarmoniumStatus] = useState('idle') // idle | uploading | done | error
  const [notes, setNotes] = useState([])
  const [harmoniumError, setHarmoniumError] = useState('')

  const [vocalFile, setVocalFile] = useState(null)
  const [mixStatus, setMixStatus] = useState('idle') // idle | processing | done | error
  const [mixError, setMixError] = useState('')
  const [mixResult, setMixResult] = useState(null)

  const [harmoniumVolume, setHarmoniumVolume] = useState(0.45)
  const [voiceVolume, setVoiceVolume] = useState(1.0)

  const harmoniumInputRef = useRef(null)
  const vocalInputRef = useRef(null)

  // ── Drag & Drop helpers ───────────────────────────────────
  const [dragActiveHarmonium, setDragActiveHarmonium] = useState(false)
  const [dragActiveVocal, setDragActiveVocal] = useState(false)

  const handleDrag = (e, setter, val) => {
    e.preventDefault()
    e.stopPropagation()
    setter(val)
  }

  // ── Upload harmonium ──────────────────────────────────────
  const onHarmoniumDrop = useCallback((e) => {
    e.preventDefault()
    setDragActiveHarmonium(false)
    const file = e.dataTransfer?.files?.[0] || e.target?.files?.[0]
    if (file) setHarmoniumFile(file)
  }, [])

  const uploadHarmonium = async () => {
    if (!harmoniumFile) return
    setHarmoniumStatus('uploading')
    setHarmoniumError('')
    const fd = new FormData()
    fd.append('file', harmoniumFile)

    try {
      const res = await fetch(`${API}/api/upload-harmonium`, { method: 'POST', body: fd })
      if (!res.ok) {
        const err = await res.json()
        throw new Error(err.detail || 'Upload failed')
      }
      const data = await res.json()
      setNotes(data.notes || [])
      setHarmoniumStatus('done')
    } catch (err) {
      setHarmoniumError(err.message)
      setHarmoniumStatus('error')
    }
  }

  // ── Upload vocal & mix ────────────────────────────────────
  const onVocalDrop = useCallback((e) => {
    e.preventDefault()
    setDragActiveVocal(false)
    const file = e.dataTransfer?.files?.[0] || e.target?.files?.[0]
    if (file) setVocalFile(file)
  }, [])

  const mixAudio = async () => {
    if (!vocalFile) return
    setMixStatus('processing')
    setMixError('')
    setMixResult(null)
    const fd = new FormData()
    fd.append('file', vocalFile)
    fd.append('harmonium_volume', harmoniumVolume)
    fd.append('voice_volume', voiceVolume)

    try {
      const res = await fetch(`${API}/api/mix`, { method: 'POST', body: fd })
      if (!res.ok) {
        const err = await res.json()
        throw new Error(err.detail || 'Mix failed')
      }
      const data = await res.json()
      setMixResult(data)
      setMixStatus('done')
    } catch (err) {
      setMixError(err.message)
      setMixStatus('error')
    }
  }

  // ── Render ────────────────────────────────────────────────
  return (
    <>
      <div className="bg-grid" />
      <div className="app-container">
        {/* Header */}
        <header className="app-header fade-in">
          <div className="app-header__icon">🎹</div>
          <h1 className="app-header__title">Harmony Project</h1>
          <p className="app-header__subtitle">
            Transform any singing track with AI-powered harmonium accompaniment.
            Upload your instrument &amp; voice, and let the magic happen.
          </p>
        </header>

        {/* ── Step 1: Harmonium Upload ─────────────────────── */}
        <section className="card fade-in fade-in-delay-1">
          <div className="card__header">
            <div className={`card__step ${harmoniumStatus === 'done' ? 'card__step--done' : ''}`}>
              {harmoniumStatus === 'done' ? '✓' : '1'}
            </div>
            <h2 className="card__title">Upload Harmonium Recording</h2>
          </div>
          <p className="card__desc">
            Upload your harmonium.m4a file. We'll denoise it and automatically
            split every key into an individual note sample for the accompaniment engine.
          </p>

          {harmoniumStatus === 'done' ? (
            <>
              <div className="status-bar status-bar--success">
                ✓ Harmonium processed — {notes.length} notes extracted
              </div>
              <div className="notes-grid">
                {notes.map((n, i) => (
                  <div className="note-chip" key={i} title={`${n.freq} Hz`}>
                    {n.name}
                  </div>
                ))}
              </div>
            </>
          ) : (
            <>
              {harmoniumStatus === 'error' && (
                <div className="status-bar status-bar--error">⚠ {harmoniumError}</div>
              )}
              {harmoniumStatus === 'uploading' && (
                <div className="status-bar status-bar--loading">
                  <span className="spinner" /> Processing harmonium — this may take a minute...
                </div>
              )}

              <div
                className={`dropzone ${dragActiveHarmonium ? 'dropzone--active' : ''}`}
                onDragEnter={(e) => handleDrag(e, setDragActiveHarmonium, true)}
                onDragLeave={(e) => handleDrag(e, setDragActiveHarmonium, false)}
                onDragOver={(e) => handleDrag(e, setDragActiveHarmonium, true)}
                onDrop={onHarmoniumDrop}
                onClick={() => harmoniumInputRef.current?.click()}
              >
                <input
                  ref={harmoniumInputRef}
                  type="file"
                  accept=".m4a,.mp3,.wav"
                  style={{ display: 'none' }}
                  onChange={(e) => {
                    if (e.target.files?.[0]) setHarmoniumFile(e.target.files[0])
                  }}
                />
                <div className="dropzone__icon">🎵</div>
                <div className="dropzone__text">
                  <strong>Click or drag</strong> your harmonium recording here
                </div>
                <div className="dropzone__formats">.m4a  .mp3  .wav</div>
                {harmoniumFile && (
                  <div className="dropzone__file-info">✓ {harmoniumFile.name}</div>
                )}
              </div>

              <button
                className={`btn btn--primary btn--full ${!harmoniumFile || harmoniumStatus === 'uploading' ? 'btn--disabled' : ''}`}
                style={{ marginTop: 20 }}
                onClick={uploadHarmonium}
                disabled={!harmoniumFile || harmoniumStatus === 'uploading'}
              >
                {harmoniumStatus === 'uploading' ? 'Processing…' : 'Process Harmonium'}
              </button>
            </>
          )}
        </section>

        {/* ── Step 2: Mix Vocal ─────────────────────────────── */}
        <section className={`card fade-in fade-in-delay-2 ${harmoniumStatus !== 'done' ? 'card--locked' : ''}`}>
          <div className="card__header">
            <div className={`card__step ${mixStatus === 'done' ? 'card__step--done' : ''}`}>
              {mixStatus === 'done' ? '✓' : '2'}
            </div>
            <h2 className="card__title">Mix with Voice</h2>
          </div>
          <p className="card__desc">
            Upload a singing track and we'll detect the pitch in real-time, layering
            the closest harmonium note to accompany every sung moment. Silence stays silent.
          </p>

          {harmoniumStatus !== 'done' && (
            <div className="status-bar status-bar--info">
              ⏳ Complete Step 1 first to unlock mixing
            </div>
          )}

          {harmoniumStatus === 'done' && (
            <>
              {/* Volume controls */}
              <div className="slider-group">
                <div className="slider-group__label">
                  <span className="slider-group__name">Harmonium Volume</span>
                  <span className="slider-group__value">{Math.round(harmoniumVolume * 100)}%</span>
                </div>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.01"
                  value={harmoniumVolume}
                  onChange={(e) => setHarmoniumVolume(parseFloat(e.target.value))}
                />
              </div>

              <div className="slider-group">
                <div className="slider-group__label">
                  <span className="slider-group__name">Voice Volume</span>
                  <span className="slider-group__value">{Math.round(voiceVolume * 100)}%</span>
                </div>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.01"
                  value={voiceVolume}
                  onChange={(e) => setVoiceVolume(parseFloat(e.target.value))}
                />
              </div>

              {/* Vocal upload */}
              {mixStatus === 'error' && (
                <div className="status-bar status-bar--error">⚠ {mixError}</div>
              )}
              {mixStatus === 'processing' && (
                <div className="status-bar status-bar--loading">
                  <span className="spinner" /> Analyzing pitch &amp; mixing — hang tight...
                </div>
              )}

              <div
                className={`dropzone ${dragActiveVocal ? 'dropzone--active' : ''}`}
                onDragEnter={(e) => handleDrag(e, setDragActiveVocal, true)}
                onDragLeave={(e) => handleDrag(e, setDragActiveVocal, false)}
                onDragOver={(e) => handleDrag(e, setDragActiveVocal, true)}
                onDrop={onVocalDrop}
                onClick={() => vocalInputRef.current?.click()}
              >
                <input
                  ref={vocalInputRef}
                  type="file"
                  accept=".mp3,.wav,.m4a"
                  style={{ display: 'none' }}
                  onChange={(e) => {
                    if (e.target.files?.[0]) setVocalFile(e.target.files[0])
                  }}
                />
                <div className="dropzone__icon">🎤</div>
                <div className="dropzone__text">
                  <strong>Click or drag</strong> your singing track here
                </div>
                <div className="dropzone__formats">.mp3  .wav  .m4a</div>
                {vocalFile && (
                  <div className="dropzone__file-info">✓ {vocalFile.name}</div>
                )}
              </div>

              <button
                className={`btn btn--primary btn--full ${!vocalFile || mixStatus === 'processing' ? 'btn--disabled' : ''}`}
                style={{ marginTop: 20 }}
                onClick={mixAudio}
                disabled={!vocalFile || mixStatus === 'processing'}
              >
                {mixStatus === 'processing' ? 'Mixing…' : '🎶 Generate Accompaniment'}
              </button>

              {/* Result */}
              {mixStatus === 'done' && mixResult && (
                <div className="audio-player fade-in">
                  <div className="audio-player__label">🎧 Your Harmonium Mix</div>
                  <audio
                    controls
                    src={`${API}${mixResult.download_url}`}
                  />
                  <div style={{ marginTop: 14, display: 'flex', gap: 12 }}>
                    <a
                      href={`${API}${mixResult.download_url}`}
                      download={mixResult.output_file}
                      className="btn btn--secondary"
                    >
                      ↓ Download WAV
                    </a>
                    <span style={{ color: 'var(--text-muted)', fontSize: '0.82rem', alignSelf: 'center' }}>
                      {mixResult.duration}s
                    </span>
                  </div>
                </div>
              )}
            </>
          )}
        </section>

        <footer className="app-footer fade-in fade-in-delay-3">
          Harmony Project · AI-Powered Harmonium Accompaniment
        </footer>
      </div>
    </>
  )
}

export default App
