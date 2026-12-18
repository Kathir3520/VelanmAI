import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { TrendingUp, TrendingDown, Minus, ChevronDown, ChevronUp, Search, Truck, Star, Pin } from 'lucide-react'
import { api } from '../../lib/api'
import { Card, SectionTitle, Loading, ErrorBox, Badge } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'

interface Hist { date: string; modal: number; min: number; max: number }
interface Market {
  market: string; market_ta?: string; district: string; date: string; modal: number; min: number; max: number
  modal_per_kg: number; min_per_kg: number; max_per_kg: number; change: number; trend: 'rising' | 'falling' | 'steady'; trend_days: number
  distance_km?: number; transport_per_quintal?: number; net_modal?: number; history: Hist[]
}
interface Crop { commodity: string; name_ta?: string; mine: boolean; markets: Market[]; best_market?: string; transport_rs_per_km: number }
interface MandiData { crops: Crop[]; sample: boolean; loaded: boolean; from_village?: { ta: string; en: string }; transport_rs_per_km?: number }

const kg = (q: number) => (q / 100).toFixed(2)
const day = (d: string) => d.slice(8, 10) + '/' + d.slice(5, 7)

/** "Good day to sell?" — from the trend only (code, not AI). */
function sellLine(m: Market) {
  if (m.trend === 'rising' && m.trend_days >= 2) return { key: 'mandi.goodDay', tone: 'text-ink2' }
  if (m.trend === 'falling' && m.trend_days >= 2) return { key: 'mandi.waitDay', tone: 'text-warn-ink' }
  return { key: 'mandi.neutralDay', tone: 'text-muted' }
}

function TrendChip({ m }: { m: Market }) {
  const { t } = useTranslation()
  if (m.trend === 'rising') return <span className="inline-flex items-center gap-1 text-ink2 font-medium"><TrendingUp size={18} /> {t('mandi.rising', { n: m.trend_days })}</span>
  if (m.trend === 'falling') return <span className="inline-flex items-center gap-1 text-warn-ink font-medium"><TrendingDown size={18} /> {t('mandi.falling', { n: m.trend_days })}</span>
  return <span className="inline-flex items-center gap-1 text-muted font-semibold"><Minus size={18} /> {t('mandi.steady')}</span>
}

function Change({ c }: { c: number }) {
  const { t } = useTranslation()
  const cls = c > 0 ? 'text-ink2' : c < 0 ? 'text-warn-ink' : 'text-muted'
  return <span className={`text-[15px] ${cls}`}>{c > 0 ? '▲' : c < 0 ? '▼' : '●'} ₹{kg(Math.abs(c))}/kg {t('mandi.change')}</span>
}

/** 14-day line chart of the usual (modal) price, ₹/kg. */
function TrendChart({ h }: { h: Hist[] }) {
  const { t } = useTranslation()
  if (h.length < 2) return null
  const W = 320, H = 130, P = 30
  const vals = h.flatMap((x) => [x.min, x.max])
  const lo = Math.min(...vals), hi = Math.max(...vals), span = hi - lo || 1
  const x = (i: number) => P + (i * (W - P - 8)) / (h.length - 1)
  const y = (v: number) => 10 + (1 - (v - lo) / span) * (H - 34)
  const line = (k: 'modal' | 'min' | 'max') => h.map((p, i) => `${x(i)},${y(p[k])}`).join(' ')
  return (
    <figure className="mt-2">
      <figcaption className="text-[13px] font-semibold text-muted">{t('mandi.trend')} (₹/kg)</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={t('mandi.trend')}>
        <polygon points={`${line('max')} ${h.map((p, i) => `${x(i)},${y(p.min)}`).reverse().join(' ')}`} className="fill-primary-light" />
        <polyline points={line('modal')} fill="none" className="stroke-primary" strokeWidth="3" strokeLinejoin="round" />
        {[hi, lo].map((v) => <text key={v} x={P - 4} y={y(v) + 4} textAnchor="end" className="fill-muted text-[10px]">{kg(v)}</text>)}
        <text x={x(0)} y={H - 4} className="fill-muted text-[10px]">{day(h[0].date)}</text>
        <text x={x(h.length - 1)} y={H - 4} textAnchor="end" className="fill-muted text-[10px]">{day(h[h.length - 1].date)}</text>
        <circle cx={x(h.length - 1)} cy={y(h[h.length - 1].modal)} r="4" className="fill-primary" />
      </svg>
    </figure>
  )
}

function MarketRow({ m, best, ta, selected, onPick }: { m: Market; best: boolean; ta: boolean; selected: boolean; onPick: () => void }) {
  const { t } = useTranslation()
  return (
    <button onClick={onPick} className={`w-full text-left rounded-xl border p-3 ${selected ? 'border-primary bg-primary-light' : 'border-line bg-white'}`}>
      <div className="flex items-center gap-2">
        <span className="font-semibold text-[16px] flex-1">{(ta && m.market_ta) || m.market}{best && <Star size={16} className="inline ml-1 text-gold fill-gold" />}</span>
        <span className="text-[18px] font-semibold">₹{m.modal_per_kg.toFixed(2)}<span className="text-[13px] font-normal">/kg</span></span>
      </div>
      <div className="text-[13px] text-muted flex flex-wrap gap-x-3">
        <span>{t('mandi.min')} ₹{m.min_per_kg.toFixed(2)}</span><span>{t('mandi.max')} ₹{m.max_per_kg.toFixed(2)}</span>
        <span>₹{m.modal}/{t('mandi.quintal')}</span>
        {m.distance_km != null && <span className="inline-flex items-center gap-1"><Truck size={14} /> {m.distance_km} km · −₹{kg(m.transport_per_quintal!)}/kg</span>}
      </div>
    </button>
  )
}

function CropCard({ c, from }: { c: Crop; from?: { ta: string; en: string } }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const [open, setOpen] = useState(false)
  const best = c.markets.find((m) => m.market === c.best_market) || c.markets[0]
  const [pick, setPick] = useState<string | null>(null)
  if (!best) return null
  const shown = c.markets.find((m) => m.market === pick) || best
  const name = ta ? c.name_ta || c.commodity : c.commodity
  const sell = sellLine(best)
  const mName = (m: Market) => (ta && m.market_ta) || m.market
  const speech = ta
    ? `${name}, ${mName(best)} சந்தையில் கிலோ ${best.modal_per_kg.toFixed(2)} ரூபாய். ${t(sell.key)}. ${t('mandi.sampleLabel')}`
    : `${name} at ${best.market} market: ${best.modal_per_kg.toFixed(2)} rupees per kg. ${t(sell.key)}. ${t('mandi.sampleLabel')}`

  return (
    <Card>
      <button className="w-full text-left" onClick={() => setOpen(!open)} aria-expanded={open}>
        <div className="flex items-center gap-2">
          <span className="text-[16px] font-semibold flex-1">{name}{c.mine && <Pin size={16} className="inline ml-1 text-muted" />}</span>
          {open ? <ChevronUp /> : <ChevronDown />}
        </div>
        <div className="flex items-baseline gap-2 mt-1">
          <span className="text-[28px] font-semibold">₹{best.modal_per_kg.toFixed(2)}</span><span className="text-[16px]">/kg</span>
          <span className="text-[13px] text-muted">({mName(best)})</span>
        </div>
        <div className="flex flex-wrap gap-x-4 gap-y-1 mt-1"><Change c={best.change} /><TrendChip m={best} /></div>
        {c.mine && <div className={`mt-1 text-[16px] font-semibold ${sell.tone}`}>{t(sell.key)}</div>}
      </button>
      <div className="mt-2 flex items-center gap-2 flex-wrap">
        <ListenButton text={speech} compact />
        <Badge tone="gold">{t('app.sample')}</Badge>
        <span className="text-xs text-muted">{day(best.date)}</span>
      </div>
      {open && (
        <div className="mt-3 border-t pt-3">
          {best.distance_km != null && (
            <div className="bg-gold-light rounded-xl p-3 text-[15px]">
              <div className="font-semibold flex items-center gap-1"><Star size={16} className="text-gold fill-gold" /> {t('mandi.bestMarket')}: {mName(best)}</div>
              <div>₹{kg(best.modal)} − ₹{kg(best.transport_per_quintal!)} {t('mandi.transport')} = <b>₹{kg(best.net_modal!)}/kg</b></div>
              <div className="text-xs text-muted mt-1">{t('mandi.transportNote', { rate: c.transport_rs_per_km })}{from ? ` · ${t('mandi.from', { v: ta ? from.ta : from.en })}` : ''}</div>
            </div>
          )}
          <TrendChart h={shown.history} />
          <div className="text-[13px] text-center text-muted">{mName(shown)}</div>
          <div className="font-semibold mt-3 mb-1">{t('mandi.markets')}</div>
          <div className="space-y-2">
            {c.markets.map((m) => <MarketRow key={m.market} m={m} ta={ta} best={m.market === c.best_market} selected={m.market === shown.market} onPick={() => setPick(m.market)} />)}
          </div>
        </div>
      )}
    </Card>
  )
}

export function MandiScreen() {
  const { t } = useTranslation()
  const q = useQuery({ queryKey: ['mandi'], queryFn: () => api<MandiData>('/mandi'), staleTime: 5 * 60_000 })
  const [search, setSearch] = useState('')
  const [district, setDistrict] = useState('')
  const districts = useMemo(() => [...new Set((q.data?.crops || []).flatMap((c) => c.markets.map((m) => m.district)))].sort(), [q.data])

  if (q.isLoading) return <Loading />
  if (q.isError) return <div className="mt-6"><ErrorBox onRetry={() => q.refetch()} /></div>
  const d = q.data!
  if (!d.loaded) return <Card className="mt-4">{t('app.dataNotLoaded')}</Card>

  const filt = (c: Crop) => ({ ...c, markets: district ? c.markets.filter((m) => m.district === district) : c.markets,
    best_market: district ? [...c.markets.filter((m) => m.district === district)].sort((a, b) => (b.net_modal ?? b.modal) - (a.net_modal ?? a.modal))[0]?.market : c.best_market })
  const mine = d.crops.filter((c) => c.mine).map(filt)
  const s = search.trim().toLowerCase()
  const others = d.crops.filter((c) => !c.mine).filter((c) => !s || c.commodity.toLowerCase().includes(s) || (c.name_ta || '').includes(search.trim())).map(filt)

  return (
    <div className="pb-6">
      <h1 className="text-[20px] font-semibold text-ink mt-1">{t('mandi.title')}</h1>
      <div className="mt-2 rounded-xl bg-gold-light border border-gold px-3 py-2 text-[15px] font-semibold text-[#7a5200]">{t('mandi.sampleLabel')}</div>

      {mine.length > 0 && (<>
        <SectionTitle>{t('mandi.myCrops')}</SectionTitle>
        <div className="space-y-3">{mine.map((c) => <CropCard key={c.commodity + district} c={c} from={d.from_village} />)}</div>
      </>)}

      <SectionTitle>{mine.length ? t('mandi.allCrops') : t('mandi.title')}</SectionTitle>
      <div className="flex flex-col gap-2 mb-3">
        <label className="flex items-center gap-2 min-h-11 rounded-lg border border-line bg-white px-3 focus-within:border-primary">
          <Search size={18} className="text-muted" />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder={t('mandi.search')} className="flex-1 min-w-0 text-[16px] outline-none bg-transparent" />
        </label>
        <select value={district} onChange={(e) => setDistrict(e.target.value)} aria-label={t('mandi.allDistricts')}
          className="min-h-12 w-full rounded-xl border border-line bg-white px-2 text-[15px]">
          <option value="">{t('mandi.allDistricts')}</option>
          {districts.map((x) => <option key={x} value={x}>{x}</option>)}
        </select>
      </div>
      <div className="space-y-3">
        {others.map((c) => <CropCard key={c.commodity + district} c={c} from={d.from_village} />)}
        {others.length === 0 && <p className="text-muted text-center">{t('mandi.noCrop')}</p>}
      </div>
    </div>
  )
}
