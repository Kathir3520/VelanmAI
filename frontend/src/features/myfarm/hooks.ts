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
