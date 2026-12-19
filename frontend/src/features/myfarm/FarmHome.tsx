import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { Plus, ChevronRight, MapPin } from 'lucide-react'
import { BigButton, Card, ErrorBox, Loading, Badge } from '../../components/ui'
import { useProfile } from './hooks'
import { AlertsBell } from './AlertsList'
import { FollowupCards } from './FollowupCards'
import { CropPhoto } from './CropPhoto'

export function FarmHome() {
  const { t } = useTranslation()
  const nav = useNavigate()
  const q = useProfile()
  if (q.isLoading) return <Loading />
  if (q.isError) return <ErrorBox onRetry={() => q.refetch()} />
  const crops = q.data.crops || []
  const village = q.data.profile?.village
  return (
    <div>
      <FollowupCards />
      {crops.length === 0 ? (
        <div className="mt-6 rounded-xl border border-line bg-white px-5 py-8 text-center">
          <p className="text-[15px] text-ink2 mb-4">{t('farm3.emptyLine')}</p>
          <BigButton icon={<Plus />} onClick={() => nav('/farm/add')}>{t('farm3.addCrop')}</BigButton>
        </div>
      ) : (<>
        <div className="flex items-center justify-between gap-2 mt-1 mb-2">
          <h2 className="text-[16px] font-semibold text-ink">{t('farm3.myCrops')}</h2>
          <AlertsBell />
        </div>
        <div className="flex flex-col gap-3">
          {crops.map((c: any) => <CropCard key={c.id} c={c} village={village} />)}
          <BigButton variant="secondary" icon={<Plus />} onClick={() => nav('/farm/add')}>{t('farm3.addCrop')}</BigButton>
        </div>
      </>)}
      <div className="text-center mt-6 mb-2"><button onClick={() => nav('/about')} className="min-h-11 px-3 text-[13px] text-muted underline underline-offset-2">{t('about.title')}</button></div>
    </div>
  )
}

export function CropCard({ c, village }: { c: any; village?: string }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const nav = useNavigate()
  const stage = ta ? c.stage_ta : c.stage_en
  const next = c.next_task
  return (
    <Card onClick={() => nav(c.status === 'planned' ? `/farm/crop/${c.id}/plan` : `/farm/crop/${c.id}`)} className="!p-3">
      <div className="flex gap-3 items-start">
        <CropPhoto src={`/crops/${c.crop_id}.jpg`} alt={c.name_en} size={64} />
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="text-[16px] font-semibold text-ink leading-snug">{ta ? c.name_ta : c.name_en}</div>
              <div className="text-[13px] text-muted">{ta ? c.name_en : c.name_ta}</div>
            </div>
            <ChevronRight size={20} strokeWidth={1.75} className="text-muted shrink-0 mt-0.5" />
          </div>
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-muted mt-1">
            <span>{c.acres} {t('farm2.acresUnit')}</span>
            {village && <span className="inline-flex items-center gap-0.5"><MapPin size={14} strokeWidth={1.75} />{village}</span>}
            {c.support_level === 'basic' && <Badge>{t('farm3.basicPlan')}</Badge>}
          </div>
          {c.status === 'active' ? (<>
            <div className="flex items-center justify-between text-[13px] mt-2">
              <span className="font-medium text-ink2">{t('farm3.dayN', { n: c.day })}{stage ? ` · ${stage}` : ''}</span>
            </div>
            <div className="h-1 bg-line rounded-full overflow-hidden mt-1"><div className="h-full bg-primary" style={{ width: `${c.pct}%` }} /></div>
            {next && <div className="text-[14px] text-ink mt-2">{t('farm3.nextTask', { task: ta ? next.text_ta : next.text_en })} <span className="text-muted">· {t('farm3.dueDay', { n: next.day })}</span></div>}
          </>) : <div className="text-[14px] font-medium text-primary mt-2">{t('farm2.planTitle')}</div>}
        </div>
      </div>
    </Card>
  )
}
