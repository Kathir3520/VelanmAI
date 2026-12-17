import { api, audioUrl } from './api'

/** Plays a queue of audio URLs one after another; falls back to browser speech. */
class AudioQueue {
  private queue: string[] = []
  private el: HTMLAudioElement | null = null
  private playing = false
  onChange: ((playing: boolean) => void) | null = null

  push(url: string) { this.queue.push(url); if (!this.playing) this.next() }
  playAll(urls: string[]) { this.stop(); urls.forEach((u) => this.queue.push(u)); this.next() }
  stop() {
    this.queue = []
    if (this.el) { this.el.pause(); this.el = null }
    if ('speechSynthesis' in window) speechSynthesis.cancel()
    this.setPlaying(false)
  }
  isPlaying() { return this.playing }
  private setPlaying(p: boolean) { this.playing = p; this.onChange?.(p) }
  private next() {
    const url = this.queue.shift()
    if (!url) { this.setPlaying(false); return }
    this.setPlaying(true)
    this.el = new Audio(url)
    this.el.onended = () => this.next()
    this.el.onerror = () => this.next()
    this.el.play().catch(() => this.next())
  }
}
export const player = new AudioQueue()

export function speakBrowser(text: string, lang: string) {
  if (!('speechSynthesis' in window)) return
  const u = new SpeechSynthesisUtterance(text)
  u.lang = lang === 'ta' ? 'ta-IN' : 'en-IN'
  speechSynthesis.speak(u)
}

/** Speak text: use saved audio if given, else ask backend TTS, else browser voice. */
export async function speak(text: string, lang: string, savedUrls?: (string | null | undefined)[]) {
  const urls = (savedUrls || []).map((u) => audioUrl(u)).filter(Boolean) as string[]
  if (urls.length) { player.playAll(urls); return }
  try {
    const r = await api<{ urls: string[] }>('/speech/tts', { method: 'POST', json: { text, lang } })
    if (r.urls?.length) { player.playAll(r.urls.map((u) => audioUrl(u)!)); return }
  } catch {}
  player.stop()
  speakBrowser(text, lang)
}
