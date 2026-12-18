import type { ReactNode, ButtonHTMLAttributes } from 'react'
import { useTranslation } from 'react-i18next'
import { AlertTriangle, Loader2, RotateCcw, WifiOff, ExternalLink } from 'lucide-react'
import { useEffect, useState } from 'react'

type Variant = 'primary' | 'secondary' | 'danger' | 'ghost' | 'gold'
const variants: Record<Variant, string> = {
  primary: 'bg-primary text-white hover:brightness-110',
  secondary: 'bg-white text-ink border border-line hover:bg-surface2',
  danger: 'bg-danger text-white',
  ghost: 'bg-transparent text-primary hover:bg-surface2',
  gold: 'bg-gold text-ink',
}

/** Full-width button: 44 px tall, 15 px text. Use one primary button per screen. */
export function BigButton({ icon, children, variant = 'primary', className = '', ...p }:
  ButtonHTMLAttributes<HTMLButtonElement> & { icon?: ReactNode; variant?: Variant }) {
  return (
    <button {...p} className={`min-h-11 w-full rounded-lg px-4 py-2 text-[15px] font-medium flex items-center justify-center gap-2 transition active:scale-[.99] disabled:opacity-50 [&_svg]:size-5 [&_svg]:stroke-[1.75] ${variants[variant]} ${className}`}>
      {icon}{children}
    </button>
  )
}

export function SmallButton({ icon, children, variant = 'secondary', className = '', ...p }:
  ButtonHTMLAttributes<HTMLButtonElement> & { icon?: ReactNode; variant?: Variant }) {
  return (
    <button {...p} className={`min-h-11 rounded-lg px-3 py-1.5 text-[14px] font-medium inline-flex items-center justify-center gap-1.5 transition active:scale-[.99] disabled:opacity-50 [&_svg]:size-[18px] [&_svg]:stroke-[1.75] ${variants[variant]} ${className}`}>
      {icon}{children}
    </button>
  )
}

/** White card, 1 px border, 12 px radius. Tones add a thin coloured left edge only. */
export function Card({ children, className = '', tone, onClick }: { children: ReactNode; className?: string; tone?: 'red' | 'yellow' | 'green' | 'gold'; onClick?: () => void }) {
  const toneCls = tone === 'red' ? 'border-l-[3px] border-l-danger' : tone === 'yellow' || tone === 'gold' ? 'border-l-[3px] border-l-gold'
    : tone === 'green' ? 'border-l-[3px] border-l-primary' : ''
  return <div onClick={onClick} className={`bg-white border border-line rounded-xl p-4 ${toneCls} ${onClick ? 'cursor-pointer active:bg-surface2' : ''} ${className}`}>{children}</div>
}

export function SectionTitle({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return <div className="flex items-center justify-between mt-5 mb-2"><h2 className="text-[16px] font-semibold text-ink">{children}</h2>{right}</div>
}

export function PageTitle({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return <div className="flex items-center justify-between gap-2 mb-3"><h1 className="text-[20px] font-semibold text-ink leading-snug">{children}</h1>{right}</div>
}

export function StepProgress({ n, total }: { n: number; total: number }) {
  const { t } = useTranslation()
  return (
    <div className="mb-4">
      <div className="text-[13px] text-muted mb-1">{t('app.step', { n, total })}</div>
      <div className="h-1 bg-line rounded-full overflow-hidden"><div className="h-full bg-primary transition-all" style={{ width: `${(n / total) * 100}%` }} /></div>
    </div>
  )
}

export function Loading({ text }: { text?: string }) {
  const { t } = useTranslation()
  return <div className="flex items-center gap-2 text-muted text-[15px] p-6 justify-center"><Loader2 size={20} className="animate-spin" /> {text || t('app.loading')}</div>
}

export function ErrorBox({ onRetry, text }: { onRetry?: () => void; text?: string }) {
  const { t } = useTranslation()
  return (
    <Card tone="red" className="flex flex-col gap-3">
      <div className="flex gap-2 items-start text-[15px]"><AlertTriangle size={20} strokeWidth={1.75} className="text-danger shrink-0" /> {text || t('app.errorGeneric')}</div>
      {onRetry && <SmallButton icon={<RotateCcw />} onClick={onRetry}>{t('app.retry')}</SmallButton>}
    </Card>
  )
}

export function Badge({ children, tone = 'gray' }: { children: ReactNode; tone?: 'gray' | 'gold' | 'red' | 'green' }) {
  const c = tone === 'gold' ? 'bg-gold-light text-warn-ink' : tone === 'red' ? 'bg-danger-light text-danger'
    : tone === 'green' ? 'bg-primary-light text-primary' : 'bg-surface2 text-muted'
  return <span className={`inline-flex items-center text-[12px] font-medium px-2 py-0.5 rounded-md ${c}`}>{children}</span>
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
    <a href={url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-[13px] text-muted underline decoration-line underline-offset-2 break-all">
      <ExternalLink size={14} strokeWidth={1.75} /> {t('app.source')}: {label || new URL(url, location.href).hostname}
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
  return <div className="bg-ink text-white text-[13px] px-4 py-2 flex gap-2 items-center"><WifiOff size={16} /> {t('app.offline')}</div>
}

export function ChoiceGrid<T extends string>({ options, value, onPick, cols = 1 }: { options: { value: T; label: string; icon?: ReactNode }[]; value?: T | null; onPick: (v: T) => void; cols?: number }) {
  return (
    <div className={`grid gap-3 ${cols === 2 ? 'grid-cols-2' : 'grid-cols-1'}`}>
      {options.map((o) => (
        <button key={o.value} onClick={() => onPick(o.value)}
          className={`min-h-12 rounded-lg px-4 py-2.5 text-[15px] font-medium border flex items-center gap-3 text-left transition ${value === o.value ? 'bg-primary-light text-primary border-primary' : 'bg-white border-line text-ink'}`}>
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
    <div role="status" className="bg-gold-light text-ink text-[13px] px-4 py-2 flex gap-2 items-center">
      <span className="inline-block w-3.5 h-3.5 rounded-full border-2 border-gold border-t-transparent animate-spin" aria-hidden /> {t('app.gettingReady')}
    </div>
  )
}
