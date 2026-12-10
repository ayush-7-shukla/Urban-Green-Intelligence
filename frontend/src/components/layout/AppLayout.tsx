import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { BarChart3, ChevronLeft, ChevronRight, Clock3, Leaf, MapPinned, Menu, Satellite, Sprout, ThermometerSun, X } from 'lucide-react'
import { useState } from 'react'
import { api } from '../../api/endpoints'

const nav = [
  { to: '/', label: 'Overview', icon: BarChart3, end: true },
  { to: '/heat-risk', label: 'Heat Risk Forecast', icon: ThermometerSun },
  { to: '/vegetation', label: 'Vegetation Monitoring', icon: Leaf },
  { to: '/historical', label: 'Historical Trends', icon: Clock3 },
  { to: '/research', label: 'Research & Analytics', icon: Satellite },
]
const titleByPath: Record<string, string> = {
  '/': 'Overview', '/heat-risk': 'Heat Risk Forecast', '/forecast': 'Research & Analytics',
  '/vegetation': 'Vegetation Monitoring', '/historical': 'Historical Trends',
  '/research': 'Research & Analytics', '/models': 'Research & Analytics', '/prediction-lab': 'Research & Analytics',
}
export function AppLayout() {
  const [collapsed, setCollapsed] = useState(false), [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()
  const health = useQuery({ queryKey: ['ready'], queryFn: ({ signal }) => api.ready(signal), refetchInterval: 30_000, retry: false })
  const ready = health.data?.data.status === 'ready'
  const title = titleByPath[location.pathname] || 'Urban Green Intelligence'
  return <div className="app-shell">
    {mobileOpen && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}
    <aside className={`sidebar ${collapsed ? 'sidebar-collapsed' : ''} ${mobileOpen ? 'sidebar-mobile-open' : ''}`}>
      <div className="brand-row"><div className="brand-mark"><Sprout size={22} /></div>{!collapsed && <div><strong>UGI</strong><small>Urban Green Intelligence</small></div>}<button className="icon-button mobile-close" aria-label="Close menu" onClick={() => setMobileOpen(false)}><X size={18} /></button></div>
      <div className="side-label">EXPLORE</div>
      <nav aria-label="Main navigation">{nav.map(item => <NavLink key={item.to} to={item.to} end={item.end} title={collapsed ? item.label : undefined} className={({ isActive }) => `nav-link ${isActive || (item.to === '/research' && location.pathname === '/research') ? 'active' : ''}`} onClick={() => setMobileOpen(false)}><item.icon size={19} strokeWidth={1.8} /><span>{item.label}</span></NavLink>)}</nav>
      {!collapsed && <div className="sidebar-note"><Satellite size={18} /><div><strong>Research prototype</strong><span>Archived data mode</span></div></div>}
      <div className="sidebar-bottom"><span>UGI · v1.0</span><button className="icon-button collapse-button" onClick={() => setCollapsed(v => !v)} aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>{collapsed ? <ChevronRight size={17} /> : <ChevronLeft size={17} />}</button></div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div className="topbar-leading"><button className="icon-button mobile-menu" aria-label="Open menu" onClick={() => setMobileOpen(true)}><Menu size={20} /></button><div className="breadcrumb"><span>Workspace</span><b>/</b><strong>{title}</strong></div></div><div className="topbar-meta"><span className="location-chip"><MapPinned size={15} /> Dehradun, Uttarakhand</span><span className={`connection ${ready ? 'connected' : health.isLoading ? 'checking' : 'disconnected'}`}><i />{ready ? 'Backend ready' : health.isLoading ? 'Checking API' : 'Backend offline'}</span></div></header>
      <main className="page-content"><Outlet /></main>
      <footer className="app-footer"><span>Satellite-powered environmental intelligence</span><span>Archived validation research · Not a live forecast</span></footer>
    </div>
  </div>
}
