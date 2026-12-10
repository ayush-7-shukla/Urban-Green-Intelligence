import { useEffect, useMemo, useState } from 'react'
import { GeoJSON, MapContainer, TileLayer, useMap } from 'react-leaflet'
import L, { type PathOptions } from 'leaflet'
import { Compass, Layers, MapPin, WifiOff } from 'lucide-react'
import type { FeatureCollection, HeatRiskCell } from '../../types/api'
import { colorFor, range, scaleLabel, type ScaleMode } from '../../utils/colors'
import { number } from '../../utils/format'

function FitGeo({ data, resetKey }: { data: FeatureCollection; resetKey: string }) {
  const map = useMap()
  useEffect(() => {
    if (!data.features.length) return
    const bounds = L.geoJSON(data as GeoJSON.FeatureCollection).getBounds()
    if (bounds.isValid()) map.fitBounds(bounds.pad(0.12), { animate: false, maxZoom: 15 })
  }, [data, map, resetKey])
  return null
}
function ScaleControl() {
  const map = useMap()
  useEffect(() => { const control = L.control.scale({ imperial: false, maxWidth: 110 }); control.addTo(map); return () => { control.remove() } }, [map])
  return null
}
function MapToolbar({ onToggleTiles, tiles, onFit }: { onToggleTiles: () => void; tiles: boolean; onFit: () => void }) {
  return <div className="map-toolbar"><button onClick={onFit} title="Fit to study geometry"><Compass size={15} /> Fit area</button><button onClick={onToggleTiles} title="Toggle optional OpenStreetMap tiles"><Layers size={15} /> {tiles ? 'Hide basemap' : 'Basemap'}</button></div>
}
function Legend({ mode, bounds }: { mode: ScaleMode; bounds: [number, number] }) {
  return <div className="map-legend"><small>{scaleLabel[mode]}</small><div className={`legend-ramp ${mode}`}><i /></div><div className="legend-values"><span>{number(bounds[0], 2)}</span><span className="nodata-key"><i /> No data</span><span>{number(bounds[1], 2)}</span></div></div>
}

export function StudyRegionMap({ data, onSelect, selectedSlug }: { data: FeatureCollection; onSelect?: (region: string) => void; selectedSlug?: string }) {
  const [tiles, setTiles] = useState(false), [reset, setReset] = useState(0)
  const fit = () => setReset(x => x + 1)
  const style = (feature?: GeoJSON.Feature): PathOptions => {
    const p = feature?.properties ?? {}, active = p.region_slug === selectedSlug
    return { color: active ? '#0f5132' : '#23764b', weight: active ? 3 : 1.6, opacity: 0.95, fillColor: active ? '#22c55e' : '#86efac', fillOpacity: active ? 0.48 : 0.24 }
  }
  return <div className="map-frame region-map"><MapContainer center={[30.34, 78.04]} zoom={11} scrollWheelZoom preferCanvas className="leaflet-map" zoomControl>
    {tiles && <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />}
    <FitGeo data={data} resetKey={`${selectedSlug ?? 'all'}-${reset}`} /><ScaleControl />
    <GeoJSON key={`${selectedSlug ?? 'all'}-${reset}`} data={data as GeoJSON.FeatureCollection} style={style} onEachFeature={(f, layer) => {
      const p = f.properties ?? {}, name = String(p.region_name ?? p.name ?? 'Study region')
      layer.bindTooltip(`<strong>${name}</strong><br/>Region ${p.region_id ?? ''} · ${(p.area_km2 ?? '—')} km²`, { sticky: true })
      layer.on('click', () => onSelect?.(String(p.region_slug ?? name.toLowerCase().replaceAll(' ', '_'))))
    }} />
  </MapContainer><MapToolbar tiles={tiles} onToggleTiles={() => setTiles(v => !v)} onFit={fit} /><div className="map-attribution"><MapPin size={12} /> Dehradun study regions · WGS84</div>{!tiles && <div className="offline-chip"><WifiOff size={12} /> Offline map</div>}</div>
}

export function GridMap({ geometry, boundaries, values, mode, onSelect, selectedId, resetKey, ariaLabel = 'Authoritative grid map', scaleValues }: { geometry: FeatureCollection; boundaries?: FeatureCollection; values: Map<string, number | null>; mode: ScaleMode; onSelect: (id: string) => void; selectedId?: string; resetKey: string; ariaLabel?: string; scaleValues?: Array<number | null | undefined> }) {
  const [tiles, setTiles] = useState(false), [reset, setReset] = useState(0)
  const colorRange = useMemo(() => range(scaleValues ?? [...values.values()], mode), [values, mode, scaleValues])
  const style = (feature?: GeoJSON.Feature): PathOptions => {
    const id = String(feature?.properties?.grid_id ?? ''), value = values.get(id)
    const selected = id === selectedId
    return { color: selected ? '#102e24' : '#ffffff', weight: selected ? 2.4 : 0.7, opacity: 0.92, fillColor: colorFor(value, mode, colorRange), fillOpacity: value == null ? 0.74 : 0.82 }
  }
  const fit = () => setReset(v => v + 1)
  return <div className="map-frame data-map" aria-label={ariaLabel}><MapContainer center={[30.34, 78.04]} zoom={13} scrollWheelZoom preferCanvas className="leaflet-map" zoomControl>
    {tiles && <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />}
    <FitGeo data={geometry} resetKey={`${resetKey}-${reset}`} /><ScaleControl />
    {boundaries && <GeoJSON key={`boundary-${resetKey}`} data={boundaries as GeoJSON.FeatureCollection} style={{ color: '#183e2f', weight: 2, fillOpacity: 0, interactive: false }} />}
    <GeoJSON key={`${resetKey}-${mode}-${selectedId ?? ''}-${reset}`} data={geometry as GeoJSON.FeatureCollection} style={style} onEachFeature={(feature, layer) => {
      const id = String(feature.properties?.grid_id ?? 'Unknown grid'), region = String(feature.properties?.region_name ?? '')
      const value = values.get(id)
      layer.bindTooltip(`<strong>${id}</strong><br/>${region}<br/>${value == null ? 'No observation' : `${number(value)} ${mode === 'lst' || mode === 'error' ? '°C' : ''}`}`, { sticky: true })
      layer.on('click', () => onSelect(id))
    }} />
  </MapContainer><MapToolbar tiles={tiles} onToggleTiles={() => setTiles(v => !v)} onFit={fit} /><Legend mode={mode} bounds={colorRange} /><div className="map-attribution">Authoritative 100 m grid · 400 assigned cells</div>{!tiles && <div className="offline-chip"><WifiOff size={12} /> Offline map</div>}</div>
}

export type HeatRiskLayer = 'heat-risk' | 'predicted-lst' | 'observed-risk' | 'observed-lst' | 'error'
const heatColors: Record<string, string> = { low: '#278452', moderate: '#e8aa28', high: '#d94c48', no_data: '#b8c2bc' }
const heatLabels: Record<HeatRiskLayer, string> = { 'heat-risk': 'Heat Risk', 'predicted-lst': 'Predicted LST (°C)', 'observed-risk': 'Observed Heat Risk · retrospective', 'observed-lst': 'Observed LST (°C) · retrospective', error: 'Prediction Error (°C) · retrospective' }
const categoryText: Record<string, string> = { low: 'Low', moderate: 'Moderate', high: 'High', no_data: 'No data' }

export function HeatRiskMap({ geometry, boundaries, cells, layer, onSelect, selectedId, resetKey }: { geometry: FeatureCollection; boundaries?: FeatureCollection; cells: HeatRiskCell[]; layer: HeatRiskLayer; onSelect: (id: string) => void; selectedId?: string; resetKey: string }) {
  const [tiles, setTiles] = useState(false), [reset, setReset] = useState(0)
  const fit = () => setReset(value => value + 1)
  const byId = useMemo(() => new Map(cells.map(cell => [cell.grid_id, cell])), [cells])
  const numericValues = useMemo(() => cells.map(cell => layer === 'predicted-lst' ? cell.predicted_LST_Celsius : layer === 'observed-lst' ? cell.observed_LST_Celsius_retrospective : layer === 'error' ? cell.prediction_error_predicted_minus_observed_celsius : null), [cells, layer])
  const scaleMode: ScaleMode = layer === 'error' ? 'error' : 'lst'
  const bounds: [number, number] = layer === 'predicted-lst' || layer === 'observed-lst' ? [0, 50] : range(numericValues, scaleMode)
  const categoryFor = (cell?: HeatRiskCell) => !cell ? 'no_data' : layer === 'observed-risk' ? cell.observed_category_retrospective : cell.predicted_category
  const style = (feature?: GeoJSON.Feature): PathOptions => {
    const id = String(feature?.properties?.grid_id ?? ''), cell = byId.get(id), value = numericValues[0] === undefined ? null : (layer === 'predicted-lst' ? cell?.predicted_LST_Celsius : layer === 'observed-lst' ? cell?.observed_LST_Celsius_retrospective : layer === 'error' ? cell?.prediction_error_predicted_minus_observed_celsius : null)
    const categorical = layer === 'heat-risk' || layer === 'observed-risk'
    const fill = categorical ? heatColors[categoryFor(cell)] : colorFor(value, scaleMode, bounds)
    return { color: id === selectedId ? '#173b2a' : '#ffffff', weight: id === selectedId ? 2.2 : 0.7, opacity: 0.95, fillColor: fill, fillOpacity: 0.86 }
  }
  return <div className="map-frame data-map heat-risk-map" aria-label={heatLabels[layer]}><MapContainer center={[30.34, 78.04]} zoom={13} scrollWheelZoom preferCanvas className="leaflet-map" zoomControl>
    {tiles && <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />}
    <FitGeo data={geometry} resetKey={`${resetKey}-${reset}`} /><ScaleControl />
    {boundaries && <GeoJSON key={`boundary-${resetKey}`} data={boundaries as GeoJSON.FeatureCollection} style={{ color: '#183e2f', weight: 2, fillOpacity: 0, interactive: false }} />}
    <GeoJSON key={`${resetKey}-${layer}-${selectedId ?? ''}-${reset}`} data={geometry as GeoJSON.FeatureCollection} style={style} onEachFeature={(feature, leafletLayer) => {
      const id = String(feature.properties?.grid_id ?? 'Unknown grid'), cell = byId.get(id), categorical = layer === 'heat-risk' || layer === 'observed-risk'
      const value = layer === 'predicted-lst' ? cell?.predicted_LST_Celsius : layer === 'observed-lst' ? cell?.observed_LST_Celsius_retrospective : layer === 'error' ? cell?.prediction_error_predicted_minus_observed_celsius : null
      const content = categorical ? categoryText[categoryFor(cell)] : value == null ? 'No data' : `${number(value, 2)} °C`
      leafletLayer.bindTooltip(`<strong>${id}</strong><br/>${cell?.predicted_category ? categoryText[categoryFor(cell)] : 'No data'}<br/>${content}`, { sticky: true })
      leafletLayer.on('click', () => onSelect(id))
    }} />
  </MapContainer>
  <MapToolbar tiles={tiles} onToggleTiles={() => setTiles(value => !value)} onFit={fit} />
  {(layer === 'heat-risk' || layer === 'observed-risk') ? <div className="heat-risk-legend" aria-label="Heat-risk category legend">{[['low','Low'],['moderate','Moderate'],['high','High'],['no_data','No data']].map(([key,label]) => <span key={key}><i style={{ background: heatColors[key] }} />{label}</span>)}</div> : <Legend mode={scaleMode} bounds={bounds} />}
  <div className="map-attribution">Permanent 100 m grid · category source: backend</div>{!tiles && <div className="offline-chip"><WifiOff size={12} /> Offline map</div>}</div>
}
