import { useTranslation } from 'react-i18next'
import { CheckCircle2, AlertTriangle, XCircle, Info } from 'lucide-react'
import { Card, UnverifiedBadge, SourceLink, SampleBadge } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'

const ICON: Record<string, any> = { ok: <CheckCircle2 className="text-ok" />, warn: <AlertTriangle className="text-warn" />, fail: <XCircle className="text-danger" />, info: <Info className="text-primary" />, unknown: <Info className="text-muted" /> }

export function useCheckText() {
  const { t } = useTranslation()
  return (c: any) => {
    const months = (t('months', { returnObjects: true }) as string[])
    const vars: any = { value: c.value, limit: c.limit }
    if (c.range) { vars.min = c.range[0]; vars.max = c.range[1] }
    if (c.months) vars.months = c.months.map((m: number) => months[m - 1]).join(', ')
    if (c.check === 'npk' && c.value) for (const k of ['N', 'P', 'K']) vars[k] = t(`rating.${c.value[k]}`)
    return String(t(`suit.${c.reason}_${c.result}`, vars))
  }
}

export function SuitabilityCard({ s }: { s: any }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const text = useCheckText()
  const tone = s.colour === 'green' ? 'green' : s.colour === 'yellow' ? 'yellow' : 'red'
  const title = t(`farm.suit_${s.colour}`)
  const speech = [title, ...s.checks.map(text), ...s.fixes.map((f: string) => t(`suit.fix_${f}`))].join('. ')
  return (
    <Card tone={tone}>
      <div className="flex justify-between gap-2 items-start">
        <div>
          <div className="text-base text-muted">{t('farm.suitability')}</div>
          <div className="text-2xl font-bold">{s.colour === 'green' ? '🟢' : s.colour === 'yellow' ? '🟡' : '🔴'} {title}</div>
          <div className="text-base">{ta ? s.crop.name_ta : s.crop.name_en} · {s.crop.variety}</div>
        </div>
        <ListenButton text={speech} />
      </div>
      <ul className="mt-3 flex flex-col gap-2">
        {s.checks.map((c: any) => (
          <li key={c.check} className="flex gap-2 items-start bg-white/70 rounded-xl p-2">
            <span className="shrink-0 mt-0.5">{ICON[c.result]}</span>
            <div><div className="text-sm text-muted">{t(`suit.check_${c.check}`)}</div><div>{text(c)}</div></div>
          </li>
        ))}
      </ul>
      {s.fixes.length > 0 && (<div className="mt-3"><div className="font-bold">{t('farm.fixes')}</div>
        <ul className="list-disc pl-6">{s.fixes.map((f: string) => <li key={f}>{t(`suit.fix_${f}`)}</li>)}</ul></div>)}
      {s.alternatives?.length > 0 && (<div className="mt-3"><div className="font-bold">{t('farm.alternatives')}</div>
        <div className="flex flex-wrap gap-2 mt-1">{s.alternatives.map((a: any) => <span key={a.crop_id} className="bg-white rounded-full px-3 py-1 border">{ta ? a.name_ta : a.name_en} {a.colour === 'green' ? '🟢' : '🟡'}</span>)}</div></div>)}
      <div className="mt-3 text-sm text-muted">ⓘ {t('farm.suitNote')}</div>
      <div className="flex gap-2 mt-1 flex-wrap items-center">{s.soil_meta?.sample && <SampleBadge />}<UnverifiedBadge verified={s.soil_meta?.verified} /><SourceLink url={s.soil_meta?.source_url} /></div>
    </Card>
  )
}
