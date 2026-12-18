import { create } from 'zustand'
import { persist } from 'zustand/middleware'

export type Lang = 'ta' | 'en'

interface AppState {
  language: Lang | null
  muted: boolean
  webSpeech: boolean
  setWebSpeech: (w: boolean) => void
  demoOpen: boolean
  setLanguage: (l: Lang) => void
  setMuted: (m: boolean) => void
  setDemoOpen: (o: boolean) => void
}

export const useApp = create<AppState>()(
  persist(
    (set) => ({
      language: null,
      muted: false,
      webSpeech: false,
      setWebSpeech: (webSpeech) => set({ webSpeech }),
      demoOpen: false,
      setLanguage: (language) => set({ language }),
      setMuted: (muted) => set({ muted }),
      setDemoOpen: (demoOpen) => set({ demoOpen }),
    }),
    { name: 'farm-app', partialize: (s) => ({ language: s.language, muted: s.muted, webSpeech: s.webSpeech }) },
  ),
)

/** Pick Tamil or English text from an object with *_ta / *_en fields. */
export function pick(obj: any, field: string, lang: string): string {
  if (!obj) return ''
  return obj[`${field}_${lang}`] ?? obj[`${field}_en`] ?? obj[field] ?? ''
}
