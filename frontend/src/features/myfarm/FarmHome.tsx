import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { Plus, Sprout, ChevronRight } from 'lucide-react'
import { BigButton, Card, ErrorBox, Loading, SectionTitle } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'
import { useProfile } from './hooks'
import { SchemesCard } from './SchemesCard'
import { AlertsList } from './AlertsList'

export function FarmHome() {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const nav = useNavigate()
  const q = useProfile()
  if (q.isLoading) return <Loading />
  if (q.isError) return <ErrorBox onRetry={() => q.refetch()} />
  const crops = q.data.crops || []
  if (!crops.length) {
    return (
      <div className="fade-in">
        <Card className="text-center mt-4 flex flex-col items-center gap-3 py-8">
          <Sprout size={56} className="text-primary" />
          <h1 className="text-2xl font-bold">{t('farm.setupTitle')}</h1>
          <p>{t('farm.setupIntro')}</p>
          <ListenButton text={`${t('farm.setupTitle')}. ${t('farm.setupIntro')}`} />
          <BigButton icon={<Plus />} onClick={() => nav('/farm/setup')}>{t('farm.startSetup')}</BigButton>
        </Card>
        <SchemesCard />
      </div>
    )
  }
  return (
    <div className="fade-in">
      <AlertsList />
      <SectionTitle>{t('farm.title')}</SectionTitle>
      <div className="flex flex-col gap-3">
        {crops.map((c: any) => (
          <Card key={c.id} onClick={() => nav(c.status === 'planned' ? `/farm/crop/${c.id}/plan` : `/farm/crop/${c.id}`)}>
            <div className="flex justify-between items-center gap-2">
              <div className="flex-1">
                <div className="text-xl font-bold">🌾 {ta ? c.name_ta : c.name_en} · {c.variety}</div>
                <div className="text-base text-muted">{c.acres} {t('farm2.acresUnit')} · {q.data.profile && (q.data.profile.village)}</div>
                {c.status === 'active' ? (<>
                  <div className="font-semibold text-primary mt-1">{t('farm2.dayStage', { day: c.day, stage: t(`stage.${c.stage}`) })}</div>
                  <div className="h-3 bg-primary-light rounded-full overflow-hidden mt-1"><div className="h-full bg-gold" style={{ width: `${c.pct}%` }} /></div>
                  {c.today_tasks.slice(0, 2).map((x: any) => <div key={x.id} className="mt-2 text-base">• <b>{x.status === 'late_ok' ? t('farm.lateOk') : t('farm.doNow')}:</b> {ta ? x.text_ta : x.text_en}</div>)}
                </>) : <div className="font-semibold text-warn mt-1">{t('farm2.planTitle')} →</div>}
              </div>
              <ChevronRight className="text-muted" />
            </div>
          </Card>
        ))}
        <BigButton variant="secondary" icon={<Plus />} onClick={() => nav('/farm/setup')}>{t('farm.addCrop')}</BigButton>
      </div>
      <SchemesCard />
    </div>
  )
}
