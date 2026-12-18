import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { useApp, type Lang } from '../../lib/store'

export function LanguageScreen() {
  const { i18n } = useTranslation()
  const setLanguage = useApp((s) => s.setLanguage)
  const nav = useNavigate()
  const choose = (l: Lang) => { i18n.changeLanguage(l); setLanguage(l); nav('/farm') }
  return (
    <div className="min-h-full max-w-[480px] mx-auto flex flex-col items-center justify-center gap-6 p-6 bg-bg">
      <img src="/favicon.svg" alt="" className="w-24 h-24" />
      <h1 className="text-[20px] font-semibold text-primary text-center">உழவன் துணை<br /><span className="text-[16px] text-muted">Farm Helper</span></h1>
      <p className="text-center text-[16px]">மொழியைத் தேர்ந்தெடுங்கள் / Choose language</p>
      <button onClick={() => choose('ta')} className="w-full min-h-20 rounded-xl bg-primary text-white text-[28px] font-semibold  active:scale-95">தமிழ்</button>
      <button onClick={() => choose('en')} className="w-full min-h-20 rounded-xl bg-white border border-primary text-primary text-[28px] font-semibold  active:scale-95">English</button>
    </div>
  )
}
