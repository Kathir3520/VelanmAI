import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { MessageCircle, X } from 'lucide-react'
import { api } from '../../lib/api'
import { CropPhoto } from './CropPhoto'

type F = { id: number; chat_id: number; crop: string; crop_ta: string; crop_en: string; days: number; problem_ta: string; problem_en: string }
type Outcome = 'better' | 'same' | 'worse'

/** Crop health follow-ups due today (2 days after an Ask about a crop problem). Shown at the top of My Farm. */
export function FollowupCards() {
  const q = useQuery({ queryKey: ['followups'], queryFn: () => api<{ followups: F[] }>('/followups/due'), refetchInterval: 60_000 })
  const list = q.data?.followups || []
  if (!list.length) return null
  return <div className="flex flex-col gap-3 mb-4">{list.map((f) => <FollowupCard key={f.id} f={f} />)}</div>
}

function FollowupCard({ f }: { f: F }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const nav = useNavigate()
  const qc = useQueryClient()
  const [pick, setPick] = useState<Outcome | null>(null)
  const [busy, setBusy] = useState(false)
  const reply = async () => {
    if (!pick) return
    setBusy(true)
    try {
      await api(`/followups/${f.id}/reply`, { method: 'POST', json: { outcome: pick, lang: i18n.language } })
      qc.invalidateQueries({ queryKey: ['followups'] })
      nav(`/ask?chat=${f.chat_id}`)
    } finally { setBusy(false) }
  }
  const dismiss = async () => { await api(`/followups/${f.id}/dismiss`, { method: 'POST' }); qc.invalidateQueries({ queryKey: ['followups'] }) }
  return (
    <section aria-label={t('followup.title')} className="bg-white border border-line border-l-[3px] border-l-primary rounded-xl p-4">
      <div className="flex gap-3 items-start">
        <CropPhoto src={`/crops/${f.crop}.jpg`} alt={f.crop_en} size={44} />
        <div className="min-w-0 flex-1">
          <h2 className="text-[16px] font-semibold text-ink">{t('followup.title')}</h2>
          <p className="text-[15px] text-ink2 mt-0.5">{t('followup.line', { days: f.days, crop: ta ? f.crop_ta : f.crop_en, problem: ta ? f.problem_ta : f.problem_en })}</p>
        </div>
        <button onClick={dismiss} aria-label={t('followup.dismiss')} className="min-h-11 min-w-11 -mr-2 -mt-2 flex items-center justify-center text-muted"><X size={20} strokeWidth={1.75} /></button>
      </div>
      <div className="flex gap-2 mt-3" role="radiogroup">
        {(['better', 'same', 'worse'] as Outcome[]).map((o) => (
          <button key={o} role="radio" aria-checked={pick === o} onClick={() => setPick(o)}
            className={`flex-1 min-h-11 rounded-lg border text-[14px] font-medium ${pick === o ? 'border-primary bg-primary-light text-primary' : 'border-line bg-white text-ink'}`}>{t(`followup.${o}`)}</button>))}
      </div>
      <div className="flex gap-2 mt-3">
        <button disabled={!pick || busy} onClick={reply}
          className="flex-1 min-h-11 rounded-lg bg-primary text-white text-[15px] font-medium flex items-center justify-center gap-2 disabled:opacity-50"><MessageCircle size={20} strokeWidth={1.75} />{t('followup.reply')}</button>
        <button onClick={dismiss} className="min-h-11 px-4 rounded-lg border border-line bg-white text-[15px] text-ink">{t('followup.dismiss')}</button>
      </div>
      {!pick && <div className="text-[12px] text-muted mt-2">{t('followup.pick')}</div>}
    </section>
  )
}
