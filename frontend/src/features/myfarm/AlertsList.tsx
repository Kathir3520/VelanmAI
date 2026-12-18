import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Check, Clock, Mic, AlertOctagon, CalendarCheck, Info, ChevronDown, ChevronUp } from 'lucide-react'
import { api } from '../../lib/api'
import { SmallButton, SectionTitle } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'
import { useRefreshFarm } from './hooks'

export const useAlerts = () => useQuery({ queryKey: ['alerts'], queryFn: () => api('/alerts'), refetchInterval: 60_000 })

/** Phone notification for new red alerts (only once per alert). */
function useNotify(alerts: any[], lang: string, title: string) {
  useEffect(() => {
    if (!('Notification' in window)) return
    const seen: number[] = JSON.parse(localStorage.getItem('notified') || '[]')
    const fresh = alerts.filter((a) => a.level === 'red' && a.status === 'new' && !seen.includes(a.id))
    if (!fresh.length) return
    const show = () => fresh.forEach((a) => { try { new Notification(title, { body: a.text?.[lang], icon: '/favicon.svg', tag: `alert-${a.id}` }) } catch {} })
    if (Notification.permission === 'granted') show()
    else if (Notification.permission === 'default') Notification.requestPermission().then((p) => p === 'granted' && show())
    localStorage.setItem('notified', JSON.stringify([...seen, ...fresh.map((a) => a.id)].slice(-200)))
  }, [alerts, lang, title])
}

const ICONS: any = { red: <AlertOctagon className="text-danger" />, yellow: <CalendarCheck className="text-warn" />, green: <Info className="text-ok" /> }

/** First short sentence of an alert ("Don't spray today") for the one-line row; the rest shows when opened. */
export const shortText = (text: string) => {
  const first = (text.split(/[:.!?।]\s/)[0] || text).trim()
  return first.length > 70 ? first.slice(0, 68).trimEnd() + '…' : first
}

/** One line: icon + one short sentence + chevron. Tap to open: full text, Listen, OK, Later, Ask, Details. */
export function AlertCard({ a, open: startOpen = false }: { a: any; open?: boolean }) {
  const { t, i18n } = useTranslation()
  const lang = i18n.language
  const nav = useNavigate()
  const refresh = useRefreshFarm()
  const [open, setOpen] = useState(startOpen)
  const set = async (status: string) => { await api(`/alerts/${a.id}/status`, { method: 'POST', json: { status } }); refresh() }
  const text = a.text?.[lang] || ''
  const border = a.level === 'red' ? 'border-l-danger' : a.level === 'yellow' ? 'border-l-warn' : 'border-l-ok'
  return (
    <div className={`bg-white border border-line border-l-4 ${border} rounded-xl ${a.status === 'later' ? 'opacity-60' : ''}`}>
      <button onClick={() => setOpen(!open)} aria-expanded={open} aria-label={`${t(`alert.level_${a.level}`)}: ${text}`}
        className="w-full min-h-12 px-3 py-2 flex items-center gap-2.5 text-left">
        <span className="shrink-0 [&>svg]:w-5 [&>svg]:h-5">{ICONS[a.level]}</span>
        <span className="flex-1 text-[15px] text-ink truncate">{shortText(text)}</span>
        {open ? <ChevronUp size={20} className="shrink-0 text-muted" /> : <ChevronDown size={20} className="shrink-0 text-muted" />}
      </button>
      {open && (
        <div className="px-3 pb-3 -mt-0.5">
          <p className="text-[15px] text-ink2 leading-snug">{text}</p>
          <div className="flex gap-2 mt-3 flex-wrap items-center">
            <ListenButton compact text={text} urls={lang === "ta" ? a.audio_ta : a.audio_en} />
            <SmallButton icon={<Check size={18} />} onClick={() => set('ok')}>{t('farm.ok')}</SmallButton>
            {a.status !== 'later' && <SmallButton icon={<Clock size={18} />} onClick={() => set('later')}>{t('farm.later')}</SmallButton>}
            {!a.claim_id && <SmallButton variant="ghost" icon={<Mic size={18} />} onClick={() => nav(`/ask?alert=${a.id}`)}>{t('farm.askAbout')}</SmallButton>}
            <SmallButton variant="ghost" onClick={() => nav(a.claim_id ? `/claim/${a.claim_id}/todo` : `/farm/alert/${a.id}`)}>{t('farm3.details')}</SmallButton>
          </div>
        </div>
      )}
    </div>
  )
}

export function AlertsList() {
  const { t, i18n } = useTranslation()
  const q = useAlerts()
  const [all, setAll] = useState(false)
  const alerts = q.data?.alerts || []
  useNotify(alerts, i18n.language, t('alert.notifTitle'))
  if (!alerts.length) return null
  return (
    <div>
      <SectionTitle>{t('farm.alerts')}</SectionTitle>
      <div className="flex flex-col gap-2">{(all ? alerts : alerts.slice(0, 3)).map((a: any) => <AlertCard key={a.id} a={a} />)}</div>
      {alerts.length > 3 && <SmallButton variant="ghost" className="mt-1" onClick={() => setAll(!all)}>{all ? t('farm3.hideAll') : t('farm3.seeAll', { n: alerts.length })}</SmallButton>}
    </div>
  )
}
