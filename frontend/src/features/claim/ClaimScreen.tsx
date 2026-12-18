import { useEffect, useState } from 'react'
import { Navigate, Route, Routes, useNavigate, useParams } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { api } from '../../lib/api'
import { Loading, ErrorBox } from '../../components/ui'
import { ClaimChat } from './ClaimChat'
import { PhotoGuide } from './PhotoGuide'
import { ReportView } from './ReportView'
import { TodoList } from './TodoList'

export interface ClaimMsg { id: number; role: 'user' | 'assistant'; text: string; extra: any; audio: string[] }
export interface ClaimPhoto { id: number; url: string; quality_ok: boolean; quality: any }
export interface ClaimData { id: number; status: string; lang: string; spoke: boolean; messages: ClaimMsg[]; photos: Record<string, ClaimPhoto> }

/** Opens the latest claim (or starts one) and sends the farmer to the right step. */
function ClaimHome() {
  const nav = useNavigate()
  const { i18n } = useTranslation()
  const [err, setErr] = useState(false)
  const go = async () => {
    setErr(false)
    try {
      const l = await api<{ id: number | null; status?: string }>('/claims/latest')
      const id = l.id ?? (await api<ClaimData>('/claims', { method: 'POST', json: { lang: i18n.language } })).id
      const step = l.status === 'todo' ? 'todo' : l.status === 'photos' ? 'photos' : 'chat'
      nav(`/claim/${id}/${step}`, { replace: true })
    } catch { setErr(true) }
  }
  useEffect(() => { go() }, [])
  return err ? <div className="mt-6"><ErrorBox onRetry={go} /></div> : <Loading />
}

function ClaimStep({ step }: { step: 'chat' | 'photos' | 'report' | 'todo' }) {
  const { id } = useParams()
  const cid = Number(id)
  if (!cid) return <Navigate to="/claim" replace />
  if (step === 'chat') return <ClaimChat cid={cid} />
  if (step === 'photos') return <PhotoGuide cid={cid} />
  if (step === 'report') return <ReportView cid={cid} />
  return <TodoList cid={cid} />
}

export function ClaimScreen() {
  return (
    <Routes>
      <Route index element={<ClaimHome />} />
      <Route path=":id/chat" element={<ClaimStep step="chat" />} />
      <Route path=":id/photos" element={<ClaimStep step="photos" />} />
      <Route path=":id/report" element={<ClaimStep step="report" />} />
      <Route path=":id/todo" element={<ClaimStep step="todo" />} />
    </Routes>
  )
}

/** Start a brand-new claim. */
export async function newClaim(lang: string) {
  return (await api<ClaimData>('/claims', { method: 'POST', json: { lang } })).id
}
