import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { Phone, Clock, HelpCircle, Send, FileText, CheckSquare, Square, Loader2, Save } from 'lucide-react'
import { api, audioUrl } from '../../lib/api'
import { player } from '../../lib/audio'
import { useApp } from '../../lib/store'
import { ListenButton } from '../../components/ListenButton'
import { MicButton } from '../../components/MicButton'
import { newClaim } from './ClaimScreen'
import { Card, SectionTitle, SmallButton, Loading, ErrorBox, Badge, SourceLink } from '../../components/ui'

interface Task { id: number; key: string; text_en: string; text_ta: string; help_en: string; help_ta: string; kind: string; status: string; completed_at?: string }
interface Todo {
  claim: { id: number; path: string; docket_no?: string; event_at?: string; village?: string; village_ta?: string; survey_no?: string; crop_ta?: string; crop_en?: string; acres?: number; insured?: string; farmer_name?: string }
  deadline?: string; now: string; helplines: Record<string, string>; relief_note_en?: string; relief_note_ta?: string
  relief_threshold_pct?: number; relief_go_url?: string; sources: { label: string; url: string }[]; verified: boolean; tasks: Task[]
}

function useCountdown(deadline?: string, serverNow?: string) {
  // app clock (demo clock) = server time when the data came + time passed since then
  const [got, setGot] = useState(() => ({ server: serverNow, at: Date.now() }))
  if (got.server !== serverNow) setGot({ server: serverNow, at: Date.now() })
  const [, tick] = useState(0)
  useEffect(() => { const i = setInterval(() => tick((x) => x + 1), 30000); return () => clearInterval(i) }, [])
  if (!deadline || !serverNow) return null
  return new Date(deadline).getTime() - (new Date(serverNow).getTime() + (Date.now() - got.at))
}

export function TodoList({ cid }: { cid: number }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const nav = useNavigate()
  const muted = useApp((s) => s.muted)
  const [d, setD] = useState<Todo | null>(null)
  const [err, setErr] = useState(false)
  const [docket, setDocket] = useState('')
  const [help, setHelp] = useState('')
  const [helpBusy, setHelpBusy] = useState(false)
  const [reply, setReply] = useState<{ text: string; audio: string[]; added: string[] } | null>(null)
  const [openHelp, setOpenHelp] = useState<number | null>(null)
  const helpRef = useRef<HTMLDivElement>(null)

  const load = () => { setErr(false); api<Todo>(`/claims/${cid}/tasks`).then((x) => { setD(x); setDocket(x.claim.docket_no || '') }).catch(() => setErr(true)) }
  useEffect(load, [cid])
  const left = useCountdown(d?.deadline, d?.now)

  if (err) return <div className="mt-6"><ErrorBox onRetry={load} /></div>
  if (!d) return <Loading />

  const toggle = async (task: Task) => setD(await api<Todo>(`/claims/${cid}/tasks/${task.id}/complete`, { method: 'POST', json: { done: task.status !== 'done' } }))
  const saveDocket = async () => setD(await api<Todo>(`/claims/${cid}/docket`, { method: 'POST', json: { docket_no: docket } }))
  const askHelp = async (text: string, spoke = false) => {
    text = text.trim(); if (!text) return
    setHelpBusy(true); setReply(null)
    try {
      const r = await api<any>(`/claims/${cid}/help`, { method: 'POST', json: { text, spoke } })
      setD(r.tasks); setHelp('')
      setReply({ text: r.reply, audio: r.audio || [], added: r.ops.filter((o: any) => o.op === 'add' || o.op === 'edit').map((o: any) => o.task) })
      if (spoke && !muted && r.audio?.length) player.playAll(r.audio.map((u: string) => audioUrl(u)!))
    } catch { setReply({ text: t('app.errorGeneric'), audio: [], added: [] }) }
    setHelpBusy(false)
  }

  const c = d.claim
  const pmfby = d.helplines.pmfby
  const insuredPath = c.path !== 'not_insured'
  const script = ta
    ? `வணக்கம். என் பெயர் ${c.farmer_name || '___'}. ${c.village_ta || c.village || '___'} கிராமம், சர்வே எண் ${c.survey_no || '___'}. ${c.crop_ta || '___'} ${c.acres ?? '___'} ஏக்கர். ${c.event_at ? new Date(c.event_at).toLocaleDateString('en-GB') : '___'} அன்று சேதம். பயிர் காப்பீட்டு இழப்பைப் பதிவு செய்ய வேண்டும்.`
    : `Hello. My name is ${c.farmer_name || '___'}. Village ${c.village || '___'}, survey number ${c.survey_no || '___'}. ${c.crop_en || '___'}, ${c.acres ?? '___'} acres. Damage on ${c.event_at ? new Date(c.event_at).toLocaleDateString('en-GB') : '___'}. I want to report a crop insurance loss.`
  const pending = d.tasks.filter((x) => x.status !== 'done')
  const done = d.tasks.filter((x) => x.status === 'done')
  const h = left != null && left > 0 ? Math.floor(left / 3600000) : 0
  const m = left != null && left > 0 ? Math.floor((left % 3600000) / 60000) : 0

  return (
    <div className="flex-1 min-h-0 overflow-y-auto pb-6">
      <div className="flex items-center gap-2 mt-2">
        <h1 className="text-[18px] font-semibold text-ink flex-1 leading-snug">{t('claim.todo')}</h1>
        <SmallButton icon={<FileText size={18} />} onClick={() => nav(`/claim/${cid}/report`)}>{t('claim.report')}</SmallButton>
      </div>
      {!d.verified && <div className="mt-1"><Badge tone="gold">{t('app.sample')}</Badge></div>}

      {insuredPath && left != null && (
        <Card tone={left > 0 ? 'yellow' : 'red'} className="mt-3 flex items-center gap-3">
          <Clock className="shrink-0" size={30} />
          <div className="text-[16px] font-semibold">{left > 0 ? t('claim.hoursLeft', { h, m }) : t('claim.deadlinePassed')}</div>
        </Card>
      )}

      {insuredPath && pmfby && (
        <Card className="mt-3 border border-danger">
          <a href={`tel:${pmfby}`} className="w-full min-h-14 rounded-xl bg-danger text-white text-[18px] font-semibold flex items-center justify-center gap-3"><Phone /> {t('claim.call', { n: pmfby })}</a>
          <div className="mt-3 font-semibold">{t('claim.callScript')}</div>
          <div className="mt-1 bg-surface2 rounded-xl p-3 text-[15px] flex gap-2 items-start"><span className="flex-1">{script}</span><ListenButton text={script} compact /></div>
          <label className="block mt-3 font-semibold">{t('claim.docket')}</label>
          <div className="flex gap-2 mt-1">
            <input value={docket} onChange={(e) => setDocket(e.target.value)} maxLength={60} className="flex-1 min-h-12 rounded-xl border border-line px-3 text-[16px]" />
            <SmallButton icon={<Save size={18} />} onClick={saveDocket} variant="primary">{t('app.save')}</SmallButton>
          </div>
        </Card>
      )}

      <div className="space-y-2 mt-3">
        {pending.map((x) => (
          <Card key={x.id} className={`!p-3 ${reply?.added.includes(x.key) ? 'ring-2 ring-gold' : ''}`}>
            <div className="flex items-start gap-2">
              <button onClick={() => toggle(x)} aria-label={t('claim.markDone')} className="min-w-12 min-h-12 flex items-center justify-center text-primary"><Square size={20} /></button>
              <div className="flex-1 text-[16px] leading-snug pt-2">{ta ? x.text_ta : x.text_en}</div>
              <ListenButton text={ta ? x.text_ta : x.text_en} compact />
            </div>
            <div className="flex gap-2 mt-1 ml-14">
              {(x.help_en || x.help_ta) && <button onClick={() => setOpenHelp(openHelp === x.id ? null : x.id)} className="text-primary font-semibold text-[15px] flex items-center gap-1 min-h-11"><HelpCircle size={18} /> {t('claim.tip')}</button>}
              <button onClick={() => helpRef.current?.scrollIntoView({ behavior: 'smooth' })} className="text-danger font-semibold text-[15px] flex items-center gap-1 min-h-11"><HelpCircle size={18} /> {t('claim.needHelp')}</button>
            </div>
            {openHelp === x.id && <div className="ml-14 mt-1 text-[15px] bg-primary-light rounded-xl p-2">{ta ? x.help_ta : x.help_en}</div>}
          </Card>
        ))}
      </div>

      {d.relief_note_ta && (
        <Card tone="gold" className="mt-3 text-[15px]">
          {ta ? d.relief_note_ta : d.relief_note_en}
          {d.relief_go_url ? <div className="mt-1"><SourceLink url={d.relief_go_url} /></div> : null}
        </Card>
      )}

      <div ref={helpRef}>
        <SectionTitle>{t('claim.needHelp')}</SectionTitle>
        <Card>
          <p className="text-[15px] mb-2">{t('claim.helpPrompt')}</p>
          <div className="flex items-end gap-2">
            <textarea value={help} onChange={(e) => setHelp(e.target.value)} rows={2} placeholder={t('claim.helpPlaceholder')} maxLength={2000}
              className="flex-1 rounded-xl border border-line px-3 py-2 text-[16px] focus:border-primary outline-none" />
            {help.trim()
              ? <button onClick={() => askHelp(help)} disabled={helpBusy} aria-label={t('claim.send')} className="min-w-12 min-h-12 rounded-xl bg-primary text-white flex items-center justify-center disabled:opacity-50">{helpBusy ? <Loader2 className="animate-spin" /> : <Send />}</button>
              : <MicButton onText={(tr) => askHelp(tr.text, true)} compact />}
          </div>
          {helpBusy && <div className="text-muted mt-2 flex items-center gap-2"><Loader2 className="animate-spin" size={16} /> {t('app.loading')}</div>}
          {reply && <div className="mt-3 bg-primary-light rounded-xl p-3 text-[16px] flex gap-2 items-start"><span className="flex-1">{reply.text}</span><ListenButton text={reply.text} urls={reply.audio} compact /></div>}
        </Card>
      </div>

      {done.length > 0 && (<>
        <SectionTitle>{t('claim.doneTitle')}</SectionTitle>
        <div className="space-y-2">
          {done.map((x) => (
            <Card key={x.id} className="!p-3 opacity-70">
              <div className="flex items-start gap-2">
                <button onClick={() => toggle(x)} aria-label={t('claim.markDone')} className="min-w-12 min-h-12 flex items-center justify-center text-ok"><CheckSquare size={20} /></button>
                <div className="flex-1 pt-2"><div className="text-[16px] line-through">{ta ? x.text_ta : x.text_en}</div>
                  {x.completed_at && <div className="text-[13px] text-muted">{t('claim.completedOn', { date: new Date(x.completed_at).toLocaleDateString('en-GB') })}</div>}</div>
              </div>
            </Card>
          ))}
        </div>
      </>)}

      <div className="mt-4 flex flex-col gap-1">{d.sources.map((s) => <SourceLink key={s.url} url={s.url} label={s.label} />)}</div>
      <p className="text-[13px] text-muted mt-3">{t('claim.disclaimer')}</p>
      <SmallButton className="mt-4 w-full" onClick={async () => nav(`/claim/${await newClaim(i18n.language)}/chat`)}>{t('claim.newClaim')}</SmallButton>
    </div>
  )
}
