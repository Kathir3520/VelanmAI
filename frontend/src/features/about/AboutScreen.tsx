import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, ExternalLink } from 'lucide-react'
import { Card, PageTitle } from '../../components/ui'
import { useApp } from '../../lib/store'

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
        <VoiceSetting />
      </div>
    </div>
  )
}

/** Optional online speech (Chrome Web Speech, ta-IN). Off by default: the local speech model is always the default. */
function VoiceSetting() {
  const { t } = useTranslation()
  const on = useApp((s) => s.webSpeech)
  const setOn = useApp((s) => s.setWebSpeech)
  const supported = !!((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition)
  return (
    <Card>
      <h2 className="text-[16px] font-semibold mb-2">{t('settings.title')}</h2>
      <label className="flex items-start gap-3 min-h-11 cursor-pointer">
        <input type="checkbox" role="switch" checked={on} disabled={!supported} onChange={(e) => setOn(e.target.checked)} className="mt-1 w-5 h-5 accent-[var(--color-primary)]" />
        <span>
          <span className="block text-[15px] text-ink">{t('settings.webSpeech')}</span>
          <span className="block text-[13px] text-muted mt-0.5">{t('settings.webSpeechNote')}</span>
        </span>
      </label>
    </Card>
  )
}
