import { useTranslation } from 'react-i18next'
import { ShoppingBag, ShieldAlert } from 'lucide-react'
import { Card, SampleBadge } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'

const UNIT: Record<string, [string, string]> = { kg: ['kg', 'கிலோ'], g: ['g', 'கிராம்'], t: ['tonnes', 'டன்'], ml: ['ml', 'மி.லி'] }

export function qtyText(i: any, ta: boolean, t: any) {
  const u = UNIT[i.unit] ? UNIT[i.unit][ta ? 1 : 0] : i.unit
  return i.bags ? `${t('farm.bags', { count: i.bags })} (${i.qty} ${u})` : `${i.qty} ${u}`
}

export function ShoppingList({ data }: { data: any }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const groups = ['seeds', 'fertiliser', 'organic']
  const speech = [t('farm.shopping'), ...data.items.map((i: any) => `${ta ? i.name_ta : i.name_en}: ${qtyText(i, ta, t)}`), t('farm.shoppingNote')].join('. ')
  return (
    <Card>
      <div className="flex justify-between items-start">
        <h2 className="text-[18px] font-semibold flex items-center gap-2"><ShoppingBag className="text-primary" /> {t('farm.shopping')}</h2>
        <ListenButton text={speech} />
      </div>
      {data.sample && <SampleBadge />}
      {groups.map((g) => {
        const items = data.items.filter((i: any) => i.group === g)
        if (!items.length) return null
        return (
          <div key={g} className="mt-3">
            <div className="text-[15px] text-muted font-semibold">{t(g === 'seeds' ? 'farm.seeds' : g === 'fertiliser' ? 'farm.fertiliser' : 'farm.organic')}</div>
            {items.map((i: any) => (
              <div key={i.name_en} className="flex justify-between gap-2 py-2 border-b border-gray-100 last:border-0">
                <span>{ta ? i.name_ta : i.name_en}</span><span className="font-semibold text-primary text-right">{qtyText(i, ta, t)}</span>
              </div>
            ))}
          </div>
        )
      })}
      <div className="mt-3 flex gap-2 bg-warn-light rounded-xl p-3 font-semibold"><ShieldAlert className="text-warn shrink-0" /> {t('farm.shoppingNote')}</div>
    </Card>
  )
}
