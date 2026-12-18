import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Plus, X, Pencil, Trash2, Check } from 'lucide-react'
import { api } from '../../lib/api'

export interface ChatItem { id: number; title: string; updated_at: string; count: number }

/** Past chats, like ChatGPT: New chat, list (title = first question, date). Tap opens; long-press (or the … button) renames or deletes. */
export function ChatDrawer({ open, currentId, onClose, onOpen, onNew }:
  { open: boolean; currentId: number | null; onClose: () => void; onOpen: (id: number) => void; onNew: () => void }) {
  const { t, i18n } = useTranslation()
  const [items, setItems] = useState<ChatItem[]>([])
  const [menu, setMenu] = useState<number | null>(null)
  const [editing, setEditing] = useState<number | null>(null)
  const [name, setName] = useState('')
  const [confirmDel, setConfirmDel] = useState<number | null>(null)
  const press = useRef<number | undefined>(undefined)

  const load = () => api<{ chats: ChatItem[] }>('/ask/chats').then((r) => setItems(r.chats)).catch(() => {})
  useEffect(() => { if (open) { load(); setMenu(null); setEditing(null); setConfirmDel(null) } }, [open])

  const when = (iso: string) => {
    const d = new Date(iso), now = new Date()
    const days = Math.floor((new Date(now.toDateString()).getTime() - new Date(d.toDateString()).getTime()) / 86400000)
    if (days === 0) return t('chats.today')
    if (days === 1) return t('chats.yesterday')
    return d.toLocaleDateString(i18n.language === 'ta' ? 'ta-IN' : 'en-IN', { day: 'numeric', month: 'short' })
  }
  const rename = async (id: number) => {
    if (name.trim()) await api(`/ask/chats/${id}`, { method: 'PATCH', json: { title: name.trim() } })
    setEditing(null); setMenu(null); load()
  }
  const remove = async (id: number) => {
    await api(`/ask/chats/${id}`, { method: 'DELETE' })
    setConfirmDel(null); setMenu(null)
    if (id === currentId) onNew()
    load()
  }
  const startPress = (id: number) => { press.current = window.setTimeout(() => { setMenu(id); press.current = undefined }, 550) }
  const endPress = (id: number) => {
    if (press.current) { clearTimeout(press.current); press.current = undefined; if (menu !== id && editing !== id) { onOpen(id); onClose() } }
  }

  if (!open) return null
  return (
    <div className="fixed inset-0 z-40 flex" role="dialog" aria-modal="true" aria-label={t('chats.title')}>
      <div className="w-[84%] max-w-[340px] h-full bg-bg border-r border-line flex flex-col">
        <div className="flex items-center gap-2 px-3 pt-3 pb-2">
          <h2 className="text-[17px] font-semibold text-ink flex-1">{t('chats.title')}</h2>
          <button onClick={onClose} aria-label={t('app.close')} className="min-w-11 min-h-11 flex items-center justify-center text-ink2"><X size={22} /></button>
        </div>
        <div className="px-3 pb-2">
          <button onClick={() => { onNew(); onClose() }} className="w-full min-h-12 rounded-xl bg-primary text-white font-medium flex items-center justify-center gap-2 text-[15px]">
            <Plus size={20} /> {t('ask.newChat')}</button>
        </div>
        <div className="flex-1 overflow-y-auto px-2 pb-4">
          {items.length === 0 && <p className="text-[14px] text-muted px-2 py-4">{t('chats.empty')}</p>}
          {items.map((c) => (
            <div key={c.id} className={`rounded-xl mb-1 ${c.id === currentId ? 'bg-primary-light' : ''}`}>
              {editing === c.id ? (
                <div className="flex items-center gap-1 p-1.5">
                  <input autoFocus value={name} onChange={(e) => setName(e.target.value)} maxLength={80} onKeyDown={(e) => e.key === 'Enter' && rename(c.id)}
                    className="flex-1 min-h-11 rounded-lg border border-line px-2 text-[15px] outline-none focus:border-primary" />
                  <button onClick={() => rename(c.id)} aria-label={t('chats.save')} className="min-w-11 min-h-11 rounded-lg bg-primary text-white flex items-center justify-center"><Check size={20} /></button>
                </div>
              ) : (
                <div className="flex items-center">
                  <button className="flex-1 text-left px-3 py-2.5 min-h-12 select-none" onPointerDown={() => startPress(c.id)} onPointerUp={() => endPress(c.id)}
                    onPointerLeave={() => { if (press.current) { clearTimeout(press.current); press.current = undefined } }} onContextMenu={(e) => { e.preventDefault(); setMenu(c.id) }}>
                    <div className="text-[15px] text-ink line-clamp-2 leading-snug">{c.title || t('ask.newChat')}</div>
                    <div className="text-[12px] text-muted mt-0.5">{when(c.updated_at)}</div>
                  </button>
                  <button onClick={() => setMenu(menu === c.id ? null : c.id)} aria-label={t('chats.more')} className="min-w-11 min-h-11 text-muted text-[18px]">⋯</button>
                </div>
              )}
              {menu === c.id && editing !== c.id && (
                confirmDel === c.id ? (
                  <div className="px-3 pb-2.5 text-[14px]">
                    <p className="text-ink2 mb-2">{t('chats.deleteSure')}</p>
                    <div className="flex gap-2">
                      <button onClick={() => remove(c.id)} className="flex-1 min-h-11 rounded-lg bg-danger text-white">{t('chats.delete')}</button>
                      <button onClick={() => setConfirmDel(null)} className="flex-1 min-h-11 rounded-lg border border-line">{t('app.cancel')}</button>
                    </div>
                  </div>
                ) : (
                  <div className="flex gap-2 px-3 pb-2.5">
                    <button onClick={() => { setEditing(c.id); setName(c.title) }} className="flex-1 min-h-11 rounded-lg border border-line flex items-center justify-center gap-1.5 text-[14px]"><Pencil size={16} /> {t('chats.rename')}</button>
                    <button onClick={() => setConfirmDel(c.id)} className="flex-1 min-h-11 rounded-lg border border-line text-danger flex items-center justify-center gap-1.5 text-[14px]"><Trash2 size={16} /> {t('chats.delete')}</button>
                  </div>
                )
              )}
            </div>
          ))}
        </div>
      </div>
      <button className="flex-1 bg-black/30" aria-label={t('app.close')} onClick={onClose} />
    </div>
  )
}
