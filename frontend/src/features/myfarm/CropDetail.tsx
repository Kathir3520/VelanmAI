import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Trash2, Info } from 'lucide-react'
import { api } from '../../lib/api'
import { Card, ErrorBox, Loading, SectionTitle, SmallButton, UnverifiedBadge, SourceLink } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'
import { DayPlanner } from './DayPlanner'
import { useSchedule, useRefreshFarm } from './hooks'

/** One crop = a simple day planner (Round 3): small status line, date strip, that day's task cards. */
export function CropDetail() {
  const { id } = useParams()
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const nav = useNavigate()
  const refresh = useRefreshFarm()
  const q = useSchedule(id!)
  const [confirmDel, setConfirmDel] = useState(false)
  if (q.isLoading) return <Loading />
  if (q.isError) return <ErrorBox onRetry={() => q.refetch()} />
  const c = q.data
  const stage = ta ? c.stage_ta : c.stage_en
  const remove = async () => {
    if (!confirmDel) { setConfirmDel(true); setTimeout(() => setConfirmDel(false), 4000); return }
    await api(`/farm/crops/${id}`, { method: 'DELETE' }); refresh(); nav('/farm')
  }
  const speech = `${ta ? c.name_ta : c.name_en}. ${t('plan.dayOf', { n: c.day, total: c.duration })}${stage ? `, ${stage}` : ''}. ${t('farm.daysToHarvest', { n: c.days_to_harvest })}.`

  return (
    <div>
      <button onClick={() => nav('/farm')} className="min-h-11 -ml-1 flex items-center gap-1 text-[15px] text-ink2"><ArrowLeft size={20} strokeWidth={1.75} /> {t('farm3.backToFarm')}</button>
      <div className="flex items-center gap-2 mb-2">
        <div className="flex-1 min-w-0 text-[14px] text-ink2 leading-snug">
          <span className="font-semibold text-ink">{ta ? c.name_ta : c.name_en}</span>{stage ? ` · ${stage}` : ''} · {t('plan.dayOf', { n: c.day, total: c.duration })}
        </div>
        <ListenButton iconOnly text={speech} />
      </div>

      {!c.has_plan ? (<>
        <Card><div className="flex gap-2 text-[14px] text-ink2"><Info size={18} strokeWidth={1.75} className="shrink-0 mt-0.5 text-muted" />{t('farm3.basicNote')}</div></Card>
        {c.facts && <Facts f={c.facts} />}
      </>) : <DayPlanner c={c} />}

      <div className="mt-8 mb-2"><SmallButton variant="ghost" className="!text-danger" icon={<Trash2 />} onClick={remove}>{confirmDel ? t('farm3.deleteConfirm') : t('farm2.deleteCrop')}</SmallButton></div>
    </div>
  )
}

/** Horizontal stage bar from crop_stages.csv; the current stage is highlighted. */
export function StageTimeline({ stages, ta }: { stages: any[]; ta: boolean }) {
  const { t } = useTranslation()
  if (!stages?.length) return <div className="text-[14px] text-muted">{t('app.dataNotLoaded')}</div>
  const total = Math.max(...stages.map((s) => s.to_day)) || 1
  const cur = stages.find((s) => s.current)
  return (
    <Card className="!p-3">
      <div className="flex h-2 rounded-full overflow-hidden gap-0.5" aria-hidden>
        {stages.map((s) => (
          <div key={s.stage_id} style={{ flexGrow: Math.max(1, s.to_day - s.from_day + 1) }}
            className={s.current ? 'bg-primary' : s.done ? 'bg-primary/40' : 'bg-line'} />))}
      </div>
      <ol className="mt-3 flex flex-col gap-1.5">
        {stages.map((s) => (
          <li key={s.stage_id} className={`flex justify-between gap-2 text-[14px] ${s.current ? 'font-semibold text-primary' : s.done ? 'text-muted' : 'text-ink2'}`}>
            <span>{ta ? s.stage_ta : s.stage_en}{s.estimated && <span className="text-[12px] font-normal text-muted"> · {t('farm3.estimated')}</span>}</span>
            <span className="text-[13px] font-normal text-muted shrink-0">{t('farm3.dayN', { n: `${s.from_day}–${s.to_day}` })}</span>
          </li>))}
      </ol>
      {cur == null && <div className="text-[12px] text-muted mt-2">{t('farm3.dayN', { n: `0–${total}` })}</div>}
    </Card>
  )
}

function Facts({ f }: { f: any }) {
  const { t } = useTranslation()
  const rows: [string, string | null][] = [
    [t('farm3.factVariety'), f.variety],
    [t('farm3.factDuration'), f.duration_days ? t('farm3.factDays', { n: f.duration_days }) : null],
    [t('farm3.factSeed'), f.seed_rate_kg_per_acre ? t('farm3.factSeedVal', { n: f.seed_rate_kg_per_acre }) : null],
    [t('farm3.factNpk'), f.npk_n_kg_per_ha != null ? t('farm3.factNpkVal', { n: f.npk_n_kg_per_ha, p: f.npk_p_kg_per_ha, k: f.npk_k_kg_per_ha }) : null],
    [t('farm3.factWater'), f.water_need ? t(`farm3.water.${f.water_need}`) : null],
    [t('farm3.factSeason'), (f.sowing_months || []).join(', ') || null],
    [t('farm3.factOrganic'), f.organic_inputs],
    [t('farm3.factNotes'), f.notes],
  ]
  return (<>
    <SectionTitle>{t('farm3.facts')}</SectionTitle>
    <Card className="!p-3">
      <dl className="flex flex-col divide-y divide-line">
        {rows.filter(([, v]) => v).map(([k, v]) => (
          <div key={k} className="py-2 grid grid-cols-[110px_1fr] gap-2 text-[14px]"><dt className="text-muted">{k}</dt><dd className="text-ink">{v}</dd></div>))}
      </dl>
      <div className="mt-2 flex gap-2 flex-wrap items-center"><SourceLink url={f.source_url} /><UnverifiedBadge verified={f.verified} sample={f.sample} /></div>
    </Card>
  </>)
}
