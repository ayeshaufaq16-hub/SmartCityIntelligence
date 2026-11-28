import * as maplibregl from 'maplibre-gl'
import type { Map as MlMap, Marker } from 'maplibre-gl'
// MapLibre v6 runs tile parsing in an ES-module worker; let Vite bundle it and tell MapLibre where it is.
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
maplibregl.setWorkerUrl(workerUrl)
import { useEffect, useRef } from 'react'
import { useApp } from '@/context/AppContext'
import type { AreaSnapshot } from '@/lib/api'
import { aqiBand, fmt, riskColor } from '@/lib/utils'

export type MapLayer = 'risk' | 'traffic' | 'aqi' | 'energy'

/* Free CARTO basemaps (no API key). Tiles need internet; markers render regardless. */
const STYLE = {
  dark: 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json',
  light: 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json',
}

export function layerValue(a: AreaSnapshot, layer: MapLayer) {
  switch (layer) {
    case 'risk': return { value: a.avg_risk, label: `${fmt(a.avg_risk, 1)}`, color: riskColor(a.avg_risk), sub: 'score' }
    case 'traffic': {
      const c = a.congested_pct
      return { value: c, label: `${fmt(c, 0)}%`, color: c >= 30 ? 'var(--critical)' : c >= 18 ? 'var(--serious)' : c >= 8 ? 'var(--warning)' : 'var(--good)', sub: 'congested' }
    }
    case 'aqi': return { value: a.avg_aqi, label: fmt(a.avg_aqi), color: aqiBand(a.avg_aqi).color, sub: 'AQI' }
    case 'energy': {
      const pct = a.avg_energy_score
      return { value: a.total_energy, label: `${fmt(a.total_energy / 1000, 1)}k`, color: pct >= 75 ? 'var(--critical)' : pct >= 60 ? 'var(--serious)' : pct >= 45 ? 'var(--warning)' : 'var(--good)', sub: 'MWh' }
    }
  }
  return { value: 0, label: '', color: 'var(--accent)', sub: '' }
}

export function CityMap({ areas, layer, selected, onSelect, height = '100%', interactive = true }: {
  areas: AreaSnapshot[]; layer: MapLayer; selected?: string; onSelect?: (id: string) => void; height?: number | string; interactive?: boolean
}) {
  const { theme } = useApp()
  const el = useRef<HTMLDivElement>(null)
  const map = useRef<MlMap | null>(null)
  const markers = useRef<Marker[]>([])

  useEffect(() => {
    if (!el.current) return
    const m = new maplibregl.Map({
      container: el.current, style: STYLE[theme], center: [74.335, 31.475], zoom: 11.2, attributionControl: { compact: true },
      interactive, cooperativeGestures: false,
    })
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    m.fitBounds([[74.2554, 31.4237], [74.4160, 31.5220]], { padding: { top: 70, bottom: 70, left: 60, right: 60 }, duration: 0 })
    map.current = m
    return () => { m.remove(); map.current = null }
  }, [theme, interactive])

  useEffect(() => {
    const m = map.current
    if (!m) return
    markers.current.forEach((mk) => mk.remove())
    markers.current = areas.map((a) => {
      const v = layerValue(a, layer)
      const isSel = selected === a.area_id
      const node = document.createElement('button')
      node.setAttribute('aria-label', `${a.area_name}: ${v.label} ${v.sub}`)
      node.style.cssText = 'background:none;border:0;padding:0;cursor:pointer;'
      node.innerHTML = `
        <div style="display:flex;flex-direction:column;align-items:center;gap:4px;transform:translateY(-6px)">
          <div style="position:relative;display:flex;align-items:center;justify-content:center;width:${isSel ? 58 : 50}px;height:${isSel ? 58 : 50}px;border-radius:999px;
            background:color-mix(in srgb, ${v.color} 22%, transparent);border:2px solid ${v.color};box-shadow:0 0 0 ${isSel ? 4 : 0}px color-mix(in srgb, ${v.color} 35%, transparent), 0 6px 18px -6px rgba(0,0,0,.5);transition:all .2s">
            <span style="font:600 13px var(--font-sans);color:var(--text-primary);font-variant-numeric:tabular-nums">${v.label}</span>
          </div>
          <span style="font:600 11px var(--font-sans);color:var(--text-primary);background:var(--surface-1);border:1px solid var(--border);padding:2px 7px;border-radius:6px;white-space:nowrap">${a.area_name}</span>
        </div>`
      node.onclick = (e) => { e.stopPropagation(); onSelect?.(a.area_id) }
      return new maplibregl.Marker({ element: node, anchor: 'center' }).setLngLat([a.lon, a.lat]).addTo(m)
    })
  }, [areas, layer, selected, onSelect, theme])

  return <div ref={el} style={{ height, width: '100%' }} className="overflow-hidden rounded-xl" />
}
