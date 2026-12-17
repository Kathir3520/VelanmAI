import { useTranslation } from 'react-i18next'

export function ClaimScreen() {
  const { t } = useTranslation()
  return <h1 className="text-2xl font-bold text-primary mt-3">{t('claim.title')}</h1>
}
