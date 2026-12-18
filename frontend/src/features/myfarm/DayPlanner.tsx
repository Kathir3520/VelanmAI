import { useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { Check, Search, Camera, CloudRain, AlertTriangle } from 'lucide-react'
import { api } from '../../lib/api'
import { SmallButton, SourceLink, UnverifiedBadge } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'
import { qtyText } from './ShoppingList'
import { fmtDate, useRefreshFarm } from './hooks'
import { DoseSheet } from './TaskRow'

/** Which local photo (public/tasks, Wikimedia Commons, see CREDITS.md) a task gets. */
export function taskType(id: string): string {
  if (id.startsWith('check')) return 'check'
  if (id.startsWith('spray')) return 'spraying'
  if (/^(nursery_sow|sow|seed)/.test(id)) return 'sowing'
  if (id.startsWith('nursery')) return 'nursery'
  if (/^(transplant|root_dip)/.test(id)) return 'transplanting'
  if (/^(fert|top_|fym)/.test(id)) return 'fertiliser'
  if (id.startsWith('weed')) return 'weeding'
  if (/(water|irrig|land_prep)/.test(id)) return 'irrigation'
  if (/^(harvest|dry)/.test(id)) return 'harvest'
  return 'check'
}

const addDays = (iso: string, n: number) => {
  const d = new Date(iso + 'T00:00:00'); d.setDate(d.getDate() + n)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const diffDays = (a: string, b: string) => Math.round((new Date(b + 'T00:00:00').getTime() - new Date(a + 'T00:00:00').getTime()) / 86_400_000)

/** Tasks on one day. Long "check the field" windows show on their first day and on today only (no clutter). */
function tasksOn(tasks: any[], day: string, today: string) {
  return tasks.filter((x) => {
    const until = x.due_until || x.due_date
    if (day < x.due_date || day > until) return false
    if (x.is_check && diffDays(x.due_date, until) > 3) return day === x.due_date || day === today
    return true
  })
}

/** Crop page = a simple day planner: date strip (swipe), one day's task cards, missed tasks on Today. */
export function DayPlanner({ c }: { c: any }) {
  const { t, i18n } = useTranslation()
  const lang = i18n.language
  const today: string = c.today
  const start: string = [c.sowing_date, ...c.tasks.map((x: any) => x.due_date)].filter(Boolean).sort()[0] || today
  const end: string = [addDays(c.sowing_date || today, c.duration || 120), ...c.tasks.map((x: any) => x.due_until || x.due_date)].sort().slice(-1)[0]
  const days = useMemo(() => Array.from({ length: Math.max(1, diffDays(start, end) + 1) }, (_, i) => addDays(start, i)), [start, end])
  const [day, setDay] = useState(today >= start && today <= end ? today : start)
  const strip = useRef<HTMLDivElement>(null)
  const first = useRef(true)
  useEffect(() => {  // keep the chosen day in the middle of the strip (jump on first show, glide after)
    const box = strip.current, el = box?.querySelector<HTMLElement>(`[data-day="${day}"]`)
    if (!box || !el) return
    box.scrollTo({ left: el.offsetLeft - box.clientWidth / 2 + el.clientWidth / 2, behavior: first.current ? 'auto' : 'smooth' })
    first.current = false
  }, [day])

  const label = (d: string) => {
    const n = diffDays(today, d)
    if (n === 0) return t('plan.today')
    if (n === 1) return t('plan.tomorrow')
    const dt = new Date(d + 'T00:00:00')
    return `${dt.toLocaleDateString(lang === 'ta' ? 'ta-IN' : 'en-IN', { weekday: 'short' })} ${dt.getDate()}`
  }
  const move = (n: number) => { const i = days.indexOf(day) + n; if (i >= 0 && i < days.length) setDay(days[i]) }
  const touch = useRef<number | null>(null)
  const list = tasksOn(c.tasks, day, today).filter((x: any) => day !== today || !['skipped'].includes(x.status))
  const missed = day === today ? (c.missed || []).filter((x: any) => !['done', 'skipped', 'no_problem'].includes(x.status)) : []

  return (
    <div>
      <div ref={strip} className="relative flex gap-1.5 overflow-x-auto [scrollbar-width:none] -mx-4 px-4 pb-2 snap-x" role="tablist" aria-label={t('plan.days')}>
        {days.map((d) => {
          const on = d === day, isToday = d === today
          const has = tasksOn(c.tasks, d, today).length > 0
          return (
            <button key={d} data-day={d} role="tab" aria-selected={on} onClick={() => setDay(d)}
              className={`snap-center shrink-0 min-h-12 min-w-[68px] px-2.5 rounded-xl border text-[14px] flex flex-col items-center justify-center leading-tight
                ${on ? 'bg-primary text-white border-primary font-semibold' : isToday ? 'bg-primary-light border-primary text-primary font-medium' : 'bg-white border-line text-ink2'}`}>
              <span className="whitespace-nowrap">{label(d)}</span>
              <span className={`mt-0.5 w-1.5 h-1.5 rounded-full ${has ? (on ? 'bg-white' : 'bg-primary') : 'bg-transparent'}`} />
            </button>)
        })}
      </div>

      <div className="flex flex-col gap-2 mt-2 min-h-40"
        onTouchStart={(e) => { touch.current = e.touches[0].clientX }}
        onTouchEnd={(e) => { if (touch.current == null) return; const dx = e.changedTouches[0].clientX - touch.current; touch.current = null; if (Math.abs(dx) > 60) move(dx < 0 ? 1 : -1) }}>
        {missed.map((x: any) => <MissedRow key={`m${x.id}`} task={x} />)}
        {list.length ? list.map((x: any) => <PlanCard key={x.id} task={x} isToday={day === today} />)
          : <div className="rounded-xl border border-dashed border-line bg-white px-4 py-6 text-center text-[15px] text-ink2">{t('plan.noWork')}</div>}
      </div>
    </div>
  )
}

/** "Missed: …" in amber with one line of catch-up advice (from the schedule's if_missed rule). */
function MissedRow({ task }: { task: any }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const text = ta ? task.text_ta : task.text_en
  const advice = task.catch ? t(`farm3.catch.${task.catch}`, { n: task.late_day }) : ''
  return (
    <div className="rounded-xl border border-gold/60 bg-gold-light px-3 py-2.5 flex gap-2.5 items-start">
      <AlertTriangle size={20} strokeWidth={1.75} className="shrink-0 mt-0.5 text-warn-ink" />
      <div className="flex-1 min-w-0">
        <div className="text-[15px] text-ink font-medium leading-snug">{t('plan.missed', { text })}</div>
        {advice && <div className="text-[13px] text-warn-ink mt-0.5">{advice}</div>}
      </div>
      <ListenButton iconOnly text={`${t('plan.missed', { text })}. ${advice}`} />
    </div>
  )
}

/** One task card: 56 px photo, one-line title, one short line of what to do, tick box, speaker. Tap = why + source. */
function PlanCard({ task, isToday }: { task: any; isToday: boolean }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const refresh = useRefreshFarm()
  const nav = useNavigate()
  const [open, setOpen] = useState(false)
  const [dose, setDose] = useState(false)
  const [busy, setBusy] = useState(false)
  const set = async (status: string) => { setBusy(true); try { await api(`/farm/tasks/${task.id}/status`, { method: 'POST', json: { status } }); refresh() } finally { setBusy(false) } }
  const text: string = ta ? task.text_ta : task.text_en
  const inp = task.inputs?.[0]
  const title = inp ? `${ta ? inp.name_ta : inp.name_en} – ${qtyText(inp, ta, t)}` : text
  const line = inp ? text : (ta ? task.stage_ta : task.stage_en) || ''
  const done = ['done', 'no_problem'].includes(task.status)
  const canTick = !task.is_check && ['do_now', 'late_ok', 'done'].includes(task.status)
  const stage = ta ? task.stage_ta : task.stage_en
  const p = task.pest
  const thr = p && !p.threshold_not_stated && ((ta && p.threshold_ta) || p.threshold_en)
  const look = p && ((ta && p.symptoms_ta) || p.symptoms_en)
  const why = thr ? t('farm3.whyCheck', { text: thr }) : look ? t('farm3.whyLook', { text: look }) : stage ? t('farm3.whyStage', { stage }) : ''
  const type = taskType(task.task_id)
  const speech = [title, line, task.inputs?.slice(1).map((i: any) => `${ta ? i.name_ta : i.name_en}: ${qtyText(i, ta, t)}`).join('. ')].filter(Boolean).join('. ')
  return (
    <div className={`rounded-xl border border-line bg-white ${task.status === 'skipped' ? 'opacity-60' : ''}`}>
      <div className="flex gap-3 items-center p-2.5">
        <img src={`/tasks/${type}.jpg`} alt="" width={56} height={56} className="w-14 h-14 rounded-lg object-cover shrink-0 bg-line" />
        <button className="min-w-0 flex-1 text-left min-h-12" onClick={() => setOpen(!open)} aria-expanded={open}>
          <div className={`text-[15px] font-semibold leading-snug truncate ${done ? 'line-through text-muted' : 'text-ink'}`}>{title}</div>
          <div className="text-[13px] text-ink2 leading-snug line-clamp-1">{line}</div>
          {task.stored_status === 'moved' && task.moved_reason && (
            <div className="text-[12px] text-warn-ink flex gap-1 items-center mt-0.5"><CloudRain size={14} strokeWidth={1.75} />{t(`farm3.movedBy.${task.moved_reason}`, { defaultValue: t('farm.moved', { reason: task.moved_reason }), date: fmtDate(task.due_date, i18n.language) })}</div>)}
        </button>
        {canTick && (
          <button role="checkbox" aria-checked={done} aria-label={t('farm.markDone')} disabled={busy} onClick={() => set(done ? 'pending' : 'done')}
            className="min-h-11 min-w-11 flex items-center justify-center shrink-0">
            <span className={`w-6 h-6 rounded-md border flex items-center justify-center ${done ? 'bg-primary border-primary text-white' : 'border-[#9CA3AF] bg-white'}`}>{done && <Check size={16} strokeWidth={2.5} />}</span>
          </button>)}
        <ListenButton iconOnly text={speech} />
      </div>
      {open && (
        <div className="px-3 pb-3 text-[14px] flex flex-col gap-1.5 border-t border-line pt-2">
          {inp && task.inputs.slice(1).map((i: any) => <div key={i.name_en} className="font-medium text-ink2">{ta ? i.name_ta : i.name_en} – {qtyText(i, ta, t)}</div>)}
          {why && <div className="text-ink2">{t('farm3.why', { text: why })}</div>}
          <div className="flex gap-2 flex-wrap items-center"><SourceLink url={task.source_url} /><UnverifiedBadge verified={task.verified} sample={task.sample} /></div>
          {task.is_check && isToday && !['done', 'no_problem', 'skipped', 'upcoming'].includes(task.status) && (
            <div className="flex gap-2 mt-1 flex-wrap">
              <SmallButton icon={<Search />} onClick={() => { setDose(true); set('problem') }}>{t('farm.problemFound')}</SmallButton>
              <SmallButton icon={<Check />} onClick={() => set('no_problem')}>{t('farm.noProblem')}</SmallButton>
              <SmallButton variant="ghost" icon={<Camera />} onClick={() => nav(`/ask?photo=1&pest=${task.pest?.pest_id || ''}`)}>{t('farm.checkByPhoto')}</SmallButton>
            </div>)}
          {task.status === 'problem' && !dose && <SmallButton icon={<Search />} onClick={() => setDose(true)}>{t('farm.doseCard')}</SmallButton>}
        </div>)}
      {dose && <DoseSheet taskId={task.id} onClose={() => setDose(false)} />}
    </div>
  )
}
