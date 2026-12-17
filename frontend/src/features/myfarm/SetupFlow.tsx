import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Check, Minus, Plus } from 'lucide-react'
import { BigButton, ChoiceGrid, Loading, ErrorBox, StepProgress, SampleBadge } from '../../components/ui'
import { MicButton } from '../../components/MicButton'
import { api } from '../../lib/api'
import { matchOption, parseNumber } from '../../lib/voiceMatch'
import { useOptions, useRefreshFarm } from './hooks'

type Water = 'borewell' | 'canal' | 'rain'

export function SetupFlow() {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const nav = useNavigate()
  const refresh = useRefreshFarm()
  const opts = useOptions()
  const [step, setStep] = useState(1)
  const [district, setDistrict] = useState<string | null>(null)
  const [village, setVillage] = useState<string | null>(null)
  const [crop, setCrop] = useState<string | null>(null)
  const [variety, setVariety] = useState<string | null>(null)
  const [acres, setAcres] = useState(1)
  const [planted, setPlanted] = useState<boolean | null>(null)
  const [daysAgo, setDaysAgo] = useState(30)
  const [water, setWater] = useState<Water | null>(null)
  const [method, setMethod] = useState<'transplanted' | 'direct'>('transplanted')
  const [done, setDone] = useState<string[]>([])
  const [heard, setHeard] = useState('')
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState(false)

  if (opts.isLoading) return <Loading />
  if (opts.isError) return <ErrorBox onRetry={() => opts.refetch()} />
  const o = opts.data
  const d = o.districts.find((x: any) => x.district === district)
  const c = o.crops.find((x: any) => x.crop_id === crop)
  const extraSteps = planted ? 3 : 1  // existing: days+method+tasks ; new: water
  const total = 4 + extraSteps
  const tasks = (o.tasks[`${crop}:${method}`] || []).filter((x: any) => !x.is_check && parseInt(x.day_from) <= daysAgo)

  const voice = (text: string) => {
    setHeard(text)
    if (step === 1) {
      const dv = matchOption<string>(text, o.districts.map((x: any) => ({ value: x.district, labels: [x.district, x.district_ta] })))
      if (dv) setDistrict(dv)
      const vv = matchOption(text, o.districts.flatMap((x: any) => x.villages.map((v: any) => ({ value: `${x.district}|${v.village}`, labels: [v.village, v.village_ta] }))))
      if (vv) { const [a, b] = (vv as string).split('|'); setDistrict(a); setVillage(b) }
    } else if (step === 2) {
      const cv = matchOption<string>(text, o.crops.map((x: any) => ({ value: x.crop_id, labels: [x.name_en, x.name_ta, 'நெல்லு'] })))
      if (cv) setCrop(cv)
      const vv = matchOption<string>(text, (c || o.crops[0]).varieties.map((v: any) => ({ value: v.variety, labels: [v.variety, v.variety.replace(' ', '')] })))
      if (vv) setVariety(vv)
    } else if (step === 3) {
      const n = parseNumber(text); if (n && n > 0) setAcres(n)
    } else if (step === 4) {
      const yes = matchOption(text, [{ value: 'y', labels: ['ஆம்', 'ஆமா', 'நட்டு', 'yes', 'planted'] }, { value: 'n', labels: ['இல்லை', 'இல்ல', 'no', 'not'] }])
      if (yes) setPlanted(yes === 'y')
    } else if (step === 5 && planted) {
      const n = parseNumber(text); if (n != null) setDaysAgo(Math.round(n))
    } else if (step === 5 && !planted) {
      const w = matchOption(text, [{ value: 'borewell', labels: ['போர்', 'bore', 'கிணறு'] }, { value: 'canal', labels: ['கால்வாய்', 'வாய்க்கால்', 'ஆறு', 'canal', 'river'] }, { value: 'rain', labels: ['மழை', 'rain'] }])
      if (w) setWater(w as Water)
    }
  }

  const canNext = step === 1 ? !!village : step === 2 ? !!crop && !!variety : step === 3 ? acres > 0 : step === 4 ? planted !== null
    : step === 5 && !planted ? !!water : true

  const finish = async () => {
    setSaving(true); setErr(false)
    try {
      await api('/profile', { method: 'POST', json: { language: i18n.language, district, village } })
      const r = await api<{ id: number }>('/farm/crops', { method: 'POST', json: {
        crop_id: crop, variety, acres, method, water_source: water, planted, days_ago: planted ? daysAgo : null, tasks_done: done } })
      refresh()
      nav(planted ? `/farm/crop/${r.id}` : `/farm/crop/${r.id}/plan`, { replace: true })
    } catch { setErr(true) } finally { setSaving(false) }
  }
  const next = () => { setHeard(''); if (step < total) setStep(step + 1); else finish() }
  const back = () => { setHeard(''); step > 1 ? setStep(step - 1) : nav('/farm') }

  return (
    <div className="pt-2 fade-in">
      <StepProgress n={step} total={total} />
      {o.sample && <div className="mb-2"><SampleBadge /></div>}

      {step === 1 && (<>
        <h1 className="text-2xl font-bold mb-3">{t('farm.district')}</h1>
        <ChoiceGrid cols={2} value={district} onPick={(v) => { setDistrict(v); setVillage(null) }}
          options={o.districts.map((x: any) => ({ value: x.district, label: ta ? x.district_ta : x.district }))} />
        {d && (<>
          <h2 className="text-xl font-bold mt-5 mb-3">{t('farm.village')}</h2>
          <ChoiceGrid cols={2} value={village} onPick={setVillage}
            options={d.villages.map((v: any) => ({ value: v.village, label: ta ? v.village_ta : v.village }))} />
        </>)}
      </>)}

      {step === 2 && (<>
        <h1 className="text-2xl font-bold mb-3">{t('farm.crop')}</h1>
        <ChoiceGrid value={crop} onPick={(v) => { setCrop(v); setVariety(null) }}
          options={o.crops.map((x: any) => ({ value: x.crop_id, label: `🌾 ${ta ? x.name_ta : x.name_en}` }))} />
        {c && (<>
          <h2 className="text-xl font-bold mt-5 mb-3">{t('farm.variety')}</h2>
          <ChoiceGrid cols={2} value={variety} onPick={setVariety}
            options={c.varieties.map((v: any) => ({ value: v.variety, label: `${v.variety} · ${v.duration_days} ${ta ? 'நாள்' : 'days'}` }))} />
        </>)}
      </>)}

      {step === 3 && (<>
        <h1 className="text-2xl font-bold mb-3">{t('farm.acres')}</h1>
        <div className="flex items-center justify-center gap-4 my-4">
          <button aria-label="-" onClick={() => setAcres(Math.max(0.5, acres - 0.5))} className="w-16 h-16 rounded-full bg-white border-2 border-primary text-primary flex items-center justify-center"><Minus /></button>
          <div className="text-5xl font-bold text-primary w-28 text-center">{acres}</div>
          <button aria-label="+" onClick={() => setAcres(acres + 0.5)} className="w-16 h-16 rounded-full bg-primary text-white flex items-center justify-center"><Plus /></button>
        </div>
        <div className="text-center text-lg mb-3">{t('farm2.acresUnit')}</div>
        <div className="flex flex-wrap gap-2 justify-center">
          {[0.5, 1, 2, 3, 5].map((n) => <button key={n} onClick={() => setAcres(n)} className={`min-h-12 min-w-14 rounded-xl border-2 font-semibold ${acres === n ? 'bg-primary text-white border-primary' : 'bg-white border-gray-200'}`}>{n}</button>)}
        </div>
      </>)}

      {step === 4 && (<>
        <h1 className="text-2xl font-bold mb-3">{t('farm.planted')}</h1>
        <ChoiceGrid value={planted === null ? null : planted ? 'y' : 'n'} onPick={(v) => setPlanted(v === 'y')}
          options={[{ value: 'n', label: `🌱 ${t('farm.plantedNo')}` }, { value: 'y', label: `🌾 ${t('farm.plantedYes')}` }]} />
      </>)}

      {step === 5 && !planted && (<>
        <h1 className="text-2xl font-bold mb-3">{t('farm.water')}</h1>
        <ChoiceGrid value={water} onPick={setWater} options={[
          { value: 'borewell', label: `🚰 ${t('farm.water_borewell')}` }, { value: 'canal', label: `🏞️ ${t('farm.water_canal')}` }, { value: 'rain', label: `🌧️ ${t('farm.water_rain')}` }]} />
      </>)}

      {step === 5 && planted && (<>
        <h1 className="text-2xl font-bold mb-3">{t('farm.daysAgo')}</h1>
        <div className="flex items-center justify-center gap-4 my-4">
          <button aria-label="-" onClick={() => setDaysAgo(Math.max(0, daysAgo - 5))} className="w-16 h-16 rounded-full bg-white border-2 border-primary text-primary flex items-center justify-center"><Minus /></button>
          <div className="text-5xl font-bold text-primary w-28 text-center">{daysAgo}</div>
          <button aria-label="+" onClick={() => setDaysAgo(daysAgo + 5)} className="w-16 h-16 rounded-full bg-primary text-white flex items-center justify-center"><Plus /></button>
        </div>
        <div className="text-center text-lg mb-3">{t('farm2.daysAgoUnit')}</div>
        <div className="flex flex-wrap gap-2 justify-center">
          {[10, 20, 30, 45, 60, 90].map((n) => <button key={n} onClick={() => setDaysAgo(n)} className={`min-h-12 min-w-14 rounded-xl border-2 font-semibold ${daysAgo === n ? 'bg-primary text-white border-primary' : 'bg-white border-gray-200'}`}>{n}</button>)}
        </div>
      </>)}

      {step === 6 && planted && (<>
        <h1 className="text-2xl font-bold mb-3">{t('farm.method')}</h1>
        <ChoiceGrid value={method} onPick={setMethod} options={[{ value: 'transplanted', label: `🌱 ${t('farm.method_transplanted')}` }, { value: 'direct', label: `🌾 ${t('farm.method_direct')}` }]} />
        <h2 className="text-xl font-bold mt-5 mb-3">{t('farm.water')}</h2>
        <ChoiceGrid cols={2} value={water} onPick={setWater} options={[
          { value: 'borewell', label: t('farm.water_borewell') }, { value: 'canal', label: t('farm.water_canal') }, { value: 'rain', label: t('farm.water_rain') }]} />
      </>)}

      {step === 7 && planted && (<>
        <h1 className="text-2xl font-bold mb-3">{t('farm.tasksDone')}</h1>
        <div className="flex flex-col gap-2">
          {tasks.map((x: any) => {
            const on = done.includes(x.task_id)
            return (
              <button key={x.task_id} onClick={() => setDone(on ? done.filter((y) => y !== x.task_id) : [...done, x.task_id])}
                className={`min-h-14 rounded-2xl px-4 py-2 border-2 text-left flex items-center gap-3 ${on ? 'bg-primary-light border-primary' : 'bg-white border-gray-200'}`}>
                <span className={`w-8 h-8 rounded-lg border-2 flex items-center justify-center shrink-0 ${on ? 'bg-primary border-primary text-white' : 'border-gray-300'}`}>{on && <Check size={20} />}</span>
                <span>{ta ? x.text_ta : x.text_en}</span>
              </button>
            )
          })}
        </div>
      </>)}

      <div className="flex flex-col items-center gap-1 my-5">
        <MicButton onText={(r) => voice(r.text)} size="lg" />
        {heard && <div className="text-muted text-base text-center">{t('farm2.heard', { text: heard })}</div>}
      </div>
      {err && <ErrorBox />}
      <div className="grid grid-cols-[auto_1fr] gap-3 sticky bottom-20 bg-bg py-2">
        <BigButton variant="secondary" className="!w-auto" icon={<ArrowLeft />} onClick={back}>{t('app.back')}</BigButton>
        <BigButton disabled={!canNext || saving} onClick={next} icon={step === total ? <Check /> : <ArrowRight />}>{step === total ? t('farm.proceed') : t('app.next')}</BigButton>
      </div>
    </div>
  )
}
