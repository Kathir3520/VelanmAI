import { createBrowserRouter, Navigate } from 'react-router-dom'
import { Layout } from './Layout'
import { LanguageScreen } from '../features/language/LanguageScreen'
import { MyFarmScreen } from '../features/myfarm/MyFarmScreen'
import { ChatScreen } from '../features/ask/ChatScreen'
import { WeatherScreen } from '../features/weather/WeatherScreen'
import { MandiScreen } from '../features/mandi/MandiScreen'
import { ClaimScreen } from '../features/claim/ClaimScreen'
import { AboutScreen } from '../features/about/AboutScreen'
import { SchemesScreen } from '../features/schemes/SchemesScreen'
import { useApp } from '../lib/store'

function Home() {
  const lang = useApp((s) => s.language)
  return <Navigate to={lang ? '/farm' : '/language'} replace />
}

export const router = createBrowserRouter([
  { path: '/', element: <Home /> },
  { path: '/language', element: <LanguageScreen /> },
  {
    element: <Layout />,
    children: [
      { path: '/farm/*', element: <MyFarmScreen /> },
      { path: '/ask', element: <ChatScreen /> },
      { path: '/weather', element: <WeatherScreen /> },
      { path: '/mandi', element: <MandiScreen /> },
      { path: '/schemes', element: <SchemesScreen /> },
      { path: '/claim/*', element: <ClaimScreen /> },
      { path: '/about', element: <AboutScreen /> },
    ],
  },
])
