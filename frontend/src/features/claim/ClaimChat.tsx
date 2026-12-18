import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { Send, Loader2, Camera, Plus } from 'lucide-react'
import { api, audioUrl } from '../../lib/api'
import { player } from '../../lib/audio'
import { useApp } from '../../lib/store'
import { MicButton } from '../../components/MicButton'
import { ListenButton } from '../../components/ListenButton'
import { ErrorBox, Loading } from '../../components/ui'
import { newClaim, type ClaimData } from './ClaimScreen'

/** One question at a time: speak, type, or tap an answer chip. */
export function ClaimChat({ cid }: { cid: number }) {
  const { t, i18n } = useTranslation()
  const nav = useNavigate()
  const muted = useApp((s) => s.muted)
  const [data, setData] = useState<ClaimData | null>(null)
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(false)
  const endRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)
  const sending = useRef(false)  // blocks a double tap before React re-renders
  const spokeRef = useRef(false)  // the text in the box came from the mic (cleared when the farmer edits it away)
  const heard = (text: string) => { spokeRef.current = true; setInput(text); setTimeout(() => inputRef.current?.focus(), 0) }
  const sendInput = () => { const sp = spokeRef.current; spokeRef.current = false; send(input, sp) }

  const load = async () => { setErr(false); try { setData(await api<ClaimData>(`/claims/${cid}`)) } catch { setErr(true) } }
  useEffect(() => { load(); api('/speech/warm', { method: 'POST' }).catch(() => {}) }, [cid])
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [data, busy])

  const send = async (text: string, spoke = false) => {
    text = text.trim()
    if (!text || busy || sending.current) return
    sending.current = true
    setBusy(true); setInput(''); player.stop()
    setData((d) => d && { ...d, messages: [...d.messages, { id: -1, role: 'user', text, extra: {}, audio: [] }] })
    try {
      const d = await api<ClaimData>(`/claims/${cid}/answer`, { method: 'POST', json: { text, spoke } })
      setData(d)
      const last = d.messages[d.messages.length - 1]
      if (d.spoke && !muted && last?.audio?.length) player.playAll(last.audio.map((u) => audioUrl(u)!))
    } catch { setErr(true) }
    setBusy(false); sending.current = false
  }

  if (err && !data) return <div className="mt-6"><ErrorBox onRetry={load} /></div>
  if (!data) return <Loading />
  const msgs = data.messages
  const last = msgs[msgs.length - 1]
  const opts: { label: string; value: string }[] = last?.role === 'assistant' ? last.extra?.options || [] : []
  const toPhotos = data.status !== 'collecting'
  const opening = msgs.length === 1 && last?.extra?.slot === 'story'

  return (
    <div className="flex flex-col flex-1 min-h-0">
      <div className="flex items-center gap-2 py-2">
        <h1 className="text-[18px] font-semibold text-ink flex-1 leading-snug">{t('claim.title')}</h1>
        <button onClick={async () => nav(`/claim/${await newClaim(i18n.language)}/chat`)} aria-label={t('claim.newClaim')}
          className="min-h-12 px-3 rounded-xl bg-white border border-line text-ink flex items-center gap-1 text-[13px] font-semibold"><Plus size={18} /> {t('claim.newClaim')}</button>
      </div>
      {opening ? (
        <div className="flex-1 min-h-0 overflow-y-auto flex flex-col items-center text-center pt-6 pb-3 gap-4">
          <h2 className="text-[24px] font-semibold leading-snug text-ink">{last.text}</h2>
          <ListenButton text={last.text} lang={data.lang} urls={last.audio} />
          <div className="mt-2"><MicButton size="xl" main onText={(tr) => heard(tr.text)} /></div>
          {input && <div className="text-[13px] text-muted">{t('ask.voiceCheck')}</div>}
          <div className="w-full flex items-end gap-2 mt-2">
            <textarea ref={inputRef} value={input} onChange={(e) => { setInput(e.target.value); if (!e.target.value) spokeRef.current = false }} rows={3} placeholder={t('claim.storyPh')} maxLength={2000}
              className="flex-1 min-h-24 resize-none rounded-xl border border-line bg-white px-3 py-2.5 text-[16px] text-left focus:border-primary outline-none" />
            <button onClick={sendInput} disabled={busy || !input.trim()} aria-label={t('claim.send')} className="min-w-12 min-h-12 rounded-xl bg-primary text-white flex items-center justify-center disabled:opacity-40"><Send /></button>
          </div>
          {busy && <div className="text-muted flex items-center gap-2"><Loader2 className="animate-spin" size={18} /> {t('app.loading')}</div>}
          {err && <div className="text-danger text-[15px]">{t('app.errorGeneric')}</div>}
        </div>
      ) : (
      <div className="flex-1 min-h-0 overflow-y-auto space-y-3 pb-3" aria-live="polite">
        {msgs.map((m, i) => m.role === 'user'
          ? <div key={i} className="flex justify-end"><div className="max-w-[85%] bg-primary text-white rounded-xl rounded-br-sm px-4 py-2.5 text-[16px] break-words">{m.text}</div></div>
          : <div key={i} className="max-w-[92%] bg-white border border-line rounded-xl rounded-bl-sm px-4 py-3 text-[16px] leading-relaxed">
              {m.text}
              <div className="mt-2"><ListenButton text={m.text} lang={data.lang} urls={m.audio} compact /></div>
            </div>)}
        {busy && <div className="text-muted flex items-center gap-2"><Loader2 className="animate-spin" size={18} /> {t('app.loading')}</div>}
        {!busy && opts.length > 0 && !toPhotos && (
          <div className="flex flex-wrap gap-2">
            {opts.map((o) => <button key={o.value} onClick={() => send(o.value)} className="min-h-12 px-4 rounded-full bg-white border border-primary text-primary font-semibold text-[15px] active:scale-95">{o.label}</button>)}
          </div>
        )}
        {toPhotos && <button onClick={() => nav(`/claim/${cid}/photos`)} className="w-full min-h-14 rounded-xl bg-danger text-white text-[16px] font-semibold flex items-center justify-center gap-2"><Camera /> {t('claim.photosTitle')}</button>}
        {err && <div className="text-danger text-[15px]">{t('app.errorGeneric')}</div>}
        <div ref={endRef} />
      </div>)}
      {!toPhotos && !opening && (
        <div className="border-t border-line pt-2 pb-1 flex items-end gap-2">
          <textarea ref={inputRef} value={input} onChange={(e) => { setInput(e.target.value); if (!e.target.value) spokeRef.current = false }} rows={1} placeholder={t('claim.typeHere')} maxLength={2000}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendInput() } }}
            className="flex-1 min-h-12 max-h-28 resize-none rounded-xl border border-line px-3 py-2.5 text-[16px] focus:border-primary outline-none" />
          {input.trim()
            ? <button onClick={sendInput} disabled={busy} aria-label={t('claim.send')} className="min-w-12 min-h-12 rounded-xl bg-primary text-white flex items-center justify-center disabled:opacity-50"><Send /></button>
            : <MicButton onText={(tr) => heard(tr.text)} compact />}
        </div>
      )}
      <p className="text-xs text-muted text-center pb-1">{t('claim.disclaimer')}</p>
    </div>
  )
}
