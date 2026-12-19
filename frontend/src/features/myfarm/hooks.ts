import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../../lib/api'

export const useProfile = () => useQuery({ queryKey: ['profile'], queryFn: () => api('/profile') })
export const useOptions = () => useQuery({ queryKey: ['options'], queryFn: () => api('/farm/options'), staleTime: Infinity })
export const useSchedule = (id: number | string) => useQuery({ queryKey: ['schedule', String(id)], queryFn: () => api(`/farm/crops/${id}/schedule`) })

export function useRefreshFarm() {
  const qc = useQueryClient()
  return () => { qc.invalidateQueries({ queryKey: ['profile'] }); qc.invalidateQueries({ queryKey: ['schedule'] }); qc.invalidateQueries({ queryKey: ['alerts'] }) }
}

export const fmtDate = (iso: string, lang: string) =>
  new Date(iso + 'T00:00:00').toLocaleDateString(lang === 'ta' ? 'ta-IN' : 'en-IN', { day: 'numeric', month: 'short', weekday: 'short' })
const shortDate = (iso: string, lang: string, withMonth = true) =>
  new Date(iso + 'T00:00:00').toLocaleDateString(lang === 'ta' ? 'ta-IN' : 'en-IN', withMonth ? { day: 'numeric', month: 'short' } : { day: 'numeric' })
/** "Day 39–40 · 22–23 Dec" (or "Day 39 · 22 Dec") for a task's window. */
export function taskPeriod(task: any, lang: string, t: any) {
  const from: string = task.due_date, until: string = task.due_until || task.due_date
  const span = Math.round((new Date(until + 'T00:00:00').getTime() - new Date(from + 'T00:00:00').getTime()) / 86_400_000)
  const day = span > 0 && task.day != null ? t('ui4.dayRange', { a: task.day, b: task.day + span }) : t('farm3.dayN', { n: task.day })
  const sameMonth = lang !== 'ta' && from.slice(0, 7) === until.slice(0, 7)  // Tamil dates put the month first, so keep both in full
  const dates = span > 0 ? (sameMonth ? `${shortDate(from, lang, false)}–${shortDate(until, lang)}` : `${shortDate(from, lang)} – ${shortDate(until, lang)}`) : shortDate(from, lang)
  return task.day != null && task.day >= 0 ? `${day} · ${dates}` : dates  // before sowing (negative day): dates only
}
