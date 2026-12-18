import { useState } from 'react'
import { Sprout } from 'lucide-react'

/** Real crop photo from /crops/<id>.jpg (Wikimedia Commons, see public/crops/CREDITS.md); neutral placeholder if missing. */
export function CropPhoto({ src, alt, size = 48 }: { src?: string | null; alt: string; size?: number }) {
  const [bad, setBad] = useState(false)
  const box = { width: size, height: size }
  if (!src || bad) {
    return (
      <div style={box} className="shrink-0 rounded-lg bg-surface2 border border-line flex items-center justify-center text-muted" aria-hidden>
        <Sprout size={Math.round(size * 0.45)} strokeWidth={1.75} />
      </div>
    )
  }
  return <img src={src} alt={alt} style={box} onError={() => setBad(true)} loading="lazy" className="shrink-0 rounded-lg object-cover bg-surface2 border border-line" />
}
