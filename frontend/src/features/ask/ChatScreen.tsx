import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import { Camera, Send, Menu, Plus, Volume2, VolumeX, Check, Pencil, Loader2, AlertTriangle, ImageIcon, X } from 'lucide-react'
import { api, audioUrl, postSSE, API } from '../../lib/api'
import { player } from '../../lib/audio'
import { useApp } from '../../lib/store'
import { MicButton, type Transcript } from '../../components/MicButton'
import { ChatDrawer } from './ChatDrawer'
import { ListenButton } from '../../components/ListenButton'
import { DoseCard, type Dose } from '../../components/DoseCard'
import { Badge } from '../../components/ui'

interface Src { url: string; title?: string; verified?: boolean | string; sample?: boolean }
interface Opt { label: string; value: string }
interface Msg {
  id?: number; role: 'user' | 'assistant'; text: string; lang?: string; audio: string[]; sources: Src[]
  steps: string[]; doses: Dose[]; question?: { options: Opt[]; photo: boolean; slot?: string }
  readback?: { summary: string; message_id: number; answered?: 'yes' | 'fix' }
  photoRequest?: boolean; matches?: { photos: any[]; final?: string; seen?: string }
  imageUrl?: string; notice?: boolean; streaming?: boolean; error?: boolean; notSure?: boolean; doseOffer?: { pest: string; text: string }
}

const blank = (role: Msg['role'], text = ''): Msg => ({ role, text, audio: [], sources: [], steps: [], doses: [] })

function fromServer(m: any): Msg {
  const x = m.extra || {}
  return {
    ...blank(m.role, m.text), id: m.id, lang: m.lang, audio: m.audio || [], sources: m.sources || [],
    doses: x.dose_cards || [], question: x.question, imageUrl: x.image_url,
    readback: x.readback ? { summary: x.readback.summary, message_id: m.id, answered: x.readback_answer } : undefined,
    photoRequest: !!x.photo_request, notSure: !!x.not_sure, notice: !!x.notice, doseOffer: x.dose_offer || undefined,
    matches: x.diagnosis?.matches?.length ? { photos: x.diagnosis.matches, final: x.diagnosis.final, seen: x.diagnosis.seen } : undefined,
  }
}

export function ChatScreen() {
  const { t, i18n } = useTranslation()
  const lang = i18n.language
  const [params, setParams] = useSearchParams()
  const { muted, setMuted } = useApp()
  const [chatId, setChatId] = useState<number | null>(null)
  const [msgs, setMsgs] = useState<Msg[]>([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [drawer, setDrawer] = useState(false)
  const fileRef = useRef<HTMLInputElement>(null)
  const endRef = useRef<HTMLDivElement>(null)
  const abortRef = useRef<AbortController | null>(null)
  const spokeRef = useRef(false)
  const voiceRef = useRef<{ text: string; clear: boolean } | null>(null)  // last spoken text waiting in the input box
  const [attached, setAttached] = useState<{ url: string; id?: number; uploading: boolean; failed?: boolean } | null>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => { player.onChange = setSpeaking; return () => { player.onChange = null } }, [])
  useEffect(() => { api('/speech/warm', { method: 'POST' }).catch(() => {}) }, [])  // load voice models while the farmer reads the screen
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [msgs])

  const start = async (alertId?: number) => {
    abortRef.current?.abort(); player.stop()
    const r = await api<{ id: number; messages: any[] }>('/ask/chats', { method: 'POST', json: { alert_id: alertId ?? null, lang } })
    setChatId(r.id)
    setMsgs(r.messages.map(fromServer))
    sessionStorage.setItem('chatId', String(r.id))
    return r.id
  }

  const openChat = async (id: number) => {
    abortRef.current?.abort(); player.stop()
    const r = await api<{ id: number; messages: any[] }>(`/ask/chats/${id}`)
    setChatId(r.id); setMsgs(r.messages.map(fromServer)); sessionStorage.setItem('chatId', String(r.id)); setInput('')
  }

  // open: alert preload (?alert=), photo prompt (?photo=1), or continue the last chat
  useEffect(() => {
    const alert = params.get('alert')
    const photo = params.get('photo')
    ;(async () => {
      try {
        if (alert) { await start(Number(alert)); setParams({}, { replace: true }); return }
        const chat = Number(params.get('chat') || 0)  // a My Farm follow-up reopens the same chat
        if (chat) {
          const r = await api<{ id: number; messages: any[] }>(`/ask/chats/${chat}`)
          setChatId(r.id); setMsgs(r.messages.map(fromServer)); sessionStorage.setItem('chatId', String(r.id)); setParams({}, { replace: true }); return
        }
        const saved = Number(sessionStorage.getItem('chatId') || 0)
        if (saved && !photo) {
          try { const r = await api<{ id: number; messages: any[] }>(`/ask/chats/${saved}`); setChatId(r.id); setMsgs(r.messages.map(fromServer)); return } catch {}
        }
        await start()
        if (photo) { setParams({}, { replace: true }); setTimeout(() => fileRef.current?.click(), 300) }
      } catch { setMsgs([{ ...blank('assistant', t('app.errorGeneric')), error: true }]) }
    })()
  }, [])

  const patchLast = (fn: (m: Msg) => Msg) => setMsgs((ms) => { const c = [...ms]; c[c.length - 1] = fn(c[c.length - 1]); return c })

  const runStream = async (path: string, body: unknown, spoke: boolean) => {
    setBusy(true); player.stop()
    const ctrl = new AbortController(); abortRef.current = ctrl
    setMsgs((ms) => [...ms, { ...blank('assistant'), streaming: true }])
    const autoVoice = spoke && !useApp.getState().muted
    try {
      await postSSE(path, body, (type, d) => {
        if (type === 'step') patchLast((m) => ({ ...m, steps: m.steps.includes(d.key) ? m.steps : [...m.steps, d.key] }))
        else if (type === 'token') patchLast((m) => ({ ...m, text: m.text + d.text }))
        else if (type === 'audio') { patchLast((m) => ({ ...m, audio: [...m.audio, d.url] })); if (autoVoice) player.push(audioUrl(d.url)!) }
        else if (type === 'question') patchLast((m) => ({ ...m, question: { options: d.options || [], photo: d.photo, slot: d.slot } }))
        else if (type === 'readback') patchLast((m) => ({ ...m, readback: { summary: d.summary, message_id: d.message_id } }))
        else if (type === 'dose') patchLast((m) => ({ ...m, doses: d.cards }))
        else if (type === 'matches') patchLast((m) => ({ ...m, matches: d }))
        else if (type === 'photo_request') patchLast((m) => ({ ...m, photoRequest: true }))
        else if (type === 'sources') patchLast((m) => ({ ...m, sources: d.sources || [] }))
        else if (type === 'error') patchLast((m) => ({ ...m, error: true, text: m.text || t('app.errorGeneric') }))
        else if (type === 'dose_offer') patchLast((m) => ({ ...m, doseOffer: d }))
        else if (type === 'done') patchLast((m) => ({ ...m, id: d.message_id, streaming: false }))
      }, ctrl.signal)
    } catch (e: any) {
      if (e?.name !== 'AbortError') patchLast((m) => ({ ...m, error: true, text: m.text || t('app.errorGeneric') }))
    } finally {
      patchLast((m) => ({ ...m, streaming: false, text: m.text.trim() }))
      setBusy(false)
    }
  }

  const send = async (text: string, opts: { spoke?: boolean; unclear?: boolean; imageId?: number; imageUrl?: string } = {}) => {
    text = text.trim()
    if ((!text && !opts.imageId) || busy) return
    const id = chatId ?? (await start())
    spokeRef.current = !!opts.spoke
    setMsgs((ms) => [...ms.map((m) => ({ ...m, question: undefined })), { ...blank('user', text), imageUrl: opts.imageUrl }])
    setInput('')
    // lang = the app's language setting: photo diagnosis answers follow it (Round 4)
    await runStream(`/ask/chats/${id}/messages`, { text, spoke: !!opts.spoke, unclear: !!opts.unclear, image_id: opts.imageId ?? null, lang: i18n.language }, !!opts.spoke)
  }

  const answerReadback = async (m: Msg, ok: boolean) => {
    if (!m.readback || busy) return
    setMsgs((ms) => ms.map((x) => (x === m ? { ...x, readback: { ...x.readback!, answered: ok ? 'yes' : 'fix' } } : x)))
    setMsgs((ms) => [...ms, blank('user', ok ? t('ask.readBackOk') : t('ask.readBackFix'))])
    await runStream(`/ask/readback/${m.readback.message_id}/confirm`, { ok }, spokeRef.current)
  }

  // Round 4: a chosen photo is only ATTACHED (uploaded in the background, preview above the input box); the farmer can add
  // words or speak, and it goes into the chat only when they press Send.
  const onPhoto = async (f?: File) => {
    if (fileRef.current) fileRef.current.value = ''
    if (!f) return
    const local = URL.createObjectURL(f)
    setAttached({ url: local, uploading: true })
    setTimeout(() => inputRef.current?.focus(), 50)
    try {
      const fd = new FormData(); fd.append('file', f)
      const r = await fetch(`${API}/photos`, { method: 'POST', body: fd })
      if (!r.ok) throw new Error(String(r.status))
      const d = await r.json()
      setAttached((a) => (a && a.url === local ? { url: local, id: d.id, uploading: false } : a))
    } catch {
      setAttached((a) => (a && a.url === local ? { url: local, uploading: false, failed: true } : a))
    }
  }

  // spoken words go into the input box first: the farmer can fix them, then press send
  const onVoice = (tr: Transcript) => {
    voiceRef.current = { text: tr.text, clear: tr.clear !== false }
    setInput(tr.text)
    setTimeout(() => inputRef.current?.focus(), 50)
  }
  const sendInput = () => {
    if (attached?.uploading) return
    const v = voiceRef.current
    const photo = attached?.id ? { imageId: attached.id, imageUrl: attached.url } : {}
    if (!input.trim() && !attached?.id) return
    voiceRef.current = null
    setAttached(null)
    send(input, { ...(v ? { spoke: true, unclear: !v.clear && v.text === input } : {}), ...photo })
  }
  const canSend = !!input.trim() || !!attached?.id
  const last = msgs[msgs.length - 1]
  const empty = msgs.length === 0 || (msgs.length === 1 && msgs[0].role === 'assistant' && !busy && !msgs[0].text)

  return (
    <div className="flex flex-col flex-1 min-h-0">
      <ChatDrawer open={drawer} currentId={chatId} onClose={() => setDrawer(false)} onOpen={(id) => openChat(id)} onNew={() => start()} />
      <div className="flex items-center gap-2 py-2">
        <button onClick={() => setDrawer(true)} aria-label={t('chats.open')} className="min-w-12 min-h-12 -ml-1 rounded-xl text-ink2 flex items-center justify-center"><Menu size={24} strokeWidth={1.75} /></button>
        <h1 className="text-[18px] font-semibold text-ink flex-1 leading-snug">{t('ask.title')}</h1>
        <button onClick={() => { setMuted(!muted); if (!muted) player.stop() }} aria-label={muted ? t('ask.unmute') : t('ask.mute')}
          className="min-w-12 min-h-12 rounded-xl bg-primary-light text-primary flex items-center justify-center">{muted ? <VolumeX /> : <Volume2 />}</button>
        <button onClick={() => start()} aria-label={t('ask.newChat')} className="min-w-12 min-h-12 rounded-xl bg-primary-light text-primary flex items-center justify-center">
          <Plus size={22} /></button>
      </div>

      <div className="flex-1 overflow-y-auto min-h-0 space-y-3 pb-3" aria-live="polite">
        {empty && (
          <div className="mt-4">
            <div className="text-[13px] text-muted font-medium mb-2">{t('ask.examples')}</div>
            <div className="flex flex-col gap-2">
              {['ex1', 'ex2', 'ex3', 'ex4'].map((k) => (
                <button key={k} onClick={() => send(t(`ask.${k}`))} className="text-left bg-white border border-line rounded-xl p-3 text-[15px] active:scale-[0.99]">{t(`ask.${k}`)}</button>
              ))}
            </div>
          </div>
        )}
        {msgs.map((m, i) => m.notice
          ? <div key={i} role="note" className="self-center max-w-[90%] text-center text-[13px] text-muted bg-surface2 border border-line rounded-lg px-3 py-2">{m.text}</div>
          : m.role === 'user'
          ? <UserBubble key={i} m={m} />
          : <BotBubble key={i} m={m} isLast={m === last} busy={busy} onOption={(v) => send(v, { spoke: spokeRef.current })}
              onPhoto={() => fileRef.current?.click()} onReadback={(ok) => answerReadback(m, ok)} />)}
        <div ref={endRef} />
      </div>

      {speaking && (
        <button onClick={() => player.stop()} className="mb-2 self-center bg-ink text-white rounded-full px-4 min-h-11 flex items-center gap-2 text-[13px]">
          <VolumeX size={18} /> {t('app.stop')}</button>
      )}

      <div className="border-t border-line pt-2 pb-1 bg-bg">
        {attached && (
          <div className="flex items-center gap-2.5 mb-2 rounded-xl border border-line bg-white p-1.5 pr-1">
            <img src={attached.url} alt="" className="w-14 h-14 rounded-lg object-cover shrink-0" />
            <div className={`flex-1 min-w-0 text-[13px] leading-snug ${attached.failed ? 'text-danger' : 'text-ink2'}`}>
              {attached.failed ? t('ask.photoFailed') : attached.uploading
                ? <span className="inline-flex items-center gap-1.5 text-muted"><Loader2 size={14} className="animate-spin" /> {t('ask.photoUploading')}</span>
                : t('ask.photoAttached')}
            </div>
            <button onClick={() => setAttached(null)} aria-label={t('ask.photoRemove')} className="min-w-11 min-h-11 rounded-lg text-muted flex items-center justify-center"><X size={20} /></button>
          </div>)}
        {voiceRef.current && input && <div className="text-[13px] text-muted mb-1.5">{t('ask.voiceCheck')}</div>}
        <div className="flex items-end gap-2">
          <button onClick={() => fileRef.current?.click()} disabled={busy} aria-label={t('ask.photo')}
            className="min-w-12 min-h-12 rounded-xl bg-primary-light text-primary flex items-center justify-center disabled:opacity-50"><Camera /></button>
          <textarea ref={inputRef} value={input} onChange={(e) => { setInput(e.target.value); if (!e.target.value) voiceRef.current = null }} rows={input.length > 40 ? 3 : 1} placeholder={t('ask.placeholder')} maxLength={1000}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendInput() } }}
            className="flex-1 min-h-12 max-h-28 resize-none rounded-xl border border-line px-3 py-2.5 text-[16px] focus:border-primary outline-none" />
          {!input.trim() && <MicButton onText={onVoice} onPartial={(x) => setInput(x)} compact main={!attached} />}
          {(canSend || attached) && (
            <button onClick={sendInput} disabled={busy || !canSend} aria-label={t('ask.send')} className="min-w-12 min-h-12 rounded-xl bg-primary text-white flex items-center justify-center disabled:opacity-50">
              {busy ? <Loader2 className="animate-spin" /> : <Send />}</button>)}
        </div>
        <input ref={fileRef} type="file" accept="image/*" capture="environment" className="hidden" onChange={(e) => onPhoto(e.target.files?.[0])} />
      </div>
    </div>
  )
}

/** Answer text with structure: a short line ending in ':' is a section heading (bold), '- ' lines are bullet points. */
function AnswerText({ text }: { text: string }) {
  const lines = text.split('\n').map((l) => l.trim()).filter(Boolean)
  return (
    <>
      {lines.map((l, i) => {
        if (l.length <= 48 && /[:：]$/.test(l) && !l.startsWith('- ')) {
          return <div key={i} className={`font-semibold text-ink ${i ? 'mt-2.5' : ''}`}>{l.replace(/[:：]$/, '')}</div>
        }
        if (l.startsWith('- ') || l.startsWith('• ')) {
          return <div key={i} className="flex gap-2 pl-0.5"><span aria-hidden className="text-primary">•</span><span className="min-w-0">{l.slice(2)}</span></div>
        }
        return <div key={i} className={i ? 'mt-1' : ''}>{l}</div>
      })}
    </>
  )
}

function UserBubble({ m }: { m: Msg }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[85%] bg-primary-light text-ink border border-line rounded-xl rounded-br-sm px-3.5 py-2.5 text-[15px] break-words [overflow-wrap:anywhere]">
        {m.imageUrl && <img src={m.imageUrl} alt="" className="rounded-xl mb-1 max-h-48 object-cover" />}
        {m.text}
      </div>
    </div>
  )
}

const STEP_ORDER = ['understand', 'photo', 'search', 'weather', 'dose', 'guard']

function BotBubble({ m, isLast, busy, onOption, onPhoto, onReadback }: {
  m: Msg; isLast: boolean; busy: boolean; onOption: (v: string) => void; onPhoto: () => void; onReadback: (ok: boolean) => void
}) {
  const { t, i18n } = useTranslation()
  const steps = STEP_ORDER.filter((s) => m.steps.includes(s))
  return (
    <div className="flex flex-col items-start gap-2">
      {steps.length > 0 && (m.streaming || !m.text) && (
        <div className="flex flex-wrap gap-1.5">
          {steps.map((s) => <span key={s} className="text-xs bg-primary-light text-primary rounded-full px-2 py-1 flex items-center gap-1"><Check size={12} /> {t(`ask.step_${s}`)}</span>)}
        </div>
      )}
      <div className={`max-w-[92%] rounded-xl rounded-bl-sm px-4 py-3 text-[16px] leading-relaxed break-words whitespace-pre-line [overflow-wrap:anywhere] ${m.error ? 'bg-danger-light text-danger' : 'bg-white border border-line'}`}>
        {m.text ? <AnswerText text={m.text} /> : m.streaming ? (m.steps[m.steps.length - 1] === 'photo' ? <span className="text-muted">{t('ask.checkingPhoto')} <TypingDots /></span> : <TypingDots />) : null}
        {m.error && <div className="mt-1 text-[15px] flex items-center gap-1"><AlertTriangle size={16} /> {t('ask.notSure')}</div>}
        {!m.streaming && m.text && !m.error && (
          <div className="mt-2 flex items-center gap-2 flex-wrap">
            <ListenButton text={m.text} lang={m.lang || i18n.language} urls={m.audio} compact />
          </div>
        )}
      </div>

      {m.readback && (
        <div className="w-full max-w-[92%] bg-gold-light border border-gold rounded-xl p-3">
          <div className="font-semibold mb-2">{t('ask.readBackTitle')}</div>
          {m.readback.answered
            ? <Badge tone={m.readback.answered === 'yes' ? 'green' : 'gray'}>{m.readback.answered === 'yes' ? t('ask.readBackOk') : t('ask.readBackFix')}</Badge>
            : <div className="flex gap-2">
                <button disabled={busy} onClick={() => onReadback(true)} className="flex-1 min-h-14 rounded-xl bg-primary text-white text-[16px] font-semibold flex items-center justify-center gap-2 disabled:opacity-50"><Check /> {t('ask.readBackOk')}</button>
                <button disabled={busy} onClick={() => onReadback(false)} className="flex-1 min-h-14 rounded-xl bg-white border border-primary text-primary text-[16px] font-semibold flex items-center justify-center gap-2 disabled:opacity-50"><Pencil size={20} /> {t('ask.readBackFix')}</button>
              </div>}
        </div>
      )}

      {m.doses.length > 0 && <div className="w-full space-y-2">{m.doses.map((d, i) => <DoseCard key={i} d={d} />)}</div>}

      {m.matches && m.matches.photos?.length > 0 && (
        <div className="w-full max-w-[92%]">
          <div className="text-[13px] text-muted mb-1 flex items-center gap-1"><ImageIcon size={16} /> {t('ask.matched')}</div>
          <div className="flex gap-2 overflow-x-auto">
            {m.matches.photos.map((p: any, i: number) => (
              <figure key={i} className="shrink-0 w-24"><img src={p.url} alt="" className="w-24 h-24 object-cover rounded-xl border" />
                <figcaption className="text-xs text-center">{p.label}</figcaption></figure>
            ))}
          </div>
        </div>
      )}

      {isLast && !busy && m.doseOffer && (
        <button onClick={() => onOption(m.doseOffer!.text)} className="min-h-12 px-4 rounded-full bg-primary text-white font-medium text-[15px]">{t('ask.getDose')}</button>
      )}

      {isLast && !busy && (m.question?.options?.length || m.question?.photo || m.photoRequest) ? (
        <div className="flex flex-wrap gap-2 max-w-full">
          {m.question?.options?.map((o) => (
            <button key={o.value} onClick={() => onOption(o.value)} className="min-h-11 px-4 rounded-lg bg-white border border-line text-ink font-medium text-[15px]">{o.label}</button>
          ))}
          {(m.question?.photo || m.photoRequest) && (
            <button onClick={onPhoto} className="min-h-12 px-4 rounded-full bg-primary text-white font-semibold text-[15px] flex items-center gap-2"><Camera size={18} /> {t('ask.photoAsk')}</button>
          )}
        </div>
      ) : null}

      {/* Round 4 (owner's decision): no "Source" line under Ask answers. The backend still sends and saves the sources
          (m.sources), so the line can come back; dose cards keep their own source + unverified label. */}
    </div>
  )
}

function TypingDots() {
  return <span className="inline-flex gap-1 py-2" aria-label="…">{[0, 1, 2].map((i) => <span key={i} className="w-2.5 h-2.5 rounded-full bg-muted animate-bounce" style={{ animationDelay: `${i * 0.15}s` }} />)}</span>
}
