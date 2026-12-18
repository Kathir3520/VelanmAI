import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, CalendarCheck } from 'lucide-react'
import { api } from '../../lib/api'
import { BigButton, ErrorBox, Loading, StepProgress } from '../../components/ui'
import { SuitabilityCard } from './SuitabilityCard'
import { ShoppingList } from './ShoppingList'
import { useRefreshFarm } from './hooks'

/** New farmer path: suitability -> shopping list -> start schedule. */
export function PlanScreen() {
  const { id } = useParams()
  const { t } = useTranslation()
  const nav = useNavigate()
  const refresh = useRefreshFarm()
  const [step, setStep] = useState(1)
  const suit = useQuery({ queryKey: ['suit', id], queryFn: () => api(`/farm/crops/${id}/suitability`) })
  const shop = useQuery({ queryKey: ['shop', id], queryFn: () => api(`/farm/crops/${id}/shopping`) })
  const [busy, setBusy] = useState(false)
  const start = async () => { setBusy(true); await api(`/farm/crops/${id}/start`, { method: 'POST' }); refresh(); nav(`/farm/crop/${id}`, { replace: true }) }
  const q = step === 1 ? suit : shop
  return (
    <div className="pt-2 fade-in">
      <StepProgress n={step} total={2} />
      <h1 className="text-[20px] font-semibold mb-3 text-ink">{t('farm2.planTitle')}</h1>
      {q.isLoading ? <Loading /> : q.isError ? <ErrorBox onRetry={() => q.refetch()} /> :
        step === 1 ? <SuitabilityCard s={suit.data} /> : <ShoppingList data={shop.data} />}
      <div className="grid grid-cols-[auto_1fr] gap-3 mt-5">
        <BigButton variant="secondary" className="!w-auto" icon={<ArrowLeft />} onClick={() => step === 1 ? nav('/farm') : setStep(1)}>{t('app.back')}</BigButton>
        {step === 1 ? <BigButton icon={<ArrowRight />} onClick={() => setStep(2)}>{t('app.next')}</BigButton>
          : <BigButton disabled={busy} icon={<CalendarCheck />} onClick={start}>{t('farm.startSchedule')}</BigButton>}
      </div>
    </div>
  )
}
