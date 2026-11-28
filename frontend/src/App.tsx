import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from '@/components/Layout'
import { Skeleton } from '@/components/ui'

const Overview = lazy(() => import('@/pages/Overview'))
const MapPage = lazy(() => import('@/pages/MapPage'))
const Predictions = lazy(() => import('@/pages/Predictions'))
const Alerts = lazy(() => import('@/pages/Alerts'))
const Pipeline = lazy(() => import('@/pages/Pipeline'))
const Reports = lazy(() => import('@/pages/Reports'))
const Assistant = lazy(() => import('@/pages/Assistant'))
const About = lazy(() => import('@/pages/About'))
const Traffic = lazy(() => import('@/pages/Domains').then((m) => ({ default: m.TrafficPage })))
const AirQuality = lazy(() => import('@/pages/Domains').then((m) => ({ default: m.AirQualityPage })))
const Weather = lazy(() => import('@/pages/Domains').then((m) => ({ default: m.WeatherPage })))
const Energy = lazy(() => import('@/pages/Domains').then((m) => ({ default: m.EnergyPage })))

function PageFallback() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-12 w-80" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-28" />)}</div>
      <Skeleton className="h-80" />
    </div>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          {[
            ['/', <Overview />], ['/map', <MapPage />], ['/traffic', <Traffic />], ['/air-quality', <AirQuality />], ['/weather', <Weather />],
            ['/energy', <Energy />], ['/predictions', <Predictions />], ['/alerts', <Alerts />], ['/pipeline', <Pipeline />],
            ['/reports', <Reports />], ['/assistant', <Assistant />], ['/about', <About />],
          ].map(([path, el]) => <Route key={path as string} path={path as string} element={<Suspense fallback={<PageFallback />}>{el}</Suspense>} />)}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
