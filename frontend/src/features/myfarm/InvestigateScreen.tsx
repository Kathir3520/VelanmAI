import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Mic } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Line, ComposedChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../../lib/api'
import { BigButton, Card, ErrorBox, Loading, SectionTitle, SourceLink, UnverifiedBadge } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'

export function InvestigateScreen() {
  const { id } = useParams()
  const { t, i18n } = useTranslation()
  const lang = i18n.language
  const nav = useNavigate()
  const q = useQuery({ queryKey: ['investigate', id], queryFn: () => api(`/alerts/${id}/investigate`) })
  if (q.isLoading) return <Loading />
  if (q.isError) return <ErrorBox onRetry={() => q.refetch()} />
  const a = q.data, d = a.data
  const hrs = a.hours.map((h: any) => ({ ...h, label: new Date(h.time).toLocaleTimeString(lang === 'ta' ? 'ta-IN' : 'en-IN', { hour: 'numeric' }) }))
  const why: string[] = []
  if (d.max_prob != null) why.push(t('alert.rainChance', { n: d.max_prob }))
  if (d.rain_mm) why.push(t('alert.rainMm', { n: d.rain_mm }))
  if (d.max_wind != null) why.push(t('alert.wind', { n: d.max_wind }))
  if (d.first_rain) why.push(t('alert.firstRain', { time: new Date(d.first_rain).toLocaleString(lang === 'ta' ? 'ta-IN' : 'en-IN', { weekday: 'short', hour: 'numeric' }) }))
  const ruleTxt = a.rule ? Object.entries(a.rule).map(([k, v]) => t(`alert.rule_${k}`, { n: v })).join(', ') : null
  return (
    <div className="fade-in">
      <button onClick={() => nav(-1)} className="min-h-12 flex items-center gap-1 text-primary font-semibold"><ArrowLeft size={20} /> {t('app.back')}</button>
      <Card tone={a.level}>
        <div className="flex justify-between gap-2"><div className="text-[16px]">{a.text?.[lang]}</div>
          <ListenButton text={a.text?.[lang]} urls={lang === 'ta' ? a.audio_ta : a.audio_en} /></div>
        {d.next_date && <div className="mt-2 font-semibold">{t('alert.nextDate', { date: new Date(d.next_date + 'T00:00').toLocaleDateString(lang === 'ta' ? 'ta-IN' : 'en-IN', { weekday: 'long', day: 'numeric', month: 'long' }) })}</div>}
      </Card>
      {why.length > 0 && (<><SectionTitle>{t('farm.investigate')}</SectionTitle>
        <Card><ul className="list-disc pl-5">{why.map((w) => <li key={w}>{w}</li>)}</ul>
          {ruleTxt && <div className="mt-2 text-[15px] text-muted">{t('alert.ruleTitle')}: {ruleTxt}</div>}</Card></>)}
      {hrs.length > 0 && (<><SectionTitle>{t('alert.next48')}</SectionTitle>
        <Card>
          <div className="h-56"><ResponsiveContainer>
            <ComposedChart data={hrs} margin={{ left: -20, right: 4 }}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="label" interval={5} fontSize={12} />
              <YAxis yAxisId="p" domain={[0, 100]} fontSize={12} />
              <YAxis yAxisId="w" orientation="right" fontSize={12} hide />
              <Tooltip />
              <Bar yAxisId="p" dataKey="prob" name={t('weather.rainChance') + ' %'} fill="#1565C0" />
              <Line yAxisId="w" dataKey="wind" name={t('weather.wind') + ' km/h'} stroke="#EF6C00" dot={false} />
            </ComposedChart>
          </ResponsiveContainer></div>
          <div className="text-[13px] text-muted">{t('weather.rainChance')} % · {t('weather.wind')} km/h</div>
        </Card></>)}
      {d.advice?.[lang] && (<><SectionTitle>{t('farm.whatToDo')}</SectionTitle><Card tone="green">{d.advice[lang]}</Card></>)}
      <div className="mt-3 flex gap-2 flex-wrap items-center"><UnverifiedBadge verified={d.verified} /><SourceLink url={d.source_url} /><SourceLink url="https://open-meteo.com" label="Open-Meteo" /></div>
      <div className="mt-5"><BigButton icon={<Mic />} onClick={() => nav(`/ask?alert=${id}`)}>{t('farm.askAbout')}</BigButton></div>
    </div>
  )
}
