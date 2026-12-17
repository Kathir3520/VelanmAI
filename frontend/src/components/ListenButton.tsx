import { Volume2, Square } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { player, speak } from '../lib/audio'

/** 🔊 Listen button: plays saved audio if available, otherwise generates it. */
export function ListenButton({ text, lang, urls, compact }: { text: string; lang?: string; urls?: (string | null | undefined)[]; compact?: boolean }) {
  const { t, i18n } = useTranslation()
  const [playing, setPlaying] = useState(false)
  useEffect(() => {
    if (!playing) return
    const prev = player.onChange
    player.onChange = (p) => { if (!p) setPlaying(false); prev?.(p) }
    return () => { player.onChange = prev }
  }, [playing])
  const click = async (e: React.MouseEvent) => {
    e.stopPropagation()
    if (playing) { player.stop(); setPlaying(false); return }
    setPlaying(true)
    await speak(text, lang || i18n.language, urls)
    if (!player.isPlaying()) setTimeout(() => setPlaying(false), 4000)
  }
  return (
    <button onClick={click} aria-label={t('app.listen')}
      className={`inline-flex flex-col items-center justify-center rounded-xl text-primary bg-primary-light ${compact ? 'min-w-12 min-h-12 px-2' : 'min-w-14 min-h-14 px-3'} active:scale-95`}>
      {playing ? <Square size={22} /> : <Volume2 size={22} />}
      <span className="text-xs font-semibold">{playing ? t('app.stop') : t('app.listen')}</span>
    </button>
  )
}
