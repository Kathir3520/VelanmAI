import { Mic, Loader2, Square } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Recorder } from '../lib/recorder'
import { API } from '../lib/api'
import { useApp } from '../lib/store'

export interface Transcript { lang: string; text: string; clear?: boolean; normalized?: string; fields?: Record<string, any> }

const MAX_S = 30
const HOLD_MS = 450

/** Mic: hold to speak (release = stop) or tap to start and tap again to stop. Shows "Listening… 0:07"; stops itself at 30 s.
 *  The recognised text is handed to onText (Ask puts it in the input box so the farmer can fix it before sending). */
export function MicButton({ onText, onPartial, size = 'md', compact = false, main = false }:
  { onText: (t: Transcript) => void; onPartial?: (text: string) => void; hint?: string; size?: 'md' | 'lg' | 'xl'; interpret?: boolean; compact?: boolean; main?: boolean }) {
  const { t, i18n } = useTranslation()
  const webSpeech = useApp((s) => s.webSpeech)
  const rec = useRef<Recorder | null>(null)
  const sr = useRef<any>(null)
  const [state, setState] = useState<'idle' | 'starting' | 'rec' | 'busy'>('idle')
  const stateRef = useRef(state)
  const downAt = useRef(0)
  const stopAfterStart = useRef(false)
  const [secs, setSecs] = useState(0)
  const [err, setErr] = useState('')
  const set = (s: typeof state) => { stateRef.current = s; setState(s) }

  useEffect(() => {
    if (state !== 'rec') return
    const t0 = Date.now()
    setSecs(0)
    const id = window.setInterval(() => {
      const s = Math.floor((Date.now() - t0) / 1000)
      setSecs(s)
      if (s >= MAX_S) stop()
    }, 250)
    return () => clearInterval(id)
  }, [state])  // eslint-disable-line react-hooks/exhaustive-deps

  const SR: any = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition
  const useOnline = webSpeech && !!SR && navigator.onLine

  const start = async () => {
    setErr(''); stopAfterStart.current = false
    set('starting')
    if (useOnline) {  // optional "Better voice": Chrome's online speech (off by default, switched on in About → Settings)
      const r = new SR(); sr.current = r
      r.lang = i18n.language === 'en' ? 'en-IN' : 'ta-IN'; r.interimResults = true; r.continuous = true
      let finalText = ''
      r.onresult = (e: any) => {
        let interim = ''
        for (let i = e.resultIndex; i < e.results.length; i++) {
          if (e.results[i].isFinal) finalText += e.results[i][0].transcript + ' '; else interim += e.results[i][0].transcript
        }
        onPartial?.((finalText + interim).trim())
      }
      r.onerror = () => { setErr(t('app.didntHear')) }
      r.onend = () => { set('idle'); if (finalText.trim()) onText({ lang: i18n.language, text: finalText.trim(), clear: true }) }
      try { r.start(); set('rec') } catch { set('idle'); setErr(t('app.micError')) }
      return
    }
    try {
      rec.current = new Recorder(); await rec.current.start(MAX_S * 1000 + 500)
      set('rec')
      if (stopAfterStart.current) stop()
    } catch { setErr(t('app.micError')); set('idle') }
  }

  const stop = async () => {
    if (stateRef.current === 'starting') { stopAfterStart.current = true; return }
    if (stateRef.current !== 'rec') return
    if (sr.current) { set('busy'); sr.current.stop(); sr.current = null; return }
    if (!rec.current) return
    set('busy')
    const blob = await rec.current.stop()
    try {
      const fd = new FormData()
      fd.append('audio', blob, 'speech.webm')
      fd.append('lang_hint', i18n.language)
      const r = await fetch(`${API}/speech/transcribe`, { method: 'POST', body: fd })
      if (r.status === 400) { setErr(t('app.didntHear')); set('idle'); return }
      if (!r.ok) throw new Error()
      const d = await r.json()
      if (d.text) onText(d); else setErr(t('app.didntHear'))
    } catch { setErr(t('app.voiceFailed')) }
    set('idle')
  }

  const down = (e: React.PointerEvent) => {
    e.preventDefault()
    if (stateRef.current === 'rec' || stateRef.current === 'starting') { stop(); return }  // second tap = stop
    if (stateRef.current !== 'idle') return
    downAt.current = Date.now()
    ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
    start()
  }
  const up = () => {
    if (!downAt.current) return
    const held = Date.now() - downAt.current
    downAt.current = 0
    if (held >= HOLD_MS) stop()  // held down = walkie-talkie; a short tap keeps listening until the next tap
  }

  const big = size === 'lg' || size === 'xl'
  const xl = size === 'xl'
  const recording = state === 'rec' || state === 'starting'
  const clock = `0:${String(secs).padStart(2, '0')}`
  return (
    <div className="relative flex flex-col items-center gap-1 select-none">
      <button onPointerDown={down} onPointerUp={up} onPointerCancel={up} onContextMenu={(e) => e.preventDefault()}
        aria-label={recording ? t('app.tapToStop') : t('app.holdToSpeak')} aria-pressed={recording}
        className={`rounded-full flex items-center justify-center text-white touch-none ${recording ? 'bg-danger mic-pulse' : big || main ? 'bg-primary' : 'bg-primary-light !text-primary'} ${xl ? 'w-24 h-24' : big ? 'w-16 h-16' : compact ? 'w-11 h-11' : 'w-12 h-12'}`}>
        {state === 'busy' ? <Loader2 className="animate-spin" /> : recording ? <Square size={xl ? 32 : big ? 24 : 18} fill="currentColor" /> : <Mic size={xl ? 44 : big ? 28 : 22} strokeWidth={1.75} />}
      </button>
      {recording ? (
        <span role="status" className={`text-xs text-center whitespace-nowrap flex items-center gap-1.5 ${compact ? 'absolute -top-8 right-0 bg-danger text-white rounded-full px-2.5 py-1' : 'text-danger font-medium'}`}>
          <span className="w-2 h-2 rounded-full bg-current animate-pulse" /> {t('app.listening')} {clock} · {t('app.tapToStop')}
        </span>
      ) : state === 'busy' ? (
        <span role="status" className={`text-xs whitespace-nowrap ${compact ? 'absolute -top-8 right-0 bg-white border border-line rounded-full px-2.5 py-1 text-muted' : 'text-muted'}`}>{t('app.recognising')}</span>
      ) : !compact && <span className="text-xs text-center text-muted">{t('app.holdToSpeak')}</span>}
      {err && <span role="alert" className={`text-xs text-danger ${compact ? 'absolute -top-8 right-0 whitespace-nowrap bg-white border border-line rounded-full px-2.5 py-1' : ''}`}>{err}</span>}
    </div>
  )
}
