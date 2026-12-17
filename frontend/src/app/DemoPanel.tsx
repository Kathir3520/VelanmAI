import { useTranslation } from 'react-i18next'
import { useApp } from '../lib/store'

/** Hidden demo controls (filled in Phase 4). */
export function DemoPanel() {
  const { t } = useTranslation()
  const { demoOpen, setDemoOpen } = useApp()
  if (!demoOpen) return null
  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-end" onClick={() => setDemoOpen(false)}>
      <div className="bg-white w-full max-w-[480px] mx-auto rounded-t-3xl p-5" onClick={(e) => e.stopPropagation()}>
        <h2 className="text-xl font-bold mb-3">{t('demo.title')}</h2>
      </div>
    </div>
  )
}
