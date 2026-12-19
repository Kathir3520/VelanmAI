import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { Check, Search, Camera, CloudRain, X } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { api } from '../../lib/api'
import { SmallButton, Loading, ErrorBox } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'
import { DoseCard } from '../../components/DoseCard'
import { qtyText } from './ShoppingList'
import { fmtDate, taskPeriod, useRefreshFarm } from './hooks'

/** Task status from the schedule API -> chip (colour + word). */
const ST: Record<string, { key: string; cls: string }> = {
  done: { key: 'ui4.st_done', cls: 'bg-primary-light text-primary' },
  now: { key: 'ui4.st_now', cls: 'bg-primary text-white' },
  late: { key: 'ui4.st_late', cls: 'bg-gold-light text-warn-ink' },
  problem: { key: 'ui4.st_problem', cls: 'bg-danger-light text-danger' },
  skipped: { key: 'ui4.st_skipped', cls: 'bg-surface2 text-muted' },
  upcoming: { key: 'ui4.st_upcoming', cls: 'bg-surface2 text-ink2' },
}
export function taskState(status: string, missed = false) {
  if (status === 'done' || status === 'no_problem') return 'done'
  if (missed || status === 'late_ok') return 'late'
  if (status === 'do_now') return 'now'
  if (status === 'problem') return 'problem'
  if (status === 'skipped') return 'skipped'
  return 'upcoming'
}
export function TaskStatusChip({ status, missed = false }: { status: string; missed?: boolean }) {
  const { t } = useTranslation()
  const s = ST[taskState(status, missed)]
  return <span className={`inline-flex items-center shrink-0 text-[11px] font-semibold px-2 py-0.5 rounded-full whitespace-nowrap ${s.cls}`}>{t(s.key)}</span>
}
/** One task: tick box, text, quantities, a short "why", catch-up advice when missed, Listen. Check tasks get Problem / No problem. */
export function TaskRow({ task }: { task: any }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const refresh = useRefreshFarm()
  const nav = useNavigate()
  const [dose, setDose] = useState(false)
  const [busy, setBusy] = useState(false)
  const set = async (status: string) => { setBusy(true); try { await api(`/farm/tasks/${task.id}/status`, { method: 'POST', json: { status } }); refresh() } finally { setBusy(false) } }
  const text = ta ? task.text_ta : task.text_en
  const done = ['done', 'no_problem'].includes(task.status)
  const inputs = task.inputs.map((i: any) => `${ta ? i.name_ta : i.name_en}: ${qtyText(i, ta, t)}`)
  const stage = ta ? task.stage_ta : task.stage_en
  const p = task.pest
  const thr0 = p && !p.threshold_not_stated && ((ta && p.threshold_ta) || p.threshold_en)
  const thr = thr0 && thr0 !== text ? thr0 : null
  const look = p && ((ta && p.symptoms_ta) || p.symptoms_en)
  const why = task.stored_status === 'moved' && task.moved_reason ? null
    : thr ? t('farm3.whyCheck', { text: thr }) : look ? t('farm3.whyLook', { text: look }) : stage ? t('farm3.whyStage', { stage }) : null
  const catchText = task.catch ? t(`farm3.catch.${task.catch}`, { n: task.late_day }) : null
  const open = !['done', 'skipped', 'no_problem'].includes(task.status)
  const canTick = !task.is_check && (task.status === 'do_now' || task.status === 'late_ok' || task.status === 'done')
  const speech = [text, ...inputs, catchText].filter(Boolean).join('. ')
  return (
    <div className={`rounded-xl border bg-white p-3 ${task.status === 'late_ok' ? 'border-l-[3px] border-l-gold border-line' : 'border-line'} ${task.status === 'skipped' ? 'opacity-70' : ''}`}>
      <div className="flex gap-3 items-start">
        {canTick ? (
          <button role="checkbox" aria-checked={done} aria-label={t('farm.markDone')} disabled={busy} onClick={() => set(done ? 'pending' : 'done')}
            className="min-h-11 min-w-11 -m-1.5 flex items-center justify-center shrink-0">
            <span className={`w-6 h-6 rounded-md border flex items-center justify-center ${done ? 'bg-primary border-primary text-white' : 'border-[#9CA3AF] bg-white'}`}>{done && <Check size={16} strokeWidth={2.5} />}</span>
          </button>) : null}
        <div className="min-w-0 flex-1">
          <div className={`text-[15px] leading-snug ${done ? 'line-through text-muted' : 'text-ink'}`}>{text}</div>
          <div className="flex items-center gap-2 flex-wrap mt-1">
            <TaskStatusChip status={task.status} />
            <span className="text-[12px] text-muted">{taskPeriod(task, i18n.language, t)}</span>
          </div>
          {inputs.map((x: string) => <div key={x} className="text-[14px] font-medium text-ink2 mt-1">• {x}</div>)}
          {task.stored_status === 'moved' && task.moved_reason && (
            <div className="text-[13px] text-warn-ink flex gap-1 items-start mt-1"><CloudRain size={16} strokeWidth={1.75} className="shrink-0 mt-0.5" />{t(`farm3.movedBy.${task.moved_reason}`, { defaultValue: t('farm.moved', { reason: task.moved_reason }), date: fmtDate(task.due_date, i18n.language) })}</div>)}
          {catchText && <div className="text-[13px] text-warn-ink bg-gold-light rounded-md px-2 py-1 mt-1">{catchText}</div>}
          {why && <div className="text-[13px] text-muted mt-1">{t('farm3.why', { text: why })}</div>}
          {task.verified === false && <div className="text-[11px] text-muted mt-1">{t('app.unverified')}</div>}
        </div>
        <ListenButton compact text={speech} />
      </div>
      {task.is_check && open && task.status !== 'upcoming' && (
        <div className="flex gap-2 mt-3 flex-wrap">
          <SmallButton icon={<Search />} onClick={() => { setDose(true); set('problem') }}>{t('farm.problemFound')}</SmallButton>
          <SmallButton icon={<Check />} onClick={() => set('no_problem')}>{t('farm.noProblem')}</SmallButton>
          <SmallButton variant="ghost" icon={<Camera />} onClick={() => nav(`/ask?photo=1&pest=${task.pest?.pest_id || ''}`)}>{t('farm.checkByPhoto')}</SmallButton>
        </div>)}
      {task.status === 'problem' && !dose && <SmallButton className="mt-2" icon={<Search />} onClick={() => setDose(true)}>{t('farm.doseCard')}</SmallButton>}
      {dose && <DoseSheet taskId={task.id} onClose={() => setDose(false)} />}
    </div>
  )
}

export function DoseSheet({ taskId, onClose }: { taskId: number; onClose: () => void }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const [tank, setTank] = useState<number | null>(null)
  const q = useQuery({ queryKey: ['dose', taskId, tank], queryFn: () => api(`/farm/tasks/${taskId}/dose?tank_l=${tank}`), enabled: !!tank })
  return (
    <div className="fixed inset-0 z-40 bg-black/40 flex items-end" onClick={onClose}>
      <div className="bg-bg w-full max-w-[480px] mx-auto rounded-t-2xl p-4 max-h-[88vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
        <div className="flex justify-between items-center mb-2"><h2 className="text-[18px] font-semibold">{t('farm.doseCard')}</h2>
          <button onClick={onClose} className="min-h-12 min-w-12 flex items-center justify-center" aria-label={t('app.close')}><X /></button></div>
        <div className="text-[14px] font-medium mb-2">{t('farm2.tankSize')}</div>
        <div className="flex gap-2 flex-wrap mb-3">{[10, 15, 16, 20].map((n) => (
          <button key={n} onClick={() => setTank(n)} className={`min-h-11 min-w-16 rounded-lg border text-[14px] ${tank === n ? 'bg-primary-light text-primary border-primary' : 'bg-white border-line'}`}>{t('farm2.litres', { n })}</button>))}</div>
        {tank && (q.isLoading ? <Loading /> : q.isError ? <ErrorBox onRetry={() => q.refetch()} /> : (
          <div className="flex flex-col gap-3">
            {q.data.pest && (<div className="rounded-xl border border-line bg-white p-3 text-[14px]"><div className="font-semibold text-primary">{t('farm.ipmFirst')}</div>
              <div>{(ta && q.data.pest.ipm_ta) || q.data.pest.ipm_en}</div>
              <div className="mt-2"><span className="font-medium">{t('farm2.threshold')}:</span> {q.data.pest.threshold_not_stated ? t('bot.ask.thresholdNotStated') : (ta && q.data.pest.threshold_ta) || q.data.pest.threshold_en}</div></div>)}
            <div className="text-[14px] font-medium">{t('farm2.doseHeading')}</div>
            {q.data.options.length === 0 && <div>{t('app.dataNotLoaded')}</div>}
            {q.data.options.map((d: any) => <DoseCard key={d.chemical} d={d} />)}
          </div>))}
      </div>
    </div>
  )
}
