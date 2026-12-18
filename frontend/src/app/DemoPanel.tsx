import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { CloudRain, FastForward, RotateCcw, X, Sprout } from 'lucide-react'
import { useApp } from '../lib/store'
import { api } from '../lib/api'
import { BigButton } from '../components/ui'

/** Hidden demo controls: long-press the logo for 1 second. */
export function DemoPanel() {
  const { t } = useTranslation()
  const { demoOpen, setDemoOpen } = useApp()
  const qc = useQueryClient()
  const nav = useNavigate()
  const st = useQuery({ queryKey: ['demo'], queryFn: () => api('/demo/state'), enabled: demoOpen })
  const [day, setDay] = useState(21)
  const [busy, setBusy] = useState(false)
  if (!demoOpen) return null
  const run = async (path: string, json?: any) => {
    setBusy(true)
    try { await api(path, { method: 'POST', json: json ?? {} }) } catch (e: any) { alert(e.message) }
    await qc.invalidateQueries(); setBusy(false)
  }
  const rainOn = st.data?.simulate_rain
  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-end no-print" onClick={() => setDemoOpen(false)}>
      <div className="bg-white w-full max-w-[480px] mx-auto rounded-t-2xl p-4 flex flex-col gap-2" onClick={(e) => e.stopPropagation()}>
        <div className="flex justify-between items-center"><h2 className="text-[18px] font-semibold">{t('demo.title')}</h2>
          <button className="min-h-12 min-w-12 flex items-center justify-center" onClick={() => setDemoOpen(false)} aria-label={t('app.close')}><X /></button></div>
        <div className="text-muted">{st.data && t('demo.currentDay', { date: st.data.today })}</div>
        <BigButton disabled={busy} variant={rainOn ? 'danger' : 'secondary'} icon={<CloudRain />} onClick={() => run('/demo/simulate-rain', { on: !rainOn })}>
          {rainOn ? t('demo.rainOn') : t('demo.simulateRain')}</BigButton>
        <BigButton disabled={busy} variant="secondary" icon={<Sprout />} onClick={async () => { await run('/demo/load-crop', { day: 40 }); setDemoOpen(false); nav('/farm') }}>{t('demo.loadCrop')}</BigButton>
        <BigButton disabled={busy} variant="secondary" icon={<FastForward />} onClick={() => run('/demo/skip-day', { days: 1 })}>{t('demo.skipDay')}</BigButton>
        <div className="flex gap-2">
          <input type="number" aria-label={t('demo.dayN')} value={day} min={0} max={200} onChange={(e) => setDay(parseInt(e.target.value || '0'))} className="w-20 min-h-11 rounded-lg border border-line text-center text-[16px]" />
          <BigButton disabled={busy} variant="secondary" onClick={() => run('/demo/skip-to-day', { day })}>{t('demo.skipTo')} {day}</BigButton>
        </div>
        <BigButton disabled={busy} variant="ghost" icon={<RotateCcw />} onClick={async () => { await run('/demo/reset'); setDemoOpen(false); nav('/farm') }}>{t('demo.reset')}</BigButton>
      </div>
    </div>
  )
}
