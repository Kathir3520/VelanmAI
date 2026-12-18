import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, ExternalLink } from 'lucide-react'
import { Card, PageTitle } from '../../components/ui'

/** About: how the app works (the only screen that mentions AI), data sources and photo credits. */
export function AboutScreen() {
  const { t } = useTranslation()
  const nav = useNavigate()
  return (
    <div>
      <button onClick={() => nav(-1)} className="min-h-11 -ml-1 flex items-center gap-1 text-[15px] text-ink2"><ArrowLeft size={20} strokeWidth={1.75} /> {t('app.back')}</button>
      <PageTitle>{t('about.title')}</PageTitle>
      <div className="flex flex-col gap-3">
        <Card><h2 className="text-[16px] font-semibold mb-1">{t('about.howTitle')}</h2><p className="text-[14px] text-ink2">{t('about.how')}</p></Card>
        <Card><h2 className="text-[16px] font-semibold mb-1">{t('about.dataTitle')}</h2><p className="text-[14px] text-ink2">{t('about.data')}</p></Card>
        <Card>
          <h2 className="text-[16px] font-semibold mb-1">{t('farm3.photoCredit')}</h2>
          <p className="text-[14px] text-ink2 mb-2">{t('about.photos')}</p>
          <a href="/crops/CREDITS.md" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[14px] text-primary underline"><ExternalLink size={16} strokeWidth={1.75} />{t('about.creditsLink')}</a>
        </Card>
        <Card><p className="text-[14px] text-ink2">{t('about.help')}</p></Card>
      </div>
    </div>
  )
}
