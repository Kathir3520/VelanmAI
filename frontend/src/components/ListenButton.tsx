import { Volume2, Square } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { player, speak } from '../lib/audio'

/** Listen button: plays saved audio if available, otherwise generates it. */
export function ListenButton({ text, lang, urls, compact, iconOnly }: { text: string; lang?: string; urls?: (string | null | undefined)[]; compact?: boolean; iconOnly?: boolean }) {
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
    <button onClick={click} aria-label={playing ? t('app.stop') : t('app.listen')}
      className={`shrink-0 inline-flex items-center justify-center gap-1.5 rounded-lg border border-line bg-white text-ink2 min-h-11 ${iconOnly ? 'min-w-11' : compact ? 'px-2.5' : 'px-3'} active:bg-surface2 [&_svg]:size-[18px]`}>
      {playing ? <Square size={22} /> : <Volume2 size={22} />}
      {!iconOnly && <span className="text-[13px] font-medium">{playing ? t('app.stop') : t('app.listen')}</span>}
    </button>
  )
}
