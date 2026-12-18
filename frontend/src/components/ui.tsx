import type { ReactNode, ButtonHTMLAttributes } from 'react'
import { useTranslation } from 'react-i18next'
import { AlertTriangle, Loader2, RotateCcw, WifiOff, ExternalLink } from 'lucide-react'
import { useEffect, useState } from 'react'

type Variant = 'primary' | 'secondary' | 'danger' | 'ghost' | 'gold'
const variants: Record<Variant, string> = {
  primary: 'bg-primary text-white hover:brightness-110',
  secondary: 'bg-white text-primary border-2 border-primary',
  danger: 'bg-danger text-white',
  ghost: 'bg-transparent text-primary',
  gold: 'bg-gold text-ink',
}

export function BigButton({ icon, children, variant = 'primary', className = '', ...p }:
  ButtonHTMLAttributes<HTMLButtonElement> & { icon?: ReactNode; variant?: Variant }) {
  return (
    <button {...p} className={`min-h-14 w-full rounded-2xl px-5 py-3 text-lg font-semibold flex items-center justify-center gap-3 transition active:scale-[.98] disabled:opacity-50 ${variants[variant]} ${className}`}>
      {icon}{children}
    </button>
  )
}

export function SmallButton({ icon, children, variant = 'secondary', className = '', ...p }:
  ButtonHTMLAttributes<HTMLButtonElement> & { icon?: ReactNode; variant?: Variant }) {
  return (
    <button {...p} className={`min-h-12 rounded-xl px-4 py-2 text-base font-semibold inline-flex items-center justify-center gap-2 transition active:scale-[.98] disabled:opacity-50 ${variants[variant]} ${className}`}>
      {icon}{children}
    </button>
  )
}

export function Card({ children, className = '', tone, onClick }: { children: ReactNode; className?: string; tone?: 'red' | 'yellow' | 'green' | 'gold'; onClick?: () => void }) {
  const toneCls = tone === 'red' ? 'border-l-8 border-danger bg-danger-light' : tone === 'yellow' ? 'border-l-8 border-warn bg-warn-light'
    : tone === 'green' ? 'border-l-8 border-ok bg-primary-light' : tone === 'gold' ? 'bg-gold-light' : 'bg-white'
  return <div onClick={onClick} className={`rounded-[16px] shadow-sm p-4 fade-in ${toneCls} ${onClick ? 'cursor-pointer active:scale-[.99]' : ''} ${className}`}>{children}</div>
}

export function SectionTitle({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return <div className="flex items-center justify-between mt-6 mb-2"><h2 className="text-xl font-bold text-primary">{children}</h2>{right}</div>
}

export function StepProgress({ n, total }: { n: number; total: number }) {
  const { t } = useTranslation()
  return (
    <div className="mb-4">
      <div className="text-base text-muted mb-1">{t('app.step', { n, total })}</div>
      <div className="h-2 bg-primary-light rounded-full overflow-hidden"><div className="h-full bg-primary transition-all" style={{ width: `${(n / total) * 100}%` }} /></div>
    </div>
  )
}

export function Loading({ text }: { text?: string }) {
  const { t } = useTranslation()
  return <div className="flex items-center gap-3 text-muted p-6 justify-center"><Loader2 className="animate-spin" /> {text || t('app.loading')}</div>
}

export function ErrorBox({ onRetry, text }: { onRetry?: () => void; text?: string }) {
  const { t } = useTranslation()
  return (
    <Card tone="red" className="flex flex-col gap-3">
      <div className="flex gap-2 items-start"><AlertTriangle className="text-danger shrink-0" /> {text || t('app.errorGeneric')}</div>
      {onRetry && <SmallButton icon={<RotateCcw size={18} />} onClick={onRetry}>{t('app.retry')}</SmallButton>}
    </Card>
  )
}

export function Badge({ children, tone = 'gray' }: { children: ReactNode; tone?: 'gray' | 'gold' | 'red' | 'green' }) {
  const c = tone === 'gold' ? 'bg-gold-light text-[#7a5200] border-gold' : tone === 'red' ? 'bg-danger-light text-danger border-danger'
    : tone === 'green' ? 'bg-primary-light text-primary border-primary' : 'bg-gray-100 text-muted border-gray-300'
  return <span className={`inline-flex items-center text-sm px-2 py-0.5 rounded-full border ${c}`}>{children}</span>
}

export function UnverifiedBadge({ verified, sample }: { verified?: string | boolean; sample?: boolean }) {
  const { t } = useTranslation()
  if (verified === true || verified === 'yes') return null
  return <Badge tone="gold">{sample ? t('app.sample') : t('app.unverified')}</Badge>
}

export function SampleBadge() {
  const { t } = useTranslation()
  return <Badge tone="gold">{t('app.sample')}</Badge>
}

export function SourceLink({ url, label }: { url?: string; label?: string }) {
  const { t } = useTranslation()
  if (!url) return null
  return (
    <a href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sm text-primary underline break-all">
      <ExternalLink size={14} /> {t('app.source')}: {label || new URL(url, location.href).hostname}
    </a>
  )
}

export function OfflineBanner() {
  const { t } = useTranslation()
  const [off, setOff] = useState(!navigator.onLine)
  useEffect(() => {
    const on = () => setOff(false), offf = () => setOff(true)
    addEventListener('online', on); addEventListener('offline', offf)
    return () => { removeEventListener('online', on); removeEventListener('offline', offf) }
  }, [])
  if (!off) return null
  return <div className="bg-ink text-white text-base px-4 py-2 flex gap-2 items-center"><WifiOff size={18} /> {t('app.offline')}</div>
}

export function ChoiceGrid<T extends string>({ options, value, onPick, cols = 1 }: { options: { value: T; label: string; icon?: ReactNode }[]; value?: T | null; onPick: (v: T) => void; cols?: number }) {
  return (
    <div className={`grid gap-3 ${cols === 2 ? 'grid-cols-2' : 'grid-cols-1'}`}>
      {options.map((o) => (
        <button key={o.value} onClick={() => onPick(o.value)}
          className={`min-h-14 rounded-2xl px-4 py-3 text-lg font-semibold border-2 flex items-center gap-3 text-left transition active:scale-[.98] ${value === o.value ? 'bg-primary text-white border-primary' : 'bg-white border-gray-200 text-ink'}`}>
          {o.icon}{o.label}
        </button>
      ))}
    </div>
  )
}

/** Small notice while the backend is still loading the AI and speech models (after a restart). Hidden once ready. */
export function ReadyBanner() {
  const { t } = useTranslation()
  const [ready, setReady] = useState(true)
  useEffect(() => {
    let stop = false, timer: number | undefined
    const check = async () => {
      try {
        const r = await fetch('/api/health', { cache: 'no-store' })
        const d = await r.json()
        if (stop) return
        setReady(!!d.ready)
        if (!d.ready) timer = window.setTimeout(check, 2000)
      } catch { /* offline: the offline banner covers it */ }
    }
    check()
    return () => { stop = true; clearTimeout(timer) }
  }, [])
  if (ready) return null
  return (
    <div role="status" className="bg-warn-light text-ink text-base px-4 py-2 flex gap-2 items-center">
      <span className="inline-block w-4 h-4 rounded-full border-2 border-warn border-t-transparent animate-spin" aria-hidden /> {t('app.gettingReady')}
    </div>
  )
}
