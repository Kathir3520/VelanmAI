import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Droplets, Wind, Umbrella, Thermometer } from 'lucide-react'
import { Bar, BarChart, ResponsiveContainer, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts'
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
  const hourly = w.hourly_today.map((h: any) => ({ ...h, label: new Date(h.time).toLocaleTimeString(loc, { hour: 'numeric' }) }))
  const desc = (code: number) => t(`wx.${wxBucket(code)}`)
  const speech = `${t('wx.feels', { village: w.village })}: ${Math.round(c.temp)}°. ${desc(today.code)}. ${t('weather.rainChance')} ${today.prob}%. ${(w.advice || []).map((a: any) => a[lang]).join('. ')}`
  return (
    <div className="fade-in">
      {w.simulated_rain && <div className="mt-2"><Badge tone="red">{t('wx.simulated')}</Badge></div>}
      {w.stale && <div className="mt-2"><Badge tone="gold">{t('weather.cached')}</Badge></div>}
      <Card className="mt-3">
        <div className="flex justify-between items-start">
          <div>
            <div className="text-[15px] text-muted">{t('wx.feels', { village: w.village })}</div>
            <div className="text-[28px] font-semibold leading-tight">{Math.round(c.temp)}°</div>
            <div className="text-[16px] flex items-center gap-2">{(() => { const I = wxIcon(today.code); return <I size={22} className="text-ink2" /> })()} {desc(today.code)}</div>
          </div>
          <ListenButton text={speech} />
        </div>
        <div className="grid grid-cols-3 gap-2 mt-4 text-center">
          <div className="bg-surface2 rounded-lg p-2"><Umbrella size={20} className="mx-auto text-muted" /><div className="font-semibold">{today.prob}%</div><div className="text-[13px]">{t('weather.rainChance')}</div></div>
          <div className="bg-surface2 rounded-lg p-2"><Wind size={20} className="mx-auto text-muted" /><div className="font-semibold">{Math.round(c.wind)} km/h</div><div className="text-[13px]">{t('weather.wind')}</div></div>
          <div className="bg-surface2 rounded-lg p-2"><Droplets size={20} className="mx-auto text-muted" /><div className="font-semibold">{c.hum}%</div><div className="text-[13px]">{t('weather.humidity')}</div></div>
        </div>
        <div className="text-[13px] text-muted mt-2">{t('weather.updated', { time: new Date(w.fetched_at).toLocaleString(loc, { hour: 'numeric', minute: '2-digit', day: 'numeric', month: 'short' }) })}</div>
      </Card>

      {w.advice?.length > 0 && (<><SectionTitle>{t('weather.farmAlerts')}</SectionTitle>
        <div className="flex flex-col gap-2">{w.advice.map((a: any, i: number) => <Card key={i} tone="gold" onClick={() => nav('/farm')}>{a[lang]}</Card>)}</div></>)}

      <SectionTitle>{t('weather.hourly')}</SectionTitle>
      <Card><div className="h-44"><ResponsiveContainer>
        <BarChart data={hourly} margin={{ left: -24, right: 4 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" interval={3} fontSize={12} /><YAxis domain={[0, 100]} fontSize={12} /><Tooltip />
          <Bar dataKey="prob" name="%" fill="#374151" radius={[4, 4, 0, 0]} />
        </BarChart></ResponsiveContainer></div></Card>

      <SectionTitle>{t('weather.next7')}</SectionTitle>
      <div className="flex flex-col gap-2">
        {w.days.slice(0, 7).map((d: any, i: number) => (
          <Card key={d.date} className="!p-3">
            <div className="flex items-center gap-3">
              <div className="w-20 text-[14px] font-medium">{i === 0 ? t('weather.today') : new Date(d.date + 'T00:00').toLocaleDateString(loc, { weekday: 'short', day: 'numeric' })}</div>
              <div className="text-ink2">{(() => { const I = wxIcon(d.code); return <I size={22} /> })()}</div>
              <div className="flex-1 text-[13px]"><div className="text-[15px]">{desc(d.code)}</div>
                <div className="flex gap-3 text-muted"><span className="inline-flex items-center gap-0.5"><Umbrella size={14} />{d.prob}%</span><span>{d.mm} mm</span><span className="inline-flex items-center gap-0.5"><Wind size={14} />{Math.round(d.wind)} km/h</span></div></div>
              <div className="text-right"><Thermometer size={14} className="inline" /> <b>{Math.round(d.tmax)}°</b> <span className="text-muted">{Math.round(d.tmin)}°</span></div>
            </div>
          </Card>))}
      </div>
      <div className="mt-3"><SourceLink url={w.source_url} label="Open-Meteo" /></div>
    </div>
  )
}
