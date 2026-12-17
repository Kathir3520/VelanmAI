import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'
import ta from './ta.json'
import en from './en.json'
import { useApp } from '../lib/store'

i18n.use(initReactI18next).init({
  resources: { ta: { translation: ta }, en: { translation: en } },
  lng: useApp.getState().language || 'ta',
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
})
document.documentElement.lang = i18n.language
i18n.on('languageChanged', (l) => { document.documentElement.lang = l })
export default i18n
