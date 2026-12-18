import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Search, Check, Sprout, CalendarDays, X } from 'lucide-react'
import { api } from '../../lib/api'
import { BigButton, ChoiceGrid, ErrorBox, Loading, PageTitle, StepProgress, Badge, SampleBadge } from '../../components/ui'
import { MicButton } from '../../components/MicButton'
import { useOptions, useProfile, useRefreshFarm } from './hooks'
import { CropPhoto } from './CropPhoto'
import { PlacePicker, type Place } from './PlacePicker'

type Crop = { crop_id: string; name_en: string; name_ta: string; variety: string; support_level: 'full' | 'basic'; photo?: string | null; nursery_days: number }
type Step = 'crop' | 'where' | 'land' | 'planted' | 'sow' | 'when'
const iso = (d: Date) => d.toISOString().slice(0, 10)

function useDebounced<T>(v: T, ms = 150) {
  const [d, setD] = useState(v)
  useEffect(() => { const h = setTimeout(() => setD(v), ms); return () => clearTimeout(h) }, [v, ms])
  return d
}

/** Add crop: one question per screen, back button on each. Crop → place (District → Block → Village, pre-filled) → acres → sown? → date. */
export function AddCropFlow() {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const nav = useNavigate()
  const refresh = useRefreshFarm()
  const prof = useProfile()
  const opts = useOptions()

  const [step, setStep] = useState<Step>('crop')
  const [crop, setCrop] = useState<Crop | null>(null)
  const [place, setPlace] = useState<Place>({ district: null, block: null, village: null })
  const saved = prof.data?.profile
  useEffect(() => {  // pre-fill the saved farm place (asked again so it can be changed)
    if (!saved?.village || !opts.data) return
    const v = opts.data.districts.find((d: any) => d.district === saved.district)?.villages.find((x: any) => x.village === saved.village)
    setPlace((p) => p.village ? p : { district: saved.district, block: v?.block || null, village: saved.village })
  }, [saved?.district, saved?.village, opts.data])
  const [amount, setAmount] = useState('1')
  const [unit, setUnit] = useState<'acres' | 'cents'>('acres')
  const [planted, setPlanted] = useState<boolean | null>(null)
  const [sowDate, setSowDate] = useState(iso(new Date()))
  const [kind, setKind] = useState<'sown' | 'transplanted'>('transplanted')
  const [mode, setMode] = useState<'date' | 'days' | 'stage'>('days')
  const [daysAgo, setDaysAgo] = useState(30)
  const [plantDate, setPlantDate] = useState('')
  const [stage, setStage] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState(false)

  const steps: Step[] = useMemo(() => ['crop', 'where', 'land', 'planted', planted === false ? 'sow' : 'when'], [planted])
  const idx = steps.indexOf(step)
  const acres = unit === 'cents' ? Math.round((parseFloat(amount) || 0)) / 100 : parseFloat(amount) || 0
  const nursery = !!crop && crop.nursery_days > 0 && crop.support_level === 'full'

  if (prof.isLoading || opts.isLoading) return <Loading />
  if (prof.isError || opts.isError) return <ErrorBox onRetry={() => { prof.refetch(); opts.refetch() }} />

  const go = (d: number) => {
    const n = idx + d
    if (n < 0) return nav('/farm')
    setStep(steps[Math.min(n, steps.length - 1)])
  }
  const canNext = step === 'crop' ? !!crop : step === 'where' ? !!place.village : step === 'land' ? acres > 0 && acres <= 1000
    : step === 'planted' ? planted !== null : step === 'when' ? (mode === 'stage' ? !!stage : mode === 'date' ? !!plantDate : true) : !!sowDate

  const finish = async () => {
    if (!crop) return
    setSaving(true); setErr(false)
    try {
      if (saved?.village !== place.village || saved?.district !== place.district)
        await api('/profile', { method: 'POST', json: { language: i18n.language, district: place.district, village: place.village } })
      const body: any = { crop_id: crop.crop_id, acres, planted: !!planted }
      if (!planted) body.sowing_date = sowDate
      else {
        body.date_kind = nursery ? kind : 'sown'
        if (mode === 'stage') { body.stage_id = stage; body.date_kind = 'sown' }
        else if (mode === 'date') body.sowing_date = plantDate
        else body.days_ago = daysAgo
      }
      const r = await api<{ id: number }>('/farm/crops', { method: 'POST', json: body })
      refresh()
      nav(planted ? `/farm/crop/${r.id}` : `/farm/crop/${r.id}/plan`, { replace: true })
    } catch { setErr(true) } finally { setSaving(false) }
  }
  const last = idx === steps.length - 1

  return (
    <div className="pt-1">
      <button onClick={() => go(-1)} className="min-h-11 -ml-1 flex items-center gap-1 text-[15px] text-ink2"><ArrowLeft size={20} strokeWidth={1.75} /> {t('app.back')}</button>
      <StepProgress n={idx + 1} total={steps.length} />

      {step === 'crop' && <CropSearch picked={crop} onPick={(c) => { setCrop(c); setStep(steps[1]) }} ta={ta} />}

      {step === 'where' && (<>
        <PageTitle>{t('farm3.where')}</PageTitle>
        {opts.data.sample && <div className="mb-2"><SampleBadge /></div>}
        <PlacePicker districts={opts.data.districts} value={place} onChange={(p) => { setPlace(p); if (p.village) setTimeout(() => setStep('land'), 250) }} />
      </>)}

      {step === 'land' && (<>
        <PageTitle>{t('farm3.howMuch')}</PageTitle>
        <div className="flex rounded-lg border border-line bg-white p-1 mb-3" role="tablist">
          {(['acres', 'cents'] as const).map((u) => (
            <button key={u} role="tab" aria-selected={unit === u} onClick={() => setUnit(u)}
              className={`flex-1 min-h-10 rounded-md text-[14px] font-medium ${unit === u ? 'bg-primary-light text-primary' : 'text-muted'}`}>{t(u === 'acres' ? 'farm3.unitAcres' : 'farm3.unitCents')}</button>))}
        </div>
        <input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value.replace(/[^0-9.]/g, ''))} aria-label={t('farm3.howMuch')}
          className="w-full min-h-12 rounded-lg border border-line bg-white px-3 text-[22px] font-semibold text-ink" />
        <div className="flex flex-wrap gap-2 mt-3">
          {(unit === 'acres' ? [0.5, 1, 2, 3, 5] : [25, 50, 75]).map((n) => (
            <button key={n} onClick={() => setAmount(String(n))} className={`min-h-11 min-w-12 px-3 rounded-lg border text-[15px] ${amount === String(n) ? 'border-primary bg-primary-light text-primary' : 'border-line bg-white'}`}>{n}</button>))}
        </div>
        <div className="text-[13px] text-muted mt-3">{unit === 'cents' ? `${t('farm3.centsNote')} · ${t('farm3.equalsAcres', { n: acres })}` : t('farm3.centsNote')}</div>
      </>)}

      {step === 'planted' && (<>
        <PageTitle>{t('farm3.planted')}</PageTitle>
        <div className="flex flex-col gap-3">
          <BigChoice on={planted === false} title={t('farm3.notYet')} sub={t('farm3.notYetSub')} onClick={() => { setPlanted(false) }} />
          <BigChoice on={planted === true} title={t('farm3.yesPlanted')} sub={t('farm3.yesSub')} onClick={() => { setPlanted(true) }} />
        </div>
      </>)}

      {step === 'sow' && (<>
        <PageTitle>{t('farm3.sowDate')}</PageTitle>
        <DateBox value={sowDate} min={iso(new Date())} onChange={setSowDate} label={t('farm3.sowDate')} />
      </>)}

      {step === 'when' && crop && (<>
        <PageTitle>{t('farm3.whenPlanted')}</PageTitle>
        {nursery && mode !== 'stage' && (
          <ChoiceGrid cols={2} value={kind} onPick={setKind} options={[{ value: 'transplanted', label: t('farm3.kindTransplanted') }, { value: 'sown', label: t('farm3.kindSown') }]} />)}
        <div className="flex rounded-lg border border-line bg-white p-1 my-3" role="tablist">
          {(['days', 'date', 'stage'] as const).map((m) => (
            <button key={m} role="tab" aria-selected={mode === m} onClick={() => setMode(m)}
              className={`flex-1 min-h-10 rounded-md text-[14px] font-medium ${mode === m ? 'bg-primary-light text-primary' : 'text-muted'}`}>{t(`farm3.mode${m[0].toUpperCase()}${m.slice(1)}`)}</button>))}
        </div>
        {mode === 'days' && (<>
          <input inputMode="numeric" value={daysAgo} onChange={(e) => setDaysAgo(Math.min(400, parseInt(e.target.value.replace(/\D/g, '') || '0')))} aria-label={t('farm3.modeDays')}
            className="w-full min-h-12 rounded-lg border border-line bg-white px-3 text-[22px] font-semibold" />
          <div className="flex flex-wrap gap-2 mt-3">{[10, 20, 30, 45, 60, 90].map((n) => (
            <button key={n} onClick={() => setDaysAgo(n)} className={`min-h-11 px-3 rounded-lg border text-[14px] ${daysAgo === n ? 'border-primary bg-primary-light text-primary' : 'border-line bg-white'}`}>{t('farm3.daysAgoN', { n })}</button>))}</div>
        </>)}
        {mode === 'date' && <DateBox value={plantDate} max={iso(new Date())} onChange={setPlantDate} label={t('farm3.whenPlanted')} />}
        {mode === 'stage' && <StagePicker cropId={crop.crop_id} value={stage} onPick={setStage} ta={ta} />}
      </>)}

      <div className="flex justify-center my-4">
        {step === 'land' && <MicButton onText={(r) => { const n = parseFloat((r.text.match(/\d+(\.\d+)?/) || [''])[0]); if (n > 0) setAmount(String(n)) }} />}
      </div>
      {err && <ErrorBox />}
      {step !== 'crop' && (
        <div className="sticky bottom-[72px] bg-bg pt-2 pb-1">
          <BigButton disabled={!canNext || saving} icon={last ? <Check /> : undefined} onClick={() => (last ? finish() : go(1))}>
            {last ? (saving ? t('farm3.saving') : t('farm3.save')) : t('app.next')}</BigButton>
        </div>)}
    </div>
  )
}

function BigChoice({ on, title, sub, onClick }: { on: boolean; title: string; sub: string; onClick: () => void }) {
  return (
    <button onClick={onClick} className={`text-left rounded-xl border p-4 min-h-16 ${on ? 'border-primary bg-primary-light' : 'border-line bg-white'}`}>
      <div className={`text-[16px] font-semibold ${on ? 'text-primary' : 'text-ink'}`}>{title}</div>
      <div className="text-[13px] text-muted mt-0.5">{sub}</div>
    </button>
  )
}

function DateBox({ value, onChange, min, max, label }: { value: string; onChange: (v: string) => void; min?: string; max?: string; label: string }) {
  return (
    <label className="flex items-center gap-2 rounded-lg border border-line bg-white px-3 min-h-12">
      <CalendarDays size={20} strokeWidth={1.75} className="text-muted" />
      <input type="date" value={value} min={min} max={max} aria-label={label} onChange={(e) => onChange(e.target.value)} className="flex-1 min-h-11 text-[16px] bg-transparent" />
    </label>
  )
}

function StagePicker({ cropId, value, onPick, ta }: { cropId: string; value: string | null; onPick: (v: string) => void; ta: boolean }) {
  const { t } = useTranslation()
  const q = useQuery({ queryKey: ['stages', cropId], queryFn: () => api(`/farm/stages/${cropId}`) })
  if (q.isLoading) return <Loading />
  if (q.isError) return <ErrorBox onRetry={() => q.refetch()} />
  return (
    <div className="flex flex-col gap-2">
      {q.data.stages.map((s: any) => (
        <button key={s.stage_id} onClick={() => onPick(s.stage_id)}
          className={`text-left rounded-lg border px-3 py-2.5 min-h-12 flex justify-between gap-2 ${value === s.stage_id ? 'border-primary bg-primary-light' : 'border-line bg-white'}`}>
          <span className="text-[15px] font-medium">{ta ? s.stage_ta : s.stage_en}</span>
          <span className="text-[13px] text-muted shrink-0">{t('farm3.dayN', { n: `${s.from_day}–${s.to_day}` })}</span>
        </button>))}
    </div>
  )
}

/** Step 1: search box with live suggestions (Tamil, English, Tanglish) + best-for-your-land row + all crops A–Z. */
function CropSearch({ picked, onPick, ta }: { picked: Crop | null; onPick: (c: Crop) => void; ta: boolean }) {
  const { t } = useTranslation()
  const [q, setQ] = useState('')
  const dq = useDebounced(q)
  const base = useQuery({ queryKey: ['crop-search', ''], queryFn: () => api('/farm/crop-search') })
  const hits = useQuery({ queryKey: ['crop-search', dq], queryFn: () => api(`/farm/crop-search?q=${encodeURIComponent(dq)}`), enabled: !!dq.trim() })
  const Row = ({ c }: { c: Crop }) => (
    <button onClick={() => onPick(c)} className={`w-full text-left flex items-center gap-3 px-3 py-2 min-h-14 border-b border-line last:border-0 ${picked?.crop_id === c.crop_id ? 'bg-primary-light' : 'bg-white'}`}>
      <CropPhoto src={c.photo} alt={c.name_en} size={44} />
      <div className="min-w-0 flex-1">
        <div className="text-[15px] font-medium text-ink">{c.name_ta}</div>
        <div className="text-[13px] text-muted">{c.name_en}</div>
      </div>
      {c.support_level === 'basic' && <Badge>{t('farm3.basicPlan')}</Badge>}
    </button>
  )
  return (<>
    <PageTitle>{t('farm3.whichCrop')}</PageTitle>
    <div className="flex items-center gap-2 rounded-lg border border-line bg-white px-3 min-h-12 focus-within:border-primary">
      <Search size={20} strokeWidth={1.75} className="text-muted shrink-0" />
      <input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('farm3.searchPh')} aria-label={t('farm3.searchPh')}
        className="flex-1 min-h-11 text-[16px] bg-transparent outline-none" />
      {q && <button onClick={() => setQ('')} aria-label={t('app.close')} className="min-h-11 min-w-11 flex items-center justify-center text-muted"><X size={18} /></button>}
      <MicButton compact onText={(r) => setQ(r.text.trim())} />
    </div>
    {q.trim() ? (
      <div className="mt-3 rounded-xl border border-line overflow-hidden bg-white">
        {hits.isLoading ? <Loading /> : (hits.data?.items || []).length ? hits.data.items.map((c: Crop) => <Row key={c.crop_id} c={c} />)
          : <div className="p-4 text-[15px] text-muted">{t('farm3.noMatch')}</div>}
      </div>
    ) : base.isLoading ? <Loading /> : base.isError ? <ErrorBox onRetry={() => base.refetch()} /> : (<>
      {base.data.best?.length > 0 && (<>
        <div className="flex items-center gap-2 mt-4 mb-2"><Sprout size={18} strokeWidth={1.75} className="text-primary" /><span className="text-[13px] font-medium text-ink2">{t('farm3.bestNow')}</span>{base.data.soil_sample && <SampleBadge />}</div>
        <div className="flex gap-2 overflow-x-auto pb-1 -mx-4 px-4">
          {base.data.best.map((c: Crop) => (
            <button key={c.crop_id} onClick={() => onPick(c)} className="shrink-0 w-28 rounded-xl border border-line bg-white p-2 text-left">
              <CropPhoto src={c.photo} alt={c.name_en} size={92} />
              <div className="text-[14px] font-medium mt-1.5 leading-snug flex items-start gap-1.5">
                <span aria-hidden className={`mt-[7px] shrink-0 w-2 h-2 rounded-full ${(c as any).colour === 'green' ? 'bg-primary' : 'bg-gold'}`} />{ta ? c.name_ta : c.name_en}</div>
            </button>))}
        </div>
      </>)}
      <div className="text-[13px] font-medium text-ink2 mt-4 mb-2">{t('farm3.allCrops')}</div>
      <div className="rounded-xl border border-line overflow-hidden bg-white">{base.data.all.map((c: Crop) => <Row key={c.crop_id} c={c} />)}</div>
    </>)}
  </>)
}
