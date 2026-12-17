import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, Camera, Trash2, IndianRupee } from 'lucide-react'
import { api } from '../../lib/api'
import { Card, ErrorBox, Loading, SectionTitle, SmallButton, SampleBadge, UnverifiedBadge, SourceLink } from '../../components/ui'
import { ListenButton } from '../../components/ListenButton'
import { TaskRow } from './TaskRow'
import { qtyText } from './ShoppingList'
import { useSchedule, useRefreshFarm } from './hooks'

export function CropStatus() {
  const { id } = useParams()
  const { t, i18n } = useTranslation()
  const ta = i18n.language === 'ta'
  const nav = useNavigate()
  const refresh = useRefreshFarm()
  const q = useSchedule(id!)
  const [all, setAll] = useState(false)
  if (q.isLoading) return <Loading />
  if (q.isError) return <ErrorBox onRetry={() => q.refetch()} />
  const c = q.data
  const stage = t(`stage.${c.stage}`)
  const [confirmDel, setConfirmDel] = useState(false)
  const remove = async () => {
    if (!confirmDel) { setConfirmDel(true); setTimeout(() => setConfirmDel(false), 4000); return } await api(`/farm/crops/${id}`, { method: 'DELETE' }); refresh(); nav('/farm') }
  const statusSpeech = `${ta ? c.name_ta : c.name_en}. ${t('farm2.dayStage', { day: c.day, stage })}. ${t('farm.daysToHarvest', { n: c.days_to_harvest })}.`
  return (
    <div className="fade-in">
      <button onClick={() => nav('/farm')} className="min-h-12 flex items-center gap-1 text-primary font-semibold"><ArrowLeft size={20} /> {t('app.back')}</button>
      <Card>
        <div className="flex justify-between items-start gap-2">
          <div>
            <div className="text-2xl font-bold">🌾 {ta ? c.name_ta : c.name_en} <span className="text-lg text-muted">{c.variety}</span></div>
            <div className="text-base text-muted">{c.acres} {t('farm2.acresUnit')} · {t(`farm.method_${c.method}`)}</div>
          </div>
          <ListenButton text={statusSpeech} />
        </div>
        <div className="mt-3 text-xl font-bold text-primary">{t('farm2.dayStage', { day: c.day, stage })}</div>
        <div className="h-4 bg-primary-light rounded-full overflow-hidden mt-2"><div className="h-full bg-gold" style={{ width: `${c.pct}%` }} /></div>
        <div className="flex justify-between text-base mt-1"><span>{t('farm2.today')}</span><span>{t('farm.daysToHarvest', { n: c.days_to_harvest })} 🌾</span></div>
        {c.price && <div className="mt-3 inline-flex gap-2 items-center bg-gold-light rounded-full px-3 py-1"><IndianRupee size={16} /> {t('farm.todayPrice')}: ₹{c.price.per_kg} {t('app.perKg')} <SampleBadge /></div>}
      </Card>

      {c.missed.length > 0 && (<><SectionTitle>{t('farm.missed')}</SectionTitle>
        <div className="flex flex-col gap-3">{c.missed.map((x: any) => <TaskRow key={x.id} task={x} />)}</div></>)}

      <SectionTitle>{t('farm.next7')}</SectionTitle>
      <div className="flex flex-col gap-3">{c.next7.length ? c.next7.map((x: any) => <TaskRow key={x.id} task={x} />) : <Card>{t('farm.noAlerts')}</Card>}</div>

      {c.watch_out?.length > 0 && (<><SectionTitle>{t('farm.watchOut')}</SectionTitle>
        <div className="flex flex-col gap-3">{c.watch_out.map((p: any) => (
          <Card key={p.pest_id}>
            <div className="flex justify-between gap-2"><div><div className="font-bold text-lg">🐛 {ta ? p.name_ta : p.name_en}</div><div>{ta ? p.symptoms_ta : p.symptoms_en}</div></div>
              <ListenButton compact text={`${ta ? p.name_ta : p.name_en}. ${ta ? p.symptoms_ta : p.symptoms_en}`} /></div>
            <div className="flex gap-2 items-center mt-2 flex-wrap">
              <SmallButton icon={<Camera size={18} />} onClick={() => nav(`/ask?photo=1&pest=${p.pest_id}`)}>{t('farm.checkByPhoto')}</SmallButton>
              <UnverifiedBadge verified={p.verified} /><SourceLink url={p.source_url} /></div>
          </Card>))}</div></>)}

      {c.still_needed?.length > 0 && (<><SectionTitle>{t('farm.stillNeeded')}</SectionTitle>
        <Card>{c.still_needed.map((i: any) => (<div key={i.name_en} className="flex justify-between py-2 border-b border-gray-100 last:border-0">
          <span>{ta ? i.name_ta : i.name_en}</span><span className="font-bold text-primary">{qtyText(i, ta, t)}</span></div>))}
          <div className="text-sm text-muted mt-2">{t('farm.shoppingNote')}</div></Card></>)}

      {c.soil && (<><SectionTitle>{t('farm.soilCard')}</SectionTitle>
        <Card>
          <div className="grid grid-cols-3 gap-2 text-center">
            {[['pH', c.soil.ph], ['EC', c.soil.ec], ['OC %', c.soil.oc]].map(([k, v]) => <div key={k} className="bg-primary-light rounded-xl p-2"><div className="text-sm">{k}</div><div className="font-bold text-lg">{v ?? '—'}</div></div>)}
            {[['N', c.soil.n_rating], ['P', c.soil.p_rating], ['K', c.soil.k_rating]].map(([k, v]) => <div key={k} className="bg-gold-light rounded-xl p-2"><div className="text-sm">{k}</div><div className="font-bold">{v ? t(`rating.${v}`) : '—'}</div></div>)}
          </div>
          <div className="text-sm text-muted mt-2">ⓘ {t('farm.suitNote')}</div>
          <div className="flex gap-2 mt-1 flex-wrap items-center">{c.soil.sample && <SampleBadge />}<UnverifiedBadge verified={c.soil.verified} /><SourceLink url={c.soil.source_url} /></div>
        </Card></>)}

      <SectionTitle right={<SmallButton variant="ghost" onClick={() => setAll(!all)}>{all ? t('farm2.hideTasks') : t('farm2.seeTask')}</SmallButton>}>{t('farm2.fullSchedule')}</SectionTitle>
      {all && <div className="flex flex-col gap-3">{c.tasks.map((x: any) => <TaskRow key={x.id} task={x} />)}</div>}

      <div className="mt-8"><SmallButton variant="ghost" icon={<Trash2 size={18} />} onClick={remove}>{confirmDel ? `${t("farm2.deleteCrop")} — ${t("app.yes")}?` : t("farm2.deleteCrop")}</SmallButton></div>
    </div>
  )
}
