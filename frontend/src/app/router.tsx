import { createBrowserRouter } from 'react-router-dom'
import { lazy, Suspense } from 'react'
import type { ReactNode } from 'react'
import { AppLayout } from '../components/layout/AppLayout'
import { LoadingPage } from '../components/common/States'

const OverviewPage = lazy(() => import('../pages/OverviewPage'))
const ForecastPage = lazy(() => import('../pages/ForecastPage'))
const VegetationPage = lazy(() => import('../pages/VegetationPage'))
const ModelAnalyticsPage = lazy(() => import('../pages/ModelAnalyticsPage'))
const HistoricalPage = lazy(() => import('../pages/HistoricalPage'))
const PredictionLabPage = lazy(() => import('../pages/PredictionLabPage'))
const NotFoundPage = lazy(() => import('../pages/NotFoundPage'))
const wrap = (node: ReactNode) => <Suspense fallback={<LoadingPage />}>{node}</Suspense>

export const router = createBrowserRouter([{ path: '/', element: <AppLayout />, children: [
  { index: true, element: wrap(<OverviewPage />) }, { path: 'forecast', element: wrap(<ForecastPage />) },
  { path: 'vegetation', element: wrap(<VegetationPage />) }, { path: 'models', element: wrap(<ModelAnalyticsPage />) },
  { path: 'historical', element: wrap(<HistoricalPage />) }, { path: 'prediction-lab', element: wrap(<PredictionLabPage />) },
  { path: '*', element: wrap(<NotFoundPage />) },
]}])
