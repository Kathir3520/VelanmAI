/** Match spoken text to one of the on-screen options (no AI needed). */
const norm = (s: string) => s.toLowerCase().replace(/[\s.,!?'"“”]/g, '')

export function matchOption<T>(text: string, options: { value: T; labels: string[] }[]): T | null {
  const t = norm(text)
  let best: { v: T; len: number } | null = null
  for (const o of options) {
    for (const l of o.labels) {
      const n = norm(l)
      if (!n) continue
      if (t.includes(n) || (t.length >= 3 && n.includes(t))) {
        if (!best || n.length > best.len) best = { v: o.value, len: n.length }
      }
    }
  }
  return best ? best.v : null
}

const TA_NUM: [string, number][] = [
  ['அரை', 0.5], ['ஒன்றரை', 1.5], ['ஒண்ணரை', 1.5], ['இரண்டரை', 2.5], ['ரெண்டரை', 2.5],
  ['ஒன்று', 1], ['ஒண்ணு', 1], ['ஒரு', 1], ['இரண்டு', 2], ['ரெண்டு', 2], ['மூன்று', 3], ['மூணு', 3], ['நான்கு', 4], ['நாலு', 4],
  ['ஐந்து', 5], ['அஞ்சு', 5], ['ஆறு', 6], ['ஏழு', 7], ['எட்டு', 8], ['ஒன்பது', 9], ['பத்து', 10], ['இருபது', 20], ['முப்பது', 30],
  ['நாற்பது', 40], ['ஐம்பது', 50], ['அறுபது', 60],
]
const EN_NUM: [string, number][] = [['half', 0.5], ['one', 1], ['two', 2], ['three', 3], ['four', 4], ['five', 5], ['six', 6], ['seven', 7],
  ['eight', 8], ['nine', 9], ['ten', 10], ['twenty', 20], ['thirty', 30], ['forty', 40], ['fifty', 50], ['sixty', 60]]

export function parseNumber(text: string): number | null {
  const d = text.match(/\d+(\.\d+)?/)
  if (d) return parseFloat(d[0])
  for (const [w, n] of [...TA_NUM, ...EN_NUM]) if (text.toLowerCase().includes(w)) return n
  return null
}
