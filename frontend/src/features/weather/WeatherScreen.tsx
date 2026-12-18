import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Umbrella } from 'lucide-react'
import { api } from '../../lib/api'
import { BigButton, Card, ErrorBox, Loading, SectionTitle, SourceLink, Badge } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'
import { wxBucket, wxIcon } from '../../lib/weather'
import { useProfile } from '../myfarm/hooks'

export function WeatherScreen() {
  const { t, i18n } = useTranslation()
  const lang = i18n.language, ta = lang === 'ta'
  const nav = useNavigate()
  const prof = useProfile()
  const village = prof.data?.profile?.village
  const q = useQuery({ queryKey: ['weather', village], queryFn: () => api(`/weather?village=${encodeURIComponent(village)}`), enabled: !!village, refetchInterval: 30 * 60_000 })
  if (prof.isLoading) return <Loading />
  if (!village) return (<div className="pt-4"><Card className="flex flex-col gap-3">{t('weather.setupFirst')}<BigButton onClick={() => nav('/farm/setup')}>{t('farm.startSetup')}</BigButton></Card></div>)
  if (q.isLoading) return <Loading />
  if (q.isError) return <ErrorBox onRetry={() => q.refetch()} />
  const w = q.data
  const c = w.current
  const today = w.days[0]
  const loc = ta ? 'ta-IN' : 'en-IN'
  const desc = (code: number) => t(`wx.${wxBucket(code)}`)
  // What to do today: at most 2 plain lines = the first sentence of each advice from the weather rules (full text is on My Farm alerts).
  const todo: string[] = (w.advice || []).map((a: any) => (a[lang] || '').split(/(?<=[.!?।])\s/)[0].replace(/[:：]\s*$/, '')).filter(Boolean).slice(0, 2)
  const speech = `${(ta && w.village_ta) || w.village}: ${Math.round(c.temp)}°. ${desc(today.code)}. ${t('weather.rainChance')} ${today.prob}%. ${todo.join('. ')}`
  const Icon = wxIcon(today.code)
  return (
    <div className="fade-in">
      {w.simulated_rain && <div className="mt-2"><Badge tone="red">{t('wx.simulated')}</Badge></div>}
      {w.stale && <div className="mt-2"><Badge tone="gold">{t('weather.cached')}</Badge></div>}
      <Card className="mt-3">
        <div className="flex justify-between items-start gap-2">
          <div className="text-[16px] font-medium text-ink2">{(ta && w.village_ta) || w.village}</div>
          <ListenButton iconOnly text={speech} />
        </div>
        <div className="flex items-center gap-4 mt-1">
          <Icon size={56} strokeWidth={1.5} className="text-ink2 shrink-0" />
          <div>
            <div className="text-[48px] font-semibold leading-none">{Math.round(c.temp)}°</div>
            <div className="text-[17px] mt-1">{desc(today.code)}</div>
          </div>
        </div>
        <div className="mt-4 flex items-center gap-2 text-[16px]"><Umbrella size={20} className="text-muted" />{t('weather.rainToday', { n: today.prob })}</div>
        <div className="text-[12px] text-muted mt-2">{t('weather.updated', { time: new Date(w.fetched_at).toLocaleString(loc, { hour: 'numeric', minute: '2-digit', day: 'numeric', month: 'short' }) })}</div>
      </Card>

      {todo.length > 0 && (<><SectionTitle>{t('weather.todo')}</SectionTitle>
        <Card tone="gold" onClick={() => nav('/farm')}>
          <ul className="flex flex-col gap-1.5 text-[16px]">{todo.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </Card></>)}

      <SectionTitle>{t('weather.next7')}</SectionTitle>
      <div className="rounded-xl border border-line bg-white divide-y divide-line">
        {w.days.slice(0, 7).map((d: any, i: number) => {
          const I = wxIcon(d.code)
          return (
            <div key={d.date} className="min-h-12 px-3 flex items-center gap-3 text-[15px]" aria-label={`${desc(d.code)}`}>
              <div className="w-20 font-medium">{i === 0 ? t('weather.today') : new Date(d.date + 'T00:00').toLocaleDateString(loc, { weekday: 'short', day: 'numeric' })}</div>
              <I size={22} className="text-ink2 shrink-0" />
              <div className="flex-1 text-right"><b>{Math.round(d.tmax)}°</b> <span className="text-muted">/ {Math.round(d.tmin)}°</span></div>
              <div className={`w-16 text-right inline-flex items-center justify-end gap-1 ${d.prob >= 60 ? 'text-primary font-semibold' : 'text-muted'}`}><Umbrella size={14} />{d.prob}%</div>
            </div>)
        })}
      </div>
      <div className="mt-3"><SourceLink url={w.source_url} label="Open-Meteo" /></div>
    </div>
  )
}
