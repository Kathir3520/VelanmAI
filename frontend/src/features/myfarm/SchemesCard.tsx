import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { ChevronDown, ChevronUp, ExternalLink, Landmark } from 'lucide-react'
import { api } from '../../lib/api'
import { Card, ErrorBox, Loading, SectionTitle, SampleBadge, UnverifiedBadge } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'

const CATS = ['all', 'subsidy', 'insurance', 'loans', 'machinery', 'organic']

function SchemeItem({ s }: { s: any }) {
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const [open, setOpen] = useState(false)
  const name = ta ? s.name_ta : s.name_en
  const benefit = ta ? s.benefit_ta : s.benefit_en
  const lastDate = s.last_date || (ta ? 'அதிகாரப்பூர்வ பக்கத்தைப் பாருங்கள்' : 'See official page')
  const speech = `${name}. ${t('schemes.benefit')}: ${benefit}. ${t('schemes.whoCanApply')}: ${ta ? s.who_ta : s.who_en}. ${t('schemes.documents')}: ${ta ? s.documents_ta : s.documents}. ${t('schemes.whereApply')}: ${ta ? s.where_to_apply_ta : s.where_to_apply}.`
  return (
    <Card>
      <div className="flex gap-2 justify-between items-start">
        <button className="text-left flex-1 min-h-12" onClick={() => setOpen(!open)}>
          <div className="font-bold text-lg flex gap-1 items-start">{name}{open ? <ChevronUp className="shrink-0" /> : <ChevronDown className="shrink-0" />}</div>
          <div>{benefit}</div>
        </button>
        <ListenButton compact text={speech} />
      </div>
      {s.reasons && s.eligible && (<div className="mt-2 text-ok font-semibold">✓ {t('schemes.whyQualify')}: {s.reasons.map((r: string) => t(`schemeReason.${r}`)).join(', ')}</div>)}
      {open && (<div className="mt-2 flex flex-col gap-1 text-base">
        <div><b>{t('schemes.whoCanApply')}:</b> {ta ? s.who_ta : s.who_en}</div>
        <div><b>{t('schemes.documents')}:</b> {ta ? s.documents_ta : s.documents}</div>
        <div><b>{t('schemes.lastDate')}:</b> {lastDate}</div>
        <div><b>{t('schemes.whereApply')}:</b> {ta ? s.where_to_apply_ta : s.where_to_apply}</div>
        <a href={s.official_url} target="_blank" rel="noreferrer" className="text-primary underline flex gap-1 items-center min-h-12"><ExternalLink size={16} /> {t('schemes.officialLink')}</a>
      </div>)}
      <div className="mt-1"><UnverifiedBadge verified={s.verified} /></div>
    </Card>
  )
}

export function SchemesCard() {
  const { t } = useTranslation()
  const [tab, setTab] = useState<'all' | 'mine'>('mine')
  const [cat, setCat] = useState('all')
  const [owner, setOwner] = useState<boolean | null>(null)
  const all = useQuery({ queryKey: ['schemes', cat], queryFn: () => api(`/schemes?category=${cat}`) })
  const mine = useQuery({ queryKey: ['schemes-me', owner], queryFn: () => api(`/schemes/for-me${owner === null ? '' : `?owner=${owner}`}`) })
  const q = tab === 'all' ? all : mine
  return (
    <div>
      <SectionTitle>
        <span className="flex gap-2 items-center"><Landmark /> {t('schemes.title')}</span>
      </SectionTitle>
      <div className="grid grid-cols-2 gap-2 mb-3">
        {(['mine', 'all'] as const).map((k) => <button key={k} onClick={() => setTab(k)} className={`min-h-12 rounded-xl font-semibold border-2 ${tab === k ? 'bg-primary text-white border-primary' : 'bg-white border-gray-200'}`}>{t(k === 'all' ? 'schemes.all' : 'schemes.forYou')}</button>)}
      </div>
      {tab === 'all' && (<div className="flex gap-2 overflow-x-auto pb-2 mb-2">{CATS.map((c) => (
        <button key={c} onClick={() => setCat(c)} className={`min-h-12 px-3 rounded-full border-2 whitespace-nowrap ${cat === c ? 'bg-primary-light border-primary text-primary font-semibold' : 'bg-white border-gray-200'}`}>{t(`schemes.cat_${c}`)}</button>))}</div>)}
      {q.isLoading ? <Loading /> : q.isError ? <ErrorBox onRetry={() => q.refetch()} /> : (
        <div className="flex flex-col gap-3">
          {q.data.sample && <div><SampleBadge /></div>}
          {tab === 'mine' && !q.data.setup && <Card>{t('schemes.setupFirst')}</Card>}
          {tab === 'mine' && q.data.questions?.includes('owner') && (
            <Card tone="gold"><div className="font-semibold mb-2">{t('schemes.q_owner')}</div>
              <div className="grid grid-cols-2 gap-2">
                <button onClick={() => setOwner(true)} className="min-h-12 rounded-xl bg-white border-2 border-primary font-semibold">{t('schemes.q_owner_yes')}</button>
                <button onClick={() => setOwner(false)} className="min-h-12 rounded-xl bg-white border-2 border-primary font-semibold">{t('schemes.q_owner_no')}</button>
              </div></Card>)}
          {q.data.schemes.filter((s: any) => tab === 'all' || s.eligible).map((s: any) => <SchemeItem key={s.scheme_id} s={s} />)}
        </div>)}
    </div>
  )
}
