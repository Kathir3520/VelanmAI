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
      {w.simulated_rain && <div className="mt-2"><Badge tone="red">🌧️ {t('wx.simulated')}</Badge></div>}
      {w.stale && <div className="mt-2"><Badge tone="gold">{t('weather.cached')}</Badge></div>}
      <Card className="mt-3 bg-gradient-to-br from-[#E3F2FD] to-white">
        <div className="flex justify-between items-start">
          <div>
            <div className="text-base text-muted">{t('wx.feels', { village: w.village })}</div>
            <div className="text-6xl font-bold">{Math.round(c.temp)}°</div>
            <div className="text-xl">{wxIcon(today.code)} {desc(today.code)}</div>
          </div>
          <ListenButton text={speech} />
        </div>
        <div className="grid grid-cols-3 gap-2 mt-4 text-center">
          <div className="bg-white rounded-xl p-2"><Umbrella className="mx-auto text-[#1565C0]" /><div className="font-bold">{today.prob}%</div><div className="text-sm">{t('weather.rainChance')}</div></div>
          <div className="bg-white rounded-xl p-2"><Wind className="mx-auto text-warn" /><div className="font-bold">{Math.round(c.wind)} km/h</div><div className="text-sm">{t('weather.wind')}</div></div>
          <div className="bg-white rounded-xl p-2"><Droplets className="mx-auto text-primary" /><div className="font-bold">{c.hum}%</div><div className="text-sm">{t('weather.humidity')}</div></div>
        </div>
        <div className="text-sm text-muted mt-2">{t('weather.updated', { time: new Date(w.fetched_at).toLocaleString(loc, { hour: 'numeric', minute: '2-digit', day: 'numeric', month: 'short' }) })}</div>
      </Card>

      {w.advice?.length > 0 && (<><SectionTitle>{t('weather.farmAlerts')}</SectionTitle>
        <div className="flex flex-col gap-2">{w.advice.map((a: any, i: number) => <Card key={i} tone="gold" onClick={() => nav('/farm')}>{a[lang]}</Card>)}</div></>)}

      <SectionTitle>{t('weather.hourly')}</SectionTitle>
      <Card><div className="h-44"><ResponsiveContainer>
        <BarChart data={hourly} margin={{ left: -24, right: 4 }}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" interval={3} fontSize={12} /><YAxis domain={[0, 100]} fontSize={12} /><Tooltip />
          <Bar dataKey="prob" name="%" fill="#1565C0" radius={[4, 4, 0, 0]} />
        </BarChart></ResponsiveContainer></div></Card>

      <SectionTitle>{t('weather.next7')}</SectionTitle>
      <div className="flex flex-col gap-2">
        {w.days.slice(0, 7).map((d: any, i: number) => (
          <Card key={d.date} className="!p-3">
            <div className="flex items-center gap-3">
              <div className="w-20 font-semibold">{i === 0 ? t('weather.today') : new Date(d.date + 'T00:00').toLocaleDateString(loc, { weekday: 'short', day: 'numeric' })}</div>
              <div className="text-3xl">{wxIcon(d.code)}</div>
              <div className="flex-1 text-sm"><div className="text-base">{desc(d.code)}</div>
                <div className="flex gap-3 text-muted"><span>☔ {d.prob}%</span><span>{d.mm} mm</span><span>💨 {Math.round(d.wind)}</span></div></div>
              <div className="text-right"><Thermometer size={14} className="inline" /> <b>{Math.round(d.tmax)}°</b> <span className="text-muted">{Math.round(d.tmin)}°</span></div>
            </div>
          </Card>))}
      </div>
      <div className="mt-3"><SourceLink url={w.source_url} label="Open-Meteo" /></div>
    </div>
  )
}
