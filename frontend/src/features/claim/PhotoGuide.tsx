import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { Camera, CheckCircle2, AlertTriangle, Loader2, FileText, MapPin } from 'lucide-react'
import { api, API } from '../../lib/api'
import { speak } from '../../lib/audio'
import { BigButton, Card, Loading } from '../../components/ui'
import type { ClaimData } from './ClaimScreen'

const SLOTS = ['field', 'closeup', 'corner', 'other'] as const
const LABEL: Record<string, string> = { field: 'photo_whole', closeup: 'photo_closeup', corner: 'photo_corner', other: 'photo_other' }

interface Shot { url: string; ok: boolean; retake?: { ta: string; en: string } | null; seen?: string; gps?: boolean }

function getGPS(): Promise<{ lat: number; lon: number } | null> {
  return new Promise((res) => {
    if (!('geolocation' in navigator)) return res(null)
    navigator.geolocation.getCurrentPosition((p) => res({ lat: p.coords.latitude, lon: p.coords.longitude }), () => res(null), { timeout: 8000, maximumAge: 60000 })
  })
}

/** Four guided photos; each is checked (blurry? damage visible?) and saved with time + GPS. */
export function PhotoGuide({ cid }: { cid: number }) {
  const { t, i18n } = useTranslation()
  const nav = useNavigate()
  const [shots, setShots] = useState<Record<string, Shot>>({})
  const [busy, setBusy] = useState<string | null>(null)
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    api<ClaimData>(`/claims/${cid}`).then((d) => {
      const s: Record<string, Shot> = {}
      for (const [k, p] of Object.entries(d.photos)) s[k] = { url: p.url, ok: p.quality_ok, seen: p.quality?.damage?.seen }
      setShots(s); setLoaded(true)
    }).catch(() => setLoaded(true))
  }, [cid])

  const onFile = async (slot: string, input: HTMLInputElement) => {
    const f = input.files?.[0]
    if (!f) return
    setBusy(slot)
    const gps = await getGPS()
    const fd = new FormData(); fd.append('file', f); fd.append('slot', slot)
    if (gps) { fd.append('lat', String(gps.lat)); fd.append('lon', String(gps.lon)) }
    try {
      const r = await fetch(`${API}/claims/${cid}/photos`, { method: 'POST', body: fd })
      if (!r.ok) throw new Error()
      const d = await r.json()
      setShots((s) => ({ ...s, [slot]: { url: d.url, ok: d.quality.ok, retake: d.retake_text, seen: d.quality?.damage?.seen, gps: !!gps } }))
      if (!d.quality.ok && d.retake_text) speak(d.retake_text[i18n.language] || d.retake_text.ta, i18n.language)
    } catch {
      setShots((s) => ({ ...s, [slot]: { url: '', ok: false, retake: { ta: t('app.errorGeneric'), en: t('app.errorGeneric') } } }))
    }
    setBusy(null)
    input.value = ''
  }

  if (!loaded) return <Loading />
  const good = SLOTS.filter((s) => shots[s]?.ok).length
  const canReport = !!shots.field?.ok && !!shots.closeup?.ok

  return (
    <div className="flex-1 min-h-0 overflow-y-auto pb-4">
      <h1 className="text-[18px] font-semibold text-ink mt-2">{t('claim.photosTitle')}</h1>
      <p className="text-muted mb-3">{good} / 4</p>
      <div className="grid grid-cols-2 gap-3">
        {SLOTS.map((s, i) => {
          const sh = shots[s]
          return (
            <Card key={s} className={`!p-3 flex flex-col gap-2 ${sh && !sh.ok ? 'border border-danger' : sh?.ok ? 'border border-ok' : ''}`}>
              <div className="font-semibold text-[15px] leading-tight">{i + 1}. {t(`claim.${LABEL[s]}`)}</div>
              {sh?.url ? <img src={sh.url} alt="" className="w-full aspect-[4/3] object-cover rounded-xl" />
                : <div className="w-full aspect-[4/3] rounded-xl bg-surface2 flex items-center justify-center text-muted"><Camera size={34} /></div>}
              {sh && (sh.ok
                ? <div className="text-[13px] text-ok flex items-center gap-1"><CheckCircle2 size={16} /> {t('claim.photoOk')}{sh.gps && <MapPin size={14} className="ml-1" />}</div>
                : <div className="text-[13px] text-danger flex items-start gap-1"><AlertTriangle size={16} className="shrink-0 mt-0.5" /> {sh.retake ? (i18n.language === 'ta' ? sh.retake.ta : sh.retake.en) : t('claim.photoBad')}</div>)}
              <label className={`min-h-12 rounded-xl font-semibold flex items-center justify-center gap-2 cursor-pointer ${busy ? 'opacity-50 pointer-events-none' : ''} ${sh ? 'bg-white border border-primary text-primary' : 'bg-primary text-white'}`}>
                {busy === s ? <Loader2 className="animate-spin" size={18} /> : <Camera size={18} />} {sh ? t('claim.retake') : t('claim.takePhoto')}
                <input type="file" accept="image/*" capture="environment" className="hidden" aria-label={t(`claim.${LABEL[s]}`)} onChange={(e) => onFile(s, e.target)} />
              </label>
            </Card>
          )
        })}
      </div>
      <div className="mt-4">
        <BigButton icon={<FileText />} disabled={!canReport || !!busy} onClick={() => nav(`/claim/${cid}/report`)} className="!bg-danger">{t('claim.makeReport')}</BigButton>
        {!canReport && <p className="text-[13px] text-muted text-center mt-1">{t('claim.needTwo')}</p>}
      </div>
    </div>
  )
}
