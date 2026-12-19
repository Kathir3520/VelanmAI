import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { TrendingUp, TrendingDown, Minus, ChevronDown, ChevronUp, Search, Truck, Star, Pin, X, Plus } from 'lucide-react'
import { api } from '../../lib/api'
import { Card, Loading, ErrorBox } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'

interface Hist { date: string; modal: number; min: number; max: number }
interface Market {
  market: string; market_ta?: string; district: string; date: string; modal: number; min: number; max: number
  modal_per_kg: number; min_per_kg: number; max_per_kg: number; change: number; trend: 'rising' | 'falling' | 'steady'; trend_days: number
  distance_km?: number; transport_per_quintal?: number; net_modal?: number; history: Hist[]
}
interface Crop {
  commodity: string; name_ta?: string | null; name_en?: string; crop_ids: string[]; mine: boolean; no_price: boolean
  markets: Market[]; best_market?: string; transport_rs_per_km: number
}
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

const NONE: Crop[] = []
const cropName = (c: Crop, ta: boolean) => (ta ? c.name_ta : c.name_en) || c.name_en || c.commodity

/** A crop the app knows but the price file has no rows for: say so (never a made-up price). */
function NoPriceCard({ c }: { c: Crop }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  return (
    <Card>
      <div className="flex items-center gap-2">
        <span className="text-[16px] font-semibold flex-1">{cropName(c, ta)}{c.mine && <Pin size={16} className="inline ml-1 text-muted" />}</span>
      </div>
      <div className="text-[14px] text-muted mt-1">{t('mandi.noPrice')}</div>
    </Card>
  )
}

function CropCard({ c, from, startOpen = false }: { c: Crop; from?: { ta: string; en: string }; startOpen?: boolean }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const [open, setOpen] = useState(startOpen)
  const best = c.markets.find((m) => m.market === c.best_market) || c.markets[0]
  const [pick, setPick] = useState<string | null>(null)
  if (!best) return <NoPriceCard c={c} />
  const shown = c.markets.find((m) => m.market === pick) || best
  const name = cropName(c, ta)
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
      {/* Owner's decision (R4): no per-card "Sample data" tag or date here; the banner at the top of the page still says Sample data. */}
      <div className="mt-2 flex items-center gap-2 flex-wrap">
        <ListenButton text={speech} compact />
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

/** Two tabs at the top, styled like the day strip on the crop page: My crops | All crops. */
function Tabs({ tab, setTab, mine, all }: { tab: 'mine' | 'all'; setTab: (x: 'mine' | 'all') => void; mine: number; all: number }) {
  const { t } = useTranslation()
  const btn = (id: 'mine' | 'all', label: string, n: number) => (
    <button role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
      className={`flex-1 min-h-12 px-3 rounded-xl border text-[15px] leading-tight ${tab === id ? 'bg-primary text-white border-primary font-semibold' : 'bg-white border-line text-ink2 font-medium'}`}>
      {label} <span className={tab === id ? 'text-white/80' : 'text-muted'}>({n})</span>
    </button>)
  return <div role="tablist" aria-label={t('mandi.title')} className="flex gap-2 mt-3">{btn('mine', t('mandi.myCrops'), mine)}{btn('all', t('mandi.allCrops'), all)}</div>
}

/** Crops matching the typed text: the Add crop search (/farm/crop-search: Tamil, English, Tanglish, typos) + plain name match. */
function useCropMatches(crops: Crop[], text: string) {
  const s = text.trim()
  const found = useQuery({ queryKey: ['crop-search', s], queryFn: () => api<{ items: { crop_id: string }[] }>(`/farm/crop-search?q=${encodeURIComponent(s)}`),
    enabled: s.length > 0, staleTime: Infinity })
  return useMemo(() => {
    if (!s) return crops
    const ids = (found.data?.items || []).map((x) => x.crop_id)
    const byId = ids.map((id) => crops.find((c) => c.crop_ids.includes(id))).filter(Boolean) as Crop[]
    const plain = crops.filter((c) => [c.commodity, c.name_en || '', c.name_ta || ''].some((n) => n.toLowerCase().includes(s.toLowerCase())))
    return [...new Set([...byId, ...plain])]
  }, [found.data, crops, s])
}

/** Search box with a suggestion list while typing. */
function CropSearch({ sugg, value, setValue, onPick }: { sugg: Crop[]; value: string; setValue: (v: string) => void; onPick: (c: Crop) => void }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const [focus, setFocus] = useState(false)
  const s = value.trim()
  return (
    <div className="relative">
      <label className="flex items-center gap-2 min-h-12 rounded-xl border border-line bg-white px-3 focus-within:border-primary">
        <Search size={18} className="text-muted" />
        <input value={value} onChange={(e) => setValue(e.target.value)} onFocus={() => setFocus(true)} onBlur={() => setTimeout(() => setFocus(false), 150)}
          placeholder={t('mandi.search')} aria-autocomplete="list" className="flex-1 min-w-0 text-[16px] outline-none bg-transparent" />
        {value && <button onClick={() => setValue('')} aria-label={t('mandi.clear')} className="min-h-11 min-w-11 -mr-2 flex items-center justify-center text-muted"><X size={20} /></button>}
      </label>
      {focus && s && (
        <ul role="listbox" className="absolute z-10 left-0 right-0 mt-1 rounded-xl border border-line bg-white overflow-hidden">
          {sugg.length ? sugg.slice(0, 6).map((c) => (
            <li key={c.commodity}>
              <button role="option" aria-selected={false} onMouseDown={(e) => e.preventDefault()} onClick={() => { onPick(c); setFocus(false) }}
                className="w-full min-h-12 px-3 py-2 text-left flex items-center gap-2 border-b border-line last:border-b-0 active:bg-surface2">
                <span className="text-[15px] font-medium text-ink flex-1">{cropName(c, ta)}</span>
                <span className="text-[13px] text-muted">{cropName(c, !ta)}</span>
              </button>
            </li>))
            : <li className="px-3 py-3 text-[14px] text-muted">{t('mandi.noCrop')}</li>}
        </ul>)}
    </div>
  )
}

export function MandiScreen() {
  const { t, i18n } = useTranslation()
  const nav = useNavigate()
  const q = useQuery({ queryKey: ['mandi'], queryFn: () => api<MandiData>('/mandi'), staleTime: 5 * 60_000 })
  const [tab, setTab] = useState<'mine' | 'all' | null>(null)
  const [search, setSearch] = useState('')
  const [picked, setPicked] = useState<string | null>(null)
  const [district, setDistrict] = useState('')
  const districts = useMemo(() => [...new Set((q.data?.crops || []).flatMap((c) => c.markets.map((m) => m.district)))].sort(), [q.data])
  const matches = useCropMatches(q.data?.crops || NONE, picked ? '' : search)

  if (q.isLoading) return <Loading />
  if (q.isError) return <div className="mt-6"><ErrorBox onRetry={() => q.refetch()} /></div>
  const d = q.data!
  if (!d.loaded) return <Card className="mt-4">{t('app.dataNotLoaded')}</Card>

  const filt = (c: Crop) => ({ ...c, markets: district ? c.markets.filter((m) => m.district === district) : c.markets,
    best_market: district ? [...c.markets.filter((m) => m.district === district)].sort((a, b) => (b.net_modal ?? b.modal) - (a.net_modal ?? a.modal))[0]?.market : c.best_market })
  const mine = d.crops.filter((c) => c.mine).map(filt)
  const view = tab ?? (mine.length ? 'mine' : 'all')
  const all = (picked ? d.crops.filter((c) => c.commodity === picked) : matches).map(filt)
  const setText = (v: string) => { setSearch(v); setPicked(null) }

  return (
    <div className="pb-6">
      <h1 className="text-[20px] font-semibold text-ink mt-1">{t('mandi.title')}</h1>
      <div className="mt-2 rounded-xl bg-gold-light border border-gold px-3 py-2 text-[15px] font-semibold text-[#7a5200]">{t('mandi.sampleLabel')}</div>
      <Tabs tab={view} setTab={setTab} mine={mine.length} all={d.crops.length} />

      {view === 'mine' ? (
        <div className="space-y-3 mt-3">
          {mine.map((c) => <CropCard key={c.commodity + district} c={c} from={d.from_village} />)}
          {mine.length === 0 && (
            <Card className="flex flex-col gap-3 items-start">
              <div className="text-[15px] text-ink2">{t('mandi.noMine')}</div>
              <button onClick={() => nav('/farm/add')} className="min-h-12 px-4 rounded-xl bg-primary text-white font-semibold text-[15px] inline-flex items-center gap-2"><Plus size={20} /> {t('farm3.addCrop')}</button>
            </Card>)}
        </div>
      ) : (<>
        <div className="flex flex-col gap-2 mt-3 mb-3">
          <CropSearch sugg={matches} value={search} setValue={setText} onPick={(c) => { setPicked(c.commodity); setSearch(cropName(c, i18n.language === 'ta')) }} />
          <select value={district} onChange={(e) => setDistrict(e.target.value)} aria-label={t('mandi.allDistricts')}
            className="min-h-12 w-full rounded-xl border border-line bg-white px-2 text-[15px]">
            <option value="">{t('mandi.allDistricts')}</option>
            {districts.map((x) => <option key={x} value={x}>{x}</option>)}
          </select>
        </div>
        <div className="space-y-3">
          {all.map((c) => <CropCard key={c.commodity + district + (picked || '')} c={c} from={d.from_village} startOpen={picked === c.commodity} />)}
          {all.length === 0 && <p className="text-muted text-center">{t('mandi.noCrop')}</p>}
        </div>
      </>)}
    </div>
  )
}
