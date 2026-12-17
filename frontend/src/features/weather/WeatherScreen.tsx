import { useTranslation } from 'react-i18next'

export function WeatherScreen() {
  const { t } = useTranslation()
  return <h1 className="text-2xl font-bold text-primary mt-3">{t('weather.title')}</h1>
}
