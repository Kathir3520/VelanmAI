import { useTranslation } from 'react-i18next'
import { CheckCircle2, AlertTriangle, XCircle, Info, Wrench } from 'lucide-react'
import { Card, UnverifiedBadge, SourceLink } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'

/** Status chip: colour + word (never colour alone). */
const CHIP: Record<string, { key: string; cls: string; icon: any }> = {
  ok: { key: 'ui4.good', cls: 'bg-primary-light text-primary', icon: CheckCircle2 },
  warn: { key: 'ui4.attention', cls: 'bg-gold-light text-warn-ink', icon: AlertTriangle },
  fail: { key: 'ui4.unsuitable', cls: 'bg-danger-light text-danger', icon: XCircle },
  info: { key: 'ui4.noData', cls: 'bg-surface2 text-muted', icon: Info },
  unknown: { key: 'ui4.noData', cls: 'bg-surface2 text-muted', icon: Info },
  info_data: { key: 'alert.level_green', cls: 'bg-surface2 text-ink2', icon: Info },  // info row that has values (soil nutrients)
}
export function StatusChip({ result }: { result: string }) {
  const { t } = useTranslation()
  const c = CHIP[result] || CHIP.unknown
  const Icon = c.icon
  return <span className={`inline-flex items-center gap-1 shrink-0 text-[12px] font-semibold px-2 py-0.5 rounded-full whitespace-nowrap ${c.cls}`}><Icon size={14} strokeWidth={2} />{t(c.key)}</span>
}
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
        <div className="min-w-0 flex-1">
          <div className="text-[15px] text-muted">{t('farm.suitability')}</div>
          <div className="text-[18px] font-semibold"><span aria-hidden className={`inline-block w-2.5 h-2.5 rounded-full mr-2 align-middle ${s.colour === 'green' ? 'bg-primary' : s.colour === 'yellow' ? 'bg-gold' : 'bg-danger'}`} />{title}</div>
          <div className="text-[15px]">{ta ? s.crop.name_ta : s.crop.name_en} · {s.crop.variety}</div>
        </div>
        <ListenButton text={speech} />
      </div>
      <ul className="mt-3 flex flex-col gap-2">
        {s.checks.map((c: any) => {
          const val = (c.check === 'ph' || c.check === 'ec') && typeof c.value === 'number' ? String(c.value)
            : c.check === 'soil' && typeof c.value === 'string' ? String(t(`suit.texture.${c.value}`, { defaultValue: c.value.replace(/_/g, ' ') })) : null
          const meta = [val != null && t('ui4.yourValue', { v: val }),
            Array.isArray(c.range) && t('ui4.range', { min: c.range[0], max: c.range[1] }),
            c.limit != null && t('ui4.limit', { n: c.limit })].filter(Boolean)
          return (
            <li key={c.check} className="bg-surface2 rounded-lg px-3 py-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[13px] font-medium text-ink2">{t(`suit.check_${c.check}`)}</span>
                <StatusChip result={c.result === 'info' && c.value ? 'info_data' : c.result} />
              </div>
              <div className="text-[14px] text-ink leading-snug mt-0.5">{text(c)}</div>
              {meta.length > 0 && <div className="text-[12px] text-muted mt-0.5">{meta.join(' · ')}</div>}
            </li>)
        })}
      </ul>
      {s.fixes.length > 0 && (
        <div className="mt-3 rounded-lg border border-gold/50 bg-gold-light px-3 py-2">
          <div className="text-[14px] font-semibold text-warn-ink flex items-center gap-1.5"><Wrench size={16} strokeWidth={1.75} />{t('ui4.whatToDo')}</div>
          <ul className="mt-1 flex flex-col gap-1">{s.fixes.slice(0, 2).map((f: string) => <li key={f} className="text-[14px] text-ink leading-snug">• {t(`suit.fix_${f}`)}</li>)}</ul>
        </div>)}
      {s.alternatives?.length > 0 && (<div className="mt-3"><div className="font-semibold">{t('farm.alternatives')}</div>
        <div className="flex flex-wrap gap-2 mt-1">{s.alternatives.map((a: any) => <span key={a.crop_id} className="bg-white rounded-lg px-3 py-1 border border-line inline-flex items-center gap-1.5 text-[14px]"><span aria-hidden className={`w-2 h-2 rounded-full ${a.colour === 'green' ? 'bg-primary' : 'bg-gold'}`} />{ta ? a.name_ta : a.name_en}</span>)}</div></div>)}
      <div className="mt-3 pt-2 border-t border-line text-[12px] text-muted leading-snug">ⓘ {t('farm.suitNote')}</div>
      <div className="flex gap-2 mt-1 flex-wrap items-center [&_a]:text-[12px]"><UnverifiedBadge verified={s.soil_meta?.verified} /><SourceLink url={s.soil_meta?.source_url} /></div>
    </Card>
  )
}
