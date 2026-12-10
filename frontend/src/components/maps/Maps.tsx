import { useEffect, useMemo, useState } from 'react'
import { GeoJSON, MapContainer, TileLayer, useMap } from 'react-leaflet'
import L, { type PathOptions } from 'leaflet'
import { Compass, Layers, MapPin, WifiOff } from 'lucide-react'
import type { FeatureCollection } from '../../types/api'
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
