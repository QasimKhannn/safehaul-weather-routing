import type { Map as MapLibreMap } from 'maplibre-gl'
import { type RefObject, useCallback, useEffect, useRef } from 'react'
import type { HeatmapResponse } from '../../api/schemas'
import {
  HEATMAP_LAYER,
  HEATMAP_OPACITY,
  HEATMAP_SOURCE,
  heatmapFillColor,
  heatmapGeoJson,
} from './heatmapLayer'

/**
 * Adds the heatmap source and fill layer once per heatmap, and returns `showHour`, which
 * recolours the layer for an hour by swapping its fill-color expression (HM-4, NF-1). Calls
 * are coalesced to one paint update per animation frame, however fast the slider moves.
 */
export function useHeatmapLayer(
  mapRef: RefObject<MapLibreMap | null>,
  mapReady: boolean,
  heatmap: HeatmapResponse | null,
  visible: boolean,
) {
  const pendingHour = useRef(0)
  const frame = useRef<number | null>(null)

  useEffect(() => {
    const map = mapRef.current
    if (!mapReady || !map || !heatmap) return
    // Built once per heatmap. The hour slider never touches the source again.
    map.addSource(HEATMAP_SOURCE, { type: 'geojson', data: heatmapGeoJson(heatmap) })
    // Under the base map's labels and the route layers, so both stay on top.
    const firstLabel = map.getStyle().layers.find((layer) => layer.type === 'symbol')?.id
    map.addLayer(
      {
        id: HEATMAP_LAYER,
        type: 'fill',
        source: HEATMAP_SOURCE,
        paint: {
          'fill-color': heatmapFillColor(pendingHour.current),
          'fill-opacity': HEATMAP_OPACITY,
          // Antialiased edges overlap and show as faint seams between neighbouring cells.
          'fill-antialias': false,
        },
      },
      firstLabel,
    )
    // MapView may remove the map before this cleanup runs; a removed map takes no more calls.
    let mapRemoved = false
    const onMapRemoved = () => {
      mapRemoved = true
    }
    map.once('remove', onMapRemoved)
    return () => {
      map.off('remove', onMapRemoved)
      if (mapRemoved) return
      map.removeLayer(HEATMAP_LAYER)
      map.removeSource(HEATMAP_SOURCE)
    }
  }, [mapRef, mapReady, heatmap])

  useEffect(() => {
    const map = mapRef.current
    if (!mapReady || !map?.getLayer(HEATMAP_LAYER)) return
    map.setLayoutProperty(HEATMAP_LAYER, 'visibility', visible ? 'visible' : 'none')
  }, [mapRef, mapReady, heatmap, visible])

  useEffect(
    () => () => {
      if (frame.current !== null) cancelAnimationFrame(frame.current)
    },
    [],
  )

  const showHour = useCallback(
    (hour: number) => {
      pendingHour.current = hour
      if (frame.current !== null) return
      frame.current = requestAnimationFrame(() => {
        frame.current = null
        const map = mapRef.current
        if (!map?.getLayer(HEATMAP_LAYER)) return
        map.setPaintProperty(HEATMAP_LAYER, 'fill-color', heatmapFillColor(pendingHour.current))
      })
    },
    [mapRef],
  )

  return showHour
}
