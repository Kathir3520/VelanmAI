import { useTranslation } from 'react-i18next'
import { FlaskConical, Clock, AlertTriangle, Leaf, Ruler, Ban } from 'lucide-react'
import { Card, SourceLink, UnverifiedBadge } from './ui'
import { ListenButton } from './ListenButton'

export interface Dose {
  chemical: string; chemical_ta?: string; formulation: string; type: string; unit: string; per_tank: number | null; tanks: number | null
  total_product: number | null; tank_l: number; acres: number; waiting_days: number | null; mixing_allowed: boolean; source_url?: string
  verified?: boolean; sample?: boolean; instruction_only?: boolean; notes?: string | null; dose_range_per_ha?: [number, number] | null
}

function unitOf(u: string, t: (k: string) => string) {
  return t(`bot.unit.${u}`)
}

export function doseSpeech(d: Dose, t: (k: string, o?: Record<string, unknown>) => string, lang: string) {
  const chem = lang === 'ta' ? d.chemical_ta || d.chemical : d.chemical
  const u = unitOf(d.unit, t)
  const wait = d.waiting_days ? t('bot.ask.waitLine', { n: d.waiting_days }) : t('bot.ask.waitUnknown')
  if (d.instruction_only) return `${t('dose.speechRelease', { chemical: chem, total: d.total_product ?? '', unit: u, acres: d.acres })}`
  return `${t('dose.speech', { chemical: chem, formulation: d.formulation, per_tank: d.per_tank, unit: u, tank_l: d.tank_l, tanks: d.tanks, total: d.total_product })} ${wait} ${t('bot.ask.measuringCup')}`
}

export function DoseCard({ d }: { d: Dose }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const unit = unitOf(d.unit, t)
  const bio = d.type === 'bio' || d.type === 'bio_release'
  return (
    <Card>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 text-[16px] font-semibold [overflow-wrap:anywhere]">
            {bio ? <Leaf size={20} strokeWidth={1.75} className="text-primary shrink-0" /> : <FlaskConical size={20} strokeWidth={1.75} className="text-ink2 shrink-0" />}
            <span className="min-w-0">{ta ? d.chemical_ta || d.chemical : d.chemical}</span>
          </div>
          <div className="text-[13px] text-muted mt-0.5">{d.formulation}{bio && ` · ${t('dose.bio')}`}</div>
        </div>
        <ListenButton text={doseSpeech(d, t, i18n.language)} compact />
      </div>
      {d.sample && (
        <div className="mt-2 flex gap-2 items-start text-[13px] text-danger"><AlertTriangle size={16} className="shrink-0 mt-0.5" /> {t('farm2.notApprovedWarn')}</div>
      )}
      {d.instruction_only ? (
        <div className="mt-3 rounded-lg border border-line p-3">
          <div className="flex items-center gap-2 text-[13px] font-medium text-muted"><Ban size={16} strokeWidth={1.75} /> {t('dose.notSpray')}</div>
          {d.total_product != null && <div className="mt-1 text-[22px] font-semibold text-ink">{d.total_product} {unit} <span className="text-[13px] font-normal text-muted">{t('dose.forAcres', { acres: d.acres })}</span></div>}
          {d.notes && !ta && <div className="mt-1 text-[13px] text-ink2">{d.notes}</div>}
        </div>
      ) : (
        <div className="grid grid-cols-3 gap-2 my-3 text-center">
          <Stat value={`${d.per_tank} ${unit}`} label={`${t('farm.perTank')} (${d.tank_l} L)`} />
          <Stat value={`${d.tanks}`} label={t('farm.tanks')} />
          <Stat value={`${d.total_product} ${unit}`} label={`${t('farm.total')} (${d.acres} ${t('farm2.acresUnit')})`} />
        </div>
      )}
      {d.dose_range_per_ha && (
        <div className="flex gap-2 items-start text-[13px] text-muted mb-1"><Ruler size={16} strokeWidth={1.75} className="shrink-0 mt-0.5" />
          {t('dose.range', { min: d.dose_range_per_ha[0], max: d.dose_range_per_ha[1], unit })}</div>
      )}
      {!d.instruction_only && (
        <>
          <div className="flex gap-2 items-start text-[15px] font-medium text-warn-ink"><Clock size={18} strokeWidth={1.75} className="shrink-0 mt-0.5" />
            {d.waiting_days ? t('farm.waitDays', { n: d.waiting_days }) : t('dose.waitUnknown')}</div>
          <div className="text-[15px] mt-1">{t('farm.measuringCup')}</div>
          {!d.mixing_allowed && <div className="text-[15px]">{t('farm.noMixing')}</div>}
        </>
      )}
      <div className="mt-2 flex gap-2 items-center flex-wrap"><SourceLink url={d.source_url} /><UnverifiedBadge verified={d.verified} sample={d.sample} /></div>
    </Card>
  )
}

function Stat({ value, label }: { value: string; label: string }) {
  return (
    <div className="rounded-lg bg-surface2 p-2">
      <div className="text-[20px] font-semibold text-ink leading-tight">{value}</div>
      <div className="text-[12px] text-muted mt-0.5">{label}</div>
    </div>
  )
}
