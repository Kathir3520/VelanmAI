import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Check, Clock, Mic, AlertOctagon, CalendarCheck, Info } from 'lucide-react'
import { api } from '../../lib/api'
import { Card, SmallButton, SectionTitle } from '../../components/ui'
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

export function AlertCard({ a }: { a: any }) {
  const { t, i18n } = useTranslation()
  const lang = i18n.language
  const nav = useNavigate()
  const refresh = useRefreshFarm()
  const set = async (status: string) => { await api(`/alerts/${a.id}/status`, { method: 'POST', json: { status } }); refresh() }
  const text = a.text?.[lang] || ''
  return (
    <Card tone={a.level} className={a.status === 'later' ? 'opacity-60' : ''} onClick={() => nav(a.claim_id ? `/claim/${a.claim_id}/todo` : `/farm/alert/${a.id}`)}>
      <div className="flex gap-2 items-start">
        <span className="shrink-0 mt-1">{ICONS[a.level]}</span>
        <div className="flex-1">
          <div className="text-[12px] font-semibold text-muted">{t(`alert.level_${a.level}`)}</div>
          <div className="text-[15px] text-ink leading-snug mt-0.5 line-clamp-3">{text}</div>
        </div>
      </div>
      <div className="flex gap-2 mt-3 flex-wrap items-center" onClick={(e) => e.stopPropagation()}>
        <ListenButton compact text={text} urls={lang === "ta" ? a.audio_ta : a.audio_en} />
        <SmallButton icon={<Check size={18} />} onClick={() => set('ok')}>{t('farm.ok')}</SmallButton>
        {a.status !== 'later' && <SmallButton icon={<Clock size={18} />} onClick={() => set('later')}>{t('farm.later')}</SmallButton>}
        {!a.claim_id && <SmallButton variant="ghost" icon={<Mic size={18} />} onClick={() => nav(`/ask?alert=${a.id}`)}>{t('farm.askAbout')}</SmallButton>}
      </div>
    </Card>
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
      <div className="flex flex-col gap-3">{(all ? alerts : alerts.slice(0, 2)).map((a: any) => <AlertCard key={a.id} a={a} />)}</div>
      {alerts.length > 2 && <SmallButton variant="ghost" className="mt-1" onClick={() => setAll(!all)}>{all ? t('farm3.hideAll') : t('farm3.moreAlerts', { n: alerts.length - 2 })}</SmallButton>}
    </div>
  )
}
