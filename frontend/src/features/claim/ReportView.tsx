import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { Download, Share2, ListChecks, AlertTriangle } from 'lucide-react'
import { api } from '../../lib/api'
import { BigButton, SmallButton, Loading, ErrorBox, Badge } from '../../components/ui'

interface Report {
  id: number; farmer_name?: string; village?: string; district?: string; survey_no?: string; crop_ta?: string; crop_en?: string
  acres?: number; cause_ta?: string; cause_en?: string; event_at?: string; insured?: string; loanee?: string; docket_no?: string
  story?: string; summary_en?: string; made_at: string; sample_rules: boolean
  photos: { slot: string; url: string; lat?: number; lon?: number; taken_at: string }[]
}

const SLOT_TA: Record<string, [string, string]> = {
  field: ['முழு வயல்', 'Whole field'], closeup: ['சேதம் அருகில்', 'Damage close-up'], corner: ['வயல் மூலை (அடையாளம்)', 'Field corner (landmark)'], other: ['மற்ற சேதம்', 'Other damage'],
}
const YN: Record<string, [string, string]> = { yes: ['ஆம்', 'Yes'], no: ['இல்லை', 'No'], dont_know: ['தெரியாது', "Don't know"] }

const dt = (s?: string) => (s ? new Date(s).toLocaleDateString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric' }) : '—')
const dtt = (s?: string) => (s ? new Date(s).toLocaleString('en-GB', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—')

/** One printable page in Tamil + English. "Download PDF" uses the phone's print → Save as PDF (Tamil fonts render correctly). */
export function ReportView({ cid }: { cid: number }) {
  const { t } = useTranslation()
  const nav = useNavigate()
  const [r, setR] = useState<Report | null>(null)
  const [err, setErr] = useState(false)
  const load = () => { setErr(false); api<Report>(`/claims/${cid}/report`, { method: 'POST' }).then(setR).catch(() => setErr(true)) }
  useEffect(load, [cid])

  if (err) return <div className="mt-6"><ErrorBox onRetry={load} /></div>
  if (!r) return <Loading />

  const rows: [string, string, string | undefined][] = [
    ['பெயர்', 'Name', r.farmer_name],
    ['கிராமம்', 'Village', [r.village, r.district].filter(Boolean).join(', ')],
    ['சர்வே எண்', 'Survey no.', r.survey_no],
    ['பயிர்', 'Crop', r.crop_ta && r.crop_en ? `${r.crop_ta} / ${r.crop_en}` : r.crop_en],
    ['பரப்பு', 'Area', r.acres != null ? `${r.acres} ஏக்கர் / acres` : undefined],
    ['காரணம்', 'Cause', r.cause_ta ? `${r.cause_ta} / ${r.cause_en}` : undefined],
    ['நடந்த தேதி', 'Date of event', dt(r.event_at)],
    ['PMFBY காப்பீடு', 'Insured (PMFBY)', r.insured ? YN[r.insured].join(' / ') : undefined],
    ['பயிர்க் கடன்', 'Crop loan', r.loanee ? YN[r.loanee].join(' / ') : undefined],
    ['டாக்கெட் எண்', 'Docket no.', r.docket_no],
  ]
  const share = async () => {
    const text = `பயிர் இழப்பு அறிக்கை / Crop loss report\n${rows.filter((x) => x[2]).map((x) => `${x[0]} / ${x[1]}: ${x[2]}`).join('\n')}\n${t('claim.disclaimer')}`
    if (navigator.share) { try { await navigator.share({ title: 'Crop loss report', text }); return } catch { return } }
    window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank')
  }

  return (
    <div className="flex-1 min-h-0 overflow-y-auto pb-4">
      <div className="flex gap-2 my-2 no-print">
        <SmallButton icon={<Download size={18} />} onClick={() => window.print()} className="flex-1">{t('claim.downloadPdf')}</SmallButton>
        <SmallButton icon={<Share2 size={18} />} onClick={share} className="flex-1">{t('claim.share')}</SmallButton>
      </div>
      <div className="print-page bg-white rounded-xl  p-4 text-[15px] leading-snug">
        <h1 className="text-[18px] font-semibold text-center">பயிர் இழப்பு அறிக்கை<br /><span className="text-[15px] font-semibold text-muted">Crop Loss Report</span></h1>
        <p className="text-center text-xs text-muted mt-1">அறிக்கை எண் / Report no. {r.id} · {dtt(r.made_at)}</p>
        <table className="w-full mt-3 border-collapse">
          <tbody>
            {rows.map(([ta, en, v]) => (
              <tr key={en} className="border-b border-line align-top print:text-[12px]">
                <td className="py-1.5 print:py-0.5 pr-2 w-[45%]"><span className="font-semibold">{ta}</span><span className="text-xs text-muted block print:inline print:ml-1">{en}</span></td>
                <td className="py-1.5 print:py-0.5 break-words [overflow-wrap:anywhere]">{v || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {r.story && <div className="mt-3"><div className="font-semibold">விவசாயி கூறியது <span className="text-xs text-muted">/ Farmer's words</span></div>
          <p className="mt-1">“{r.story}”</p>{r.summary_en && <p className="text-[13px] text-muted mt-1">{r.summary_en}</p>}</div>}
        <div className="grid grid-cols-2 print:grid-cols-4 gap-2 mt-3">
          {r.photos.map((p) => (
            <figure key={p.slot} className="break-inside-avoid">
              <img src={p.url} alt="" className="w-full aspect-[4/3] object-cover rounded-lg border" />
              <figcaption className="text-xs mt-0.5"><b>{SLOT_TA[p.slot]?.[0]}</b> / {SLOT_TA[p.slot]?.[1]}<br />{dtt(p.taken_at)}
                {p.lat != null && p.lon != null ? ` · ${p.lat.toFixed(5)}, ${p.lon.toFixed(5)}` : ' · GPS —'}</figcaption>
            </figure>
          ))}
        </div>
        <div className="mt-3 p-2 rounded-lg bg-danger-light text-danger text-[13px] flex gap-2"><AlertTriangle size={18} className="shrink-0" />
          <span>இது அதிகாரப்பூர்வ மதிப்பீடு அல்ல. அரசு கணக்கெடுப்பும் காப்பீட்டு ஆய்வாளரும் மட்டுமே இழப்பீட்டை முடிவு செய்வார்கள்.<br />This is not an official assessment. Only the government survey and the insurance surveyor decide payment.</span></div>
        {r.sample_rules && <div className="mt-2 no-print"><Badge tone="gold">{t('app.sample')}</Badge></div>}
      </div>
      <div className="mt-4 no-print"><BigButton icon={<ListChecks />} onClick={() => nav(`/claim/${cid}/todo`)}>{t('claim.todo')}</BigButton></div>
    </div>
  )
}
