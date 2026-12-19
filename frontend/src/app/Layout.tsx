import { NavLink, Outlet, useNavigate, useLocation } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { Sprout, MessageCircle, CloudSun, IndianRupee, ShieldCheck, Languages, Landmark } from 'lucide-react'
import { useRef } from 'react'
import { OfflineBanner, ReadyBanner } from '../components/ui'
import { useApp } from '../lib/store'
import { DemoPanel } from './DemoPanel'

export function ClaimButton() {
  const { t } = useTranslation()
  const nav = useNavigate()
  return (
    <button onClick={() => nav('/claim')} aria-label={t('claim.button')} className="min-h-11 flex items-center">
      <span className="bg-danger text-white rounded-full h-9 px-3 flex items-center gap-1.5 text-[13px] font-semibold"><ShieldCheck size={18} strokeWidth={1.75} />{t('claim.pill')}</span>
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
    <div onPointerDown={down} onPointerUp={up} onPointerLeave={up} onContextMenu={(e) => e.preventDefault()} aria-label={t('app.name')} className="flex items-center gap-1.5 select-none touch-none min-w-0">
      <img src="/logo.png" alt="" width={34} height={34} className="w-[34px] h-[34px] object-contain shrink-0" draggable={false} />
      <span aria-hidden className="font-bold text-ink text-[18px] leading-none tracking-tight whitespace-nowrap">
        Velanm<span className="bg-linear-to-r from-[#7CB518] to-primary bg-clip-text text-transparent">AI</span>
      </span>
    </div>
  )
}

export function LangToggle() {
  const { t, i18n } = useTranslation()
  const setLanguage = useApp((s) => s.setLanguage)
  const toggle = () => { const l = i18n.language === 'ta' ? 'en' : 'ta'; i18n.changeLanguage(l); setLanguage(l) }
  return (
    <button onClick={toggle} className="min-h-11 px-2 rounded-lg text-ink2 font-medium flex items-center gap-1 text-[13px]">
      <Languages size={18} strokeWidth={1.75} /> {t('app.languageButton')}
    </button>
  )
}

const tabs = [
  { to: '/farm', icon: Sprout, key: 'nav.farm' },
  { to: '/ask', icon: MessageCircle, key: 'nav.ask' },
  { to: '/weather', icon: CloudSun, key: 'nav.weather' },
  { to: '/mandi', icon: IndianRupee, key: 'nav.mandi' },
  { to: '/schemes', icon: Landmark, key: 'nav.schemes' },
]

export function Layout() {
  const { t } = useTranslation()
  const loc = useLocation()
  const fullHeight = loc.pathname.startsWith('/ask') || loc.pathname.startsWith('/claim')
  return (
    <div className={`max-w-[480px] mx-auto flex flex-col bg-bg relative ${fullHeight ? 'h-[100dvh]' : 'min-h-full'}`}>
      <header className="sticky top-0 z-20 bg-white/95 backdrop-blur border-b border-line px-3 py-1 flex items-center justify-between gap-2 no-print">
        <Logo />
        <div className="flex items-center gap-1"><LangToggle /><ClaimButton /></div>
      </header>
      <OfflineBanner />
      <ReadyBanner />
      <main className={`flex-1 px-4 ${fullHeight ? 'pb-[72px] min-h-0 flex flex-col' : 'pb-28 pt-3'}`}><Outlet /></main>
      <nav className="fixed bottom-0 left-0 right-0 z-20 no-print">
        <div className="max-w-[480px] mx-auto bg-white border-t border-line grid grid-cols-5">
          {tabs.map(({ to, icon: Icon, key }) => (
            <NavLink key={to} to={to} className={({ isActive }) => `min-h-14 py-1.5 flex flex-col items-center justify-center gap-0.5 text-[12px] ${isActive ? 'text-primary font-semibold' : 'text-muted font-medium'}`}>
              <Icon size={22} strokeWidth={1.75} /> <span className="leading-tight text-center">{t(key)}</span>
            </NavLink>
          ))}
        </div>
      </nav>
      <DemoPanel />
    </div>
  )
}
