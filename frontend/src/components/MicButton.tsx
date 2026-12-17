import { Mic, Loader2 } from 'lucide-react'
import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Recorder } from '../lib/recorder'
import { API } from '../lib/api'

export interface Transcript { lang: string; text: string; normalized?: string; fields?: Record<string, any> }

/** Hold-to-speak mic. Sends audio to the backend and returns the transcript. */
export function MicButton({ onText, hint, size = 'md', interpret = false }: { onText: (t: Transcript) => void; hint?: string; size?: 'md' | 'lg'; interpret?: boolean }) {
  const { t, i18n } = useTranslation()
  const rec = useRef<Recorder | null>(null)
  const [state, setState] = useState<'idle' | 'rec' | 'busy'>('idle')
  const [err, setErr] = useState('')

  const start = async (e: React.PointerEvent) => {
    e.preventDefault(); setErr('')
    try { rec.current = new Recorder(); await rec.current.start(); setState('rec') }
    catch { setErr('🎤 ✗'); setState('idle') }
  }
  const stop = async () => {
    if (state !== 'rec' || !rec.current) return
    setState('busy')
    const blob = await rec.current.stop()
    try {
      const fd = new FormData()
      fd.append('audio', blob, 'speech.webm')
      fd.append('lang_hint', i18n.language)
      if (hint) fd.append('context', hint)
      fd.append('interpret', interpret ? '1' : '0')
      const r = await fetch(`${API}/speech/transcribe`, { method: 'POST', body: fd })
      if (!r.ok) throw new Error()
      const d = await r.json()
      if (d.text) onText(d); else setErr(t('app.retry'))
    } catch { setErr(t('app.errorGeneric')) }
    setState('idle')
  }
  const big = size === 'lg'
  return (
    <div className="flex flex-col items-center gap-1 select-none">
      <button onPointerDown={start} onPointerUp={stop} onPointerLeave={stop} onContextMenu={(e) => e.preventDefault()} aria-label={t('app.holdToSpeak')}
        className={`rounded-full flex items-center justify-center text-white touch-none ${state === 'rec' ? 'bg-danger mic-pulse' : 'bg-primary'} ${big ? 'w-20 h-20' : 'w-14 h-14'}`}>
        {state === 'busy' ? <Loader2 className="animate-spin" /> : <Mic size={big ? 34 : 26} />}
      </button>
      <span className="text-xs text-muted text-center">{state === 'rec' ? t('app.listening') : t('app.holdToSpeak')}</span>
      {err && <span className="text-xs text-danger">{err}</span>}
    </div>
  )
}
