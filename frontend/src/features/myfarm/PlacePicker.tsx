import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Search, X, ChevronRight, MapPin } from 'lucide-react'

type Village = { village: string; village_ta: string; block?: string | null; block_ta?: string | null }
type District = { district: string; district_ta: string; villages: Village[] }
export type Place = { district: string | null; block: string | null; village: string | null }

const norm = (s: string) => s.toLowerCase().normalize('NFC').replace(/\s+/g, ' ').trim()

/** District → Block (only when the data has blocks) → Village. One search box finds any of them in Tamil or English. */
export function PlacePicker({ districts, value, onChange }: { districts: District[]; value: Place; onChange: (p: Place) => void }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const [q, setQ] = useState('')
  const d = districts.find((x) => x.district === value.district) || null
  const blocks = d ? [...new Map(d.villages.filter((v) => v.block).map((v) => [v.block!, v.block_ta || v.block!])).entries()] : []
  const villages = d ? d.villages.filter((v) => !blocks.length || v.block === value.block) : []
  const nm = (en: string, tamil?: string | null) => (ta ? tamil || en : en)

  const qn = norm(q)
  const hits = qn ? districts.flatMap((dd) => [
    ...(norm(dd.district).includes(qn) || norm(dd.district_ta).includes(qn) ? [{ key: `d:${dd.district}`, label: nm(dd.district, dd.district_ta), sub: t('place.district'), pick: { district: dd.district, block: null, village: null } }] : []),
    ...dd.villages.filter((v) => norm(v.village).includes(qn) || norm(v.village_ta || '').includes(qn)).map((v) => ({
      key: `v:${dd.district}:${v.village}`, label: nm(v.village, v.village_ta),
      sub: [v.block && nm(v.block, v.block_ta), nm(dd.district, dd.district_ta)].filter(Boolean).join(', '),
      pick: { district: dd.district, block: v.block || null, village: v.village } })),
  ]).slice(0, 30) : []

  const Row = ({ label, sub, on, onClick }: { label: string; sub?: string; on?: boolean; onClick: () => void }) => (
    <button onClick={onClick} className={`w-full min-h-12 px-3 py-2 flex items-center gap-2 text-left border-b border-line last:border-b-0 ${on ? 'bg-primary-light' : 'bg-white'}`}>
      <span className="flex-1 min-w-0"><span className={`block text-[16px] ${on ? 'font-semibold text-primary' : 'text-ink'}`}>{label}</span>
        {sub && <span className="block text-[12px] text-muted">{sub}</span>}</span>
      <ChevronRight size={18} className="text-muted shrink-0" />
    </button>)
  const List = ({ title, children }: { title: string; children: React.ReactNode }) => (
    <><div className="text-[13px] text-muted mt-4 mb-1.5">{title}</div><div className="rounded-xl border border-line overflow-hidden">{children}</div></>)
  const Chip = ({ label, onClear }: { label: string; onClear: () => void }) => (
    <button onClick={onClear} className="min-h-10 px-3 rounded-full border border-primary bg-primary-light text-primary text-[14px] font-medium flex items-center gap-1">
      {label}<X size={14} /></button>)

  return (
    <div>
      <div className="flex items-center gap-2 rounded-lg border border-line bg-white px-3 min-h-12 focus-within:border-primary">
        <Search size={20} strokeWidth={1.75} className="text-muted shrink-0" />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('place.searchPh')} aria-label={t('place.searchPh')}
          className="flex-1 min-h-11 text-[16px] bg-transparent outline-none" />
        {q && <button onClick={() => setQ('')} aria-label={t('app.close')} className="min-h-11 min-w-11 flex items-center justify-center text-muted"><X size={18} /></button>}
      </div>

      {qn ? (
        <div className="mt-3 rounded-xl border border-line overflow-hidden">
          {hits.length ? hits.map((h) => <Row key={h.key} label={h.label} sub={h.sub} onClick={() => { onChange(h.pick); setQ('') }} />)
            : <div className="p-4 text-[15px] text-muted bg-white">{t('place.noMatch')}</div>}
        </div>
      ) : (<>
        {(value.district || value.village) && (
          <div className="flex flex-wrap gap-2 mt-3 items-center">
            <MapPin size={18} className="text-primary" />
            {d && <Chip label={nm(d.district, d.district_ta)} onClear={() => onChange({ district: null, block: null, village: null })} />}
            {value.block && <Chip label={nm(value.block, blocks.find(([b]) => b === value.block)?.[1])} onClear={() => onChange({ ...value, block: null, village: null })} />}
            {value.village && d && <Chip label={nm(value.village, d.villages.find((v) => v.village === value.village)?.village_ta)} onClear={() => onChange({ ...value, village: null })} />}
          </div>)}
        {!d && <List title={t('place.district')}>{districts.map((x) => <Row key={x.district} label={nm(x.district, x.district_ta)} onClick={() => onChange({ district: x.district, block: null, village: null })} />)}</List>}
        {d && blocks.length > 0 && !value.block && <List title={t('place.block')}>{blocks.map(([b, bta]) => <Row key={b} label={nm(b, bta)} onClick={() => onChange({ ...value, block: b, village: null })} />)}</List>}
        {d && (!blocks.length || value.block) && !value.village && (
          villages.length ? <List title={t('place.village')}>{villages.map((v) => <Row key={v.village} label={nm(v.village, v.village_ta)} onClick={() => onChange({ ...value, village: v.village })} />)}</List>
            : <div className="mt-4 text-[15px] text-muted">{t('app.dataNotLoaded')}</div>)}
      </>)}
    </div>
  )
}
