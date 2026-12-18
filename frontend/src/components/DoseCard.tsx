import { useTranslation } from 'react-i18next'
import { FlaskConical, Clock, AlertTriangle, Leaf } from 'lucide-react'
import { Card, SourceLink, UnverifiedBadge } from './ui'
import { ListenButton } from './ListenButton'

export interface Dose {
  chemical: string; chemical_ta?: string; formulation: string; type: string; unit: string; per_tank: number; tanks: number
  total_product: number; tank_l: number; acres: number; waiting_days: number; mixing_allowed: boolean; source_url?: string
  verified?: boolean; sample?: boolean
}

export function doseSpeech(d: Dose, lang: string) {
  const u = d.unit === 'ml' ? (lang === 'ta' ? 'மில்லி' : 'ml') : (lang === 'ta' ? 'கிராம்' : 'grams')
  return lang === 'ta'
    ? `${d.chemical_ta || d.chemical} ${d.formulation}. ஒரு ${d.tank_l} லிட்டர் டேங்குக்கு ${d.per_tank} ${u}. மொத்தம் ${d.tanks} டேங்க். மொத்த மருந்து ${d.total_product} ${u}. அறுவடைக்கு முன் ${d.waiting_days} நாள் காத்திருங்கள். அளவுக் கோப்பை பயன்படுத்துங்கள்.`
    : `${d.chemical} ${d.formulation}. ${d.per_tank} ${u} per ${d.tank_l} litre tank. ${d.tanks} tanks in total. Total ${d.total_product} ${u}. Wait ${d.waiting_days} days before harvest. Use a measuring cup.`
}

export function DoseCard({ d }: { d: Dose }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const unit = d.unit === 'ml' ? (ta ? 'மி.லி' : 'ml') : (ta ? 'கிராம்' : 'g')
  const bio = d.type === 'bio'
  return (
    <Card tone={bio ? 'green' : undefined} className="border-2 border-primary/20">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 font-bold text-lg break-words [overflow-wrap:anywhere]">{bio ? <Leaf className="text-ok" /> : <FlaskConical className="text-primary" />}
            <span className="min-w-0 [overflow-wrap:anywhere]">{ta ? d.chemical_ta || d.chemical : d.chemical}</span></div>
          <div className="text-muted text-base">{d.formulation} {bio && `· ${ta ? 'உயிர் மருந்து' : 'bio'}`}</div>
        </div>
        <ListenButton text={doseSpeech(d, i18n.language)} compact />
      </div>
      {(d.sample || !d.verified) && (
        <div className="mt-2 flex gap-2 items-start bg-danger-light text-danger rounded-xl p-2 text-sm font-semibold"><AlertTriangle size={18} className="shrink-0" /> {t('farm2.notApprovedWarn')}</div>
      )}
      <div className="grid grid-cols-3 gap-2 my-3 text-center">
        <div className="bg-primary-light rounded-xl p-2"><div className="text-2xl font-bold text-primary">{d.per_tank} {unit}</div><div className="text-sm">{t('farm.perTank')} ({d.tank_l} L)</div></div>
        <div className="bg-primary-light rounded-xl p-2"><div className="text-2xl font-bold text-primary">{d.tanks}</div><div className="text-sm">{t('farm.tanks')}</div></div>
        <div className="bg-primary-light rounded-xl p-2"><div className="text-2xl font-bold text-primary">{d.total_product} {unit}</div><div className="text-sm">{t('farm.total')} ({d.acres} {t('farm2.acresUnit')})</div></div>
      </div>
      <div className="flex gap-2 items-center font-semibold text-warn"><Clock size={18} /> {t('farm.waitDays', { n: d.waiting_days })}</div>
      <div className="text-base mt-1">🥄 {t('farm.measuringCup')}</div>
      {!d.mixing_allowed && <div className="text-base">🚫 {t('farm.noMixing')}</div>}
      <div className="mt-2 flex gap-2 items-center flex-wrap"><SourceLink url={d.source_url} /><UnverifiedBadge verified={d.verified} /></div>
    </Card>
  )
}
