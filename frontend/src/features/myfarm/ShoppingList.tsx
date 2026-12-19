import { createElement } from 'react'
import { useTranslation } from 'react-i18next'
import { ShoppingBag, ShieldAlert, Sprout, FlaskConical, Leaf, Layers, Bug, Droplets, Wrench, Package, CalendarClock } from 'lucide-react'
import { Card } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'
const UNIT: Record<string, [string, string]> = { kg: ['kg', 'கிலோ'], g: ['g', 'கிராம்'], t: ['tonnes', 'டன்'], ml: ['ml', 'மி.லி'] }
export function qtyText(i: any, ta: boolean, t: any) {
  const u = UNIT[i.unit] ? UNIT[i.unit][ta ? 1 : 0] : i.unit
  return i.bags ? `${t('farm.bags', { count: i.bags })} (${i.qty} ${u})` : `${i.qty} ${u}`
}
/** Category order on the list and its icon. Unknown groups go last with a plain box icon. */
const CATS: { group: string; icon: any }[] = [
  { group: 'seeds', icon: Sprout },
  { group: 'fertiliser', icon: FlaskConical },
  { group: 'organic', icon: Leaf },
  { group: 'amendment', icon: Layers },
  { group: 'pest', icon: Bug },
  { group: 'irrigation', icon: Droplets },
  { group: 'equipment', icon: Wrench },
]
const order = (g: string) => { const i = CATS.findIndex((c) => c.group === g); return i < 0 ? CATS.length : i }
const iconFor = (g: string) => CATS.find((c) => c.group === g)?.icon || Package
const hasQty = (i: any) => i.qty != null && i.qty !== ''
export function ShoppingList({ data }: { data: any }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const items: any[] = [...(data?.items || [])].sort((a, b) => order(a.group) - order(b.group))
  const essential = items.filter((i) => i.essential !== false)
  const optional = items.filter((i) => i.essential === false)
  const say = (i: any) => [ta ? i.name_ta : i.name_en, hasQty(i) && qtyText(i, ta, t), ta ? i.purpose_ta : i.purpose_en].filter(Boolean).join(', ')
  const speech = [t('farm.shopping'), ...items.map(say), t('farm.shoppingNote')].join('. ')
  return (
    <Card>
      <div className="flex justify-between items-start gap-2">
        <h2 className="text-[18px] font-semibold flex items-center gap-2 min-w-0 leading-snug"><ShoppingBag className="text-primary shrink-0" /> {t('farm.shopping')}</h2>
        <ListenButton text={speech} />
      </div>
      {[{ key: 'ui4.essential', list: essential }, { key: 'ui4.optional', list: optional }].map(({ key, list }) => list.length > 0 && (
        <section key={key} className="mt-3">
          <h3 className="text-[13px] font-semibold text-ink2 mb-1.5">{t(key)} <span className="text-muted font-medium">({list.length})</span></h3>
          <div className="flex flex-col gap-2">{list.map((i, n) => <ItemCard key={`${i.group}-${i.name_en}-${n}`} i={i} ta={ta} />)}</div>
        </section>
      ))}
      <div className="mt-3 flex gap-2 items-start bg-warn-light rounded-lg px-3 py-2 text-[13px] font-medium text-warn-ink leading-snug"><ShieldAlert size={18} className="text-warn shrink-0 mt-px" /> {t('farm.shoppingNote')}</div>
    </Card>
  )
}
/** Compact product card: icon (or product photo when the data has one), name, category, quantity, purpose, when, price. */
function ItemCard({ i, ta }: { i: any; ta: boolean }) {
  const { t } = useTranslation()
  const purpose = ta ? i.purpose_ta || i.purpose_en : i.purpose_en
  const when = ta ? i.when_ta || i.when_en : i.when_en
  return (
    <div className="flex gap-3 items-start rounded-lg border border-line bg-white p-2.5">
      {i.image
        ? <img src={i.image} alt="" width={44} height={44} className="w-11 h-11 rounded-lg object-cover bg-surface2 shrink-0" />
        : <span aria-hidden className="w-11 h-11 rounded-lg bg-primary-light text-primary flex items-center justify-center shrink-0">{createElement(iconFor(i.group), { size: 22, strokeWidth: 1.75 })}</span>}
      <div className="min-w-0 flex-1">
        <div className="text-[15px] font-semibold text-ink leading-snug">{ta ? i.name_ta || i.name_en : i.name_en}</div>
        <div className="flex items-center gap-x-2 gap-y-0.5 flex-wrap mt-0.5">
          {hasQty(i) && <span className="text-[14px] font-semibold text-primary">{qtyText(i, ta, t)}</span>}
          <span className="text-[12px] text-muted">{t(`ui4.cat_${i.group}`, { defaultValue: i.group })}</span>
        </div>
        {purpose && <div className="text-[13px] text-ink2 leading-snug mt-1">{purpose}</div>}
        {when && <div className="text-[12px] text-muted leading-snug mt-0.5 flex gap-1 items-start"><CalendarClock size={13} className="shrink-0 mt-0.5" />{t('ui4.when', { text: when })}</div>}
        {typeof i.price === 'number' && <div className="text-[13px] font-medium text-ink mt-0.5">{t('ui4.price', { n: i.price.toLocaleString('en-IN') })}</div>}
      </div>
    </div>
  )
}
