import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { Check, Search, Camera, CloudRain, X } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../../lib/api'
import { Card, SmallButton, Loading, ErrorBox, UnverifiedBadge } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'
import { DoseCard } from '../../components/DoseCard'
import { qtyText } from './ShoppingList'
import { fmtDate, useRefreshFarm } from './hooks'

const STATUS_TONE: Record<string, any> = { do_now: 'gold', late_ok: 'yellow', skipped: undefined, done: 'green', upcoming: undefined }

export function TaskRow({ task }: { task: any }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const refresh = useRefreshFarm()
  const nav = useNavigate()
  const [dose, setDose] = useState(false)
  const set = async (status: string) => { await api(`/farm/tasks/${task.id}/status`, { method: 'POST', json: { status } }); refresh() }
  const text = ta ? task.text_ta : task.text_en
  const label = task.status === 'do_now' ? t('farm.doNow') : task.status === 'late_ok' ? t('farm.lateOk') : task.status === 'skipped' ? t('farm.skipped')
    : task.status === 'done' || task.status === 'no_problem' ? '✅ ' + t('app.done') : task.status === 'problem' ? '⚠ ' + t('farm.problemFound') : fmtDate(task.due_date, i18n.language)
  const inputs = task.inputs.map((i: any) => `${ta ? i.name_ta : i.name_en}: ${qtyText(i, ta, t)}`)
  const open = !['done', 'skipped', 'no_problem'].includes(task.status)
  return (
    <Card tone={STATUS_TONE[task.status]} className={task.status === 'skipped' ? 'opacity-70' : ''}>
      <div className="flex justify-between gap-2">
        <div className="flex-1">
          <div className="text-sm font-semibold text-muted">{t('farm.day', { n: task.day })} · {label}</div>
          <div className="text-lg font-semibold">{text}</div>
          {task.stored_status === 'moved' && task.moved_reason && <div className="text-warn font-semibold flex gap-1 items-center"><CloudRain size={18} />{t('farm.moved', { reason: task.moved_reason })}</div>}
          {inputs.map((s: string) => <div key={s} className="text-primary font-bold">{s}</div>)}
          {task.pest && (<div className="text-base mt-1"><span className="font-semibold">{t('farm2.threshold')}:</span> {ta ? task.pest.threshold_ta : task.pest.threshold_en}</div>)}
          <UnverifiedBadge verified={task.verified} />
        </div>
        <ListenButton compact text={[text, ...inputs].join('. ')} />
      </div>
      {open && !task.is_check && (task.status === 'do_now' || task.status === 'late_ok') && (
        <div className="flex gap-2 mt-3"><SmallButton variant="primary" icon={<Check size={18} />} onClick={() => set('done')}>{t('farm.markDone')}</SmallButton></div>)}
      {task.is_check && open && task.status !== 'upcoming' && (
        <div className="flex gap-2 mt-3 flex-wrap">
          <SmallButton variant="danger" icon={<Search size={18} />} onClick={() => { setDose(true); set('problem') }}>{t('farm.problemFound')}</SmallButton>
          <SmallButton icon={<Check size={18} />} onClick={() => set('no_problem')}>{t('farm.noProblem')}</SmallButton>
          <SmallButton variant="ghost" icon={<Camera size={18} />} onClick={() => nav(`/ask?photo=1&pest=${task.pest?.pest_id || ''}`)}>{t('farm.checkByPhoto')}</SmallButton>
        </div>)}
      {task.status === 'problem' && !dose && <SmallButton className="mt-2" icon={<Search size={18} />} onClick={() => setDose(true)}>{t('farm.doseCard')}</SmallButton>}
      {dose && <DoseSheet taskId={task.id} onClose={() => setDose(false)} />}
    </Card>
  )
}

export function DoseSheet({ taskId, onClose }: { taskId: number; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const [tank, setTank] = useState<number | null>(null)
  const q = useQuery({ queryKey: ['dose', taskId, tank], queryFn: () => api(`/farm/tasks/${taskId}/dose?tank_l=${tank}`), enabled: !!tank })
  return (
    <div className="fixed inset-0 z-40 bg-black/40 flex items-end" onClick={onClose}>
      <div className="bg-bg w-full max-w-[480px] mx-auto rounded-t-3xl p-4 max-h-[88vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex justify-between items-center mb-2"><h2 className="text-xl font-bold">{t('farm.doseCard')}</h2>
          <button onClick={onClose} className="min-h-12 min-w-12 flex items-center justify-center" aria-label={t('app.close')}><X /></button></div>
        <div className="font-semibold mb-2">{t('farm2.tankSize')}</div>
        <div className="flex gap-2 flex-wrap mb-3">{[10, 15, 16, 20].map((n) => (
          <button key={n} onClick={() => setTank(n)} className={`min-h-12 min-w-16 rounded-xl border-2 font-semibold ${tank === n ? 'bg-primary text-white border-primary' : 'bg-white border-gray-200'}`}>{t('farm2.litres', { n })}</button>))}</div>
        {tank && (q.isLoading ? <Loading /> : q.isError ? <ErrorBox onRetry={() => q.refetch()} /> : (
          <div className="flex flex-col gap-3">
            {q.data.pest && (<div className="bg-primary-light rounded-xl p-3"><div className="font-bold">🌿 {t('farm.ipmFirst')}</div><div>{ta ? q.data.pest.ipm_ta : q.data.pest.ipm_en}</div>
              <div className="mt-2"><span className="font-semibold">{t('farm2.threshold')}:</span> {ta ? q.data.pest.threshold_ta : q.data.pest.threshold_en}</div></div>)}
            <div className="font-semibold">{t('farm2.doseHeading')}</div>
            {q.data.options.length === 0 && <div>{t('app.dataNotLoaded')}</div>}
            {q.data.options.map((d: any) => <DoseCard key={d.chemical} d={d} />)}
          </div>))}
      </div>
    </div>
  )
}
