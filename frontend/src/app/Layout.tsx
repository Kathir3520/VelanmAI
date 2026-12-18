import { NavLink, Outlet, useNavigate, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Sprout, MessageCircle, CloudSun, IndianRupee, Siren, Languages } from 'lucide-react'
import { useRef } from 'react'
import { OfflineBanner, ReadyBanner } from '../components/ui'
import { useApp } from '../lib/store'
import { DemoPanel } from './DemoPanel'

export function ClaimButton() {
  const { t } = useTranslation()
  const nav = useNavigate()
  return (
    <button onClick={() => nav('/claim')} className="bg-danger text-white rounded-full px-4 min-h-12 flex items-center gap-2 font-bold shadow-md active:scale-95">
      <Siren size={20} /> <span className="text-sm leading-tight">{t('claim.button')}</span>
    </button>
  )
}

function Logo() {
  const { t } = useTranslation()
  const setDemoOpen = useApp((s) => s.setDemoOpen)
  const timer = useRef<number | undefined>(undefined)
  // Hidden demo controls: long-press the logo for 1 second.
  const down = () => { timer.current = window.setTimeout(() => setDemoOpen(true), 1000) }
  const up = () => clearTimeout(timer.current)
  return (
    <div onPointerDown={down} onPointerUp={up} onPointerLeave={up} onContextMenu={(e) => e.preventDefault()} className="flex items-center gap-2 select-none touch-none">
      <img src="/favicon.svg" alt="" className="w-9 h-9" draggable={false} />
      <span className="font-bold text-primary text-lg leading-tight">{t('app.name')}</span>
    </div>
  )
}

export function LangToggle() {
  const { t, i18n } = useTranslation()
  const setLanguage = useApp((s) => s.setLanguage)
  const toggle = () => { const l = i18n.language === 'ta' ? 'en' : 'ta'; i18n.changeLanguage(l); setLanguage(l) }
  return (
    <button onClick={toggle} className="min-h-12 px-3 rounded-full border-2 border-primary text-primary font-semibold flex items-center gap-1 text-sm">
      <Languages size={18} /> {t('app.languageButton')}
    </button>
  )
}

const tabs = [
  { to: '/farm', icon: Sprout, key: 'nav.farm' },
  { to: '/ask', icon: MessageCircle, key: 'nav.ask' },
  { to: '/weather', icon: CloudSun, key: 'nav.weather' },
  { to: '/mandi', icon: IndianRupee, key: 'nav.mandi' },
]

export function Layout() {
  const { t } = useTranslation()
  const loc = useLocation()
  const fullHeight = loc.pathname.startsWith('/ask') || loc.pathname.startsWith('/claim')
  return (
    <div className={`max-w-[480px] mx-auto flex flex-col bg-bg relative ${fullHeight ? 'h-[100dvh]' : 'min-h-full'}`}>
      <header className="sticky top-0 z-20 bg-bg/95 backdrop-blur border-b border-gray-200 px-3 py-2 flex items-center justify-between gap-2 no-print">
        <Logo />
        <div className="flex items-center gap-2"><LangToggle /><ClaimButton /></div>
      </header>
      <OfflineBanner />
      <ReadyBanner />
      <main className={`flex-1 px-4 ${fullHeight ? 'pb-[84px] min-h-0 flex flex-col' : 'pb-28 pt-3'}`}><Outlet /></main>
      <nav className="fixed bottom-0 left-0 right-0 z-20 no-print">
        <div className="max-w-[480px] mx-auto bg-white border-t border-gray-200 grid grid-cols-4">
          {tabs.map(({ to, icon: Icon, key }) => (
            <NavLink key={to} to={to} className={({ isActive }) => `min-h-16 flex flex-col items-center justify-center gap-0.5 text-sm font-semibold ${isActive ? 'text-primary bg-primary-light' : 'text-muted'}`}>
              <Icon size={24} /> <span className="leading-tight text-center">{t(key)}</span>
            </NavLink>
          ))}
        </div>
      </nav>
      <DemoPanel />
    </div>
  )
}
