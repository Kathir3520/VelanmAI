import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Check, Clock, Mic, AlertOctagon, CalendarCheck, Info, ChevronDown, ChevronUp, Bell, X } from 'lucide-react'
import { api } from '../../lib/api'
import { SmallButton } from '../../components/ui'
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
    const show = () => fresh.forEach((a) => { try { new Notification(title, { body: a.text?.[lang], icon: '/logo-192.png', tag: `alert-${a.id}` }) } catch {} })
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

const GROUPS = [
  { level: 'red', key: 'ui4.critical', dot: 'bg-danger' },
  { level: 'yellow', key: 'ui4.warning', dot: 'bg-warn' },
  { level: 'green', key: 'ui4.info', dot: 'bg-ok' },
] as const
/** Same text in the current language = one alert (keep the first, which the API sends newest-first). */
function dedupe(alerts: any[], lang: string) {
  const seen = new Set<string>()
  return alerts.filter((a) => {
    const k = (a.text?.[lang] || '').trim()
    if (!k) return true
    if (seen.has(k)) return false
    seen.add(k); return true
  })
}
/** My Farm: bell with an unread count; tap opens a small panel with alerts grouped Critical / Warning / Information.
 *  Opening does not change any alert status; only OK / Later on a card does. Shakes while an urgent alert is unread. */
export function AlertsBell() {
  const { t, i18n } = useTranslation()
  const lang = i18n.language
  const q = useAlerts()
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const raw = q.data?.alerts || []
  useNotify(raw, lang, t('alert.notifTitle'))
  const alerts = dedupe(raw, lang)
  const unread = alerts.filter((a) => a.status === 'new').length
  const urgent = alerts.some((a) => a.level === 'red' && a.status === 'new')
  useEffect(() => {
    if (!open) return
    const out = (e: PointerEvent) => { if (box.current && !box.current.contains(e.target as Node)) setOpen(false) }
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('pointerdown', out); document.addEventListener('keydown', esc)
    return () => { document.removeEventListener('pointerdown', out); document.removeEventListener('keydown', esc) }
  }, [open])
  const label = unread ? `${t('ui4.bell')}: ${t('ui4.bellUnread', { n: unread })}` : t('ui4.bell')
  return (
    <div ref={box} className="relative">
      <button onClick={() => setOpen(!open)} aria-expanded={open} aria-haspopup="dialog" aria-label={label}
        className={`relative min-h-11 min-w-11 rounded-full flex items-center justify-center border transition ${open ? 'bg-primary-light border-primary text-primary' : 'bg-white border-line text-ink2 hover:bg-surface2'}`}>
        <Bell size={22} strokeWidth={1.75} className={urgent ? 'bell-shake' : ''} />
        {unread > 0 && (
          <span aria-hidden className={`absolute -top-1 -right-1 min-w-5 h-5 px-1 rounded-full text-white text-[11px] font-bold leading-5 text-center ring-2 ring-bg ${urgent ? 'bg-danger' : 'bg-primary'}`}>{unread > 9 ? '9+' : unread}</span>)}
      </button>
      {open && (
        <div role="dialog" aria-label={t('ui4.bell')}
          className="fade-in absolute right-0 top-full mt-2 z-30 w-[min(calc(100vw-2rem),448px)] max-h-[70vh] overflow-y-auto bg-bg border border-line rounded-2xl shadow-xl">
          <div className="sticky top-0 z-10 bg-bg/95 backdrop-blur flex items-center justify-between gap-2 pl-4 pr-1 py-1 border-b border-line">
            <div className="text-[16px] font-semibold text-ink">{t('ui4.bell')}{unread > 0 && <span className="ml-2 text-[13px] font-medium text-muted">{t('ui4.bellUnread', { n: unread })}</span>}</div>
            <button onClick={() => setOpen(false)} aria-label={t('app.close')} className="min-h-11 min-w-11 flex items-center justify-center text-muted"><X size={20} /></button>
          </div>
          <div className="p-3 flex flex-col gap-3">
            {!alerts.length && <div className="text-[15px] text-muted text-center py-6">{t('ui4.noAlerts')}</div>}
            {GROUPS.map((g) => {
              const items = alerts.filter((a) => a.level === g.level)
              if (!items.length) return null
              return (
                <section key={g.level}>
                  <h3 className="flex items-center gap-2 text-[13px] font-semibold text-ink2 mb-1.5 px-0.5">
                    <span aria-hidden className={`w-2 h-2 rounded-full ${g.dot}`} />{t(g.key)}
                    <span className="text-muted font-medium">({items.length})</span>
                  </h3>
                  <div className="flex flex-col gap-2">{items.map((a: any) => <AlertCard key={a.id} a={a} />)}</div>
                </section>)
            })}
          </div>
        </div>)}
    </div>
  )
}
