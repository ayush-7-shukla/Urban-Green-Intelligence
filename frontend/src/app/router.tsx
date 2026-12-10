import { createBrowserRouter } from 'react-router-dom'
import { lazy, Suspense } from 'react'
import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'
import { AppLayout } from '../components/layout/AppLayout'
import { LoadingPage } from '../components/common/States'

const OverviewPage = lazy(() => import('../pages/OverviewPage'))
const HeatRiskPage = lazy(() => import('../pages/HeatRiskPage'))
const VegetationPage = lazy(() => import('../pages/VegetationPage'))
const HistoricalPage = lazy(() => import('../pages/HistoricalPage'))
const ResearchAnalyticsPage = lazy(() => import('../pages/ResearchAnalyticsPage'))
const NotFoundPage = lazy(() => import('../pages/NotFoundPage'))
const wrap = (node: ReactNode) => <Suspense fallback={<LoadingPage />}>{node}</Suspense>
function LegacyResearchRoute({ tab }: { tab: string }) {
  const location = useLocation()
  const query = new URLSearchParams(location.search)
  query.set('tab', tab)
  return <Navigate replace to={`/research?${query.toString()}`} />
}

export const router = createBrowserRouter([{ path: '/', element: <AppLayout />, children: [
  { index: true, element: wrap(<OverviewPage />) }, { path: 'heat-risk', element: wrap(<HeatRiskPage />) },
  { path: 'forecast', element: <LegacyResearchRoute tab="forecast-details" /> },
  { path: 'vegetation', element: wrap(<VegetationPage />) }, { path: 'models', element: <LegacyResearchRoute tab="regression" /> },
  { path: 'historical', element: wrap(<HistoricalPage />) }, { path: 'prediction-lab', element: <LegacyResearchRoute tab="ai-lab" /> },
  { path: 'research', element: wrap(<ResearchAnalyticsPage />) },
  { path: '*', element: wrap(<NotFoundPage />) },
]}])
