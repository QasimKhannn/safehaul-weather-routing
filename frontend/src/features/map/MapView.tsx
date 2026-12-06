import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import IconButton from '@mui/material/IconButton'
import LinearProgress from '@mui/material/LinearProgress'
import Paper from '@mui/material/Paper'
import { useTheme } from '@mui/material/styles'
import {
  Map as MapLibreMap,
  FullscreenControl,
  NavigationControl,
  Popup,
  type GeoJSONSource,
  setWorkerUrl,
  type MapMouseEvent,
} from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import maplibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import type { Checkpoint, Route } from '../../api/schemas'
import { HeatmapOverlay } from '../heatmap/HeatmapOverlay'
import {
  ROUTE_OTHER_COLOR,
  ROUTE_RECOMMENDED_CASING,
  ROUTE_SELECTED_COLOR,
  theme as appTheme,
} from '../../theme/theme'
import { CheckpointDetails } from './CheckpointDetails'
import { MapLegend } from './MapLegend'
import { boundsOfRoutes, checkpointsGeoJson, routeLinesGeoJson } from './routeLayers'

// MapLibre finds its worker from import.meta.url at runtime, which Vite cannot see, so the
// worker would be missing from both the dev server and the build. Vite bundles it here instead.
setWorkerUrl(maplibreWorkerUrl)

const STYLE_URL = 'https://tiles.openfreemap.org/styles/positron'
const INITIAL_VIEW = { center: [-98.5, 39.5] as [number, number], zoom: 3.2 }
const ROUTES_SOURCE = 'routes'
const CHECKPOINTS_SOURCE = 'checkpoints'
const ROUTE_LINE_LAYER = 'route-line'
const CHECKPOINT_LAYER = 'checkpoint-circles'
const CLICK_TOLERANCE_PX = 6
const emptyCollection = (): GeoJSON.FeatureCollection => ({
  type: 'FeatureCollection',
  features: [],
})

interface MapViewProps {
  routes: readonly Route[]
  selectedRouteId: string | null
  recommendedRouteId: string | null
  selectedCheckpoint: Checkpoint | null
  onSelectRoute: (routeId: string) => void
  onSelectCheckpoint: (index: number | null) => void
  loading: boolean
  /**
   * Narrow-screen mode: the map needs two fingers or Ctrl+scroll so the page can scroll past it,
   * and checkpoint details show as a card across the map instead of a popup that cannot fit.
   */
  compact: boolean
  /** The plan's heatmap, fetched once and drawn under the routes (HM-1..4). */
  heatmapId: string | null
  /** The heatmap expired: run the last search again. */
  onHeatmapExpired: () => void
}

function addRouteLayers(map: MapLibreMap) {
  // Map layers live outside React, so they read the app theme object directly.
  const { paper } = appTheme.palette.background
  const ink = appTheme.palette.text.primary
  map.addSource(ROUTES_SOURCE, { type: 'geojson', data: emptyCollection() })
  map.addSource(CHECKPOINTS_SOURCE, { type: 'geojson', data: emptyCollection() })
  // Expressions are written inline so MapLibre's types can check each one in place.
  map.addLayer({
    id: 'route-casing',
    type: 'line',
    source: ROUTES_SOURCE,
    layout: {
      'line-join': 'round',
      'line-cap': 'round',
      'line-sort-key': ['case', ['boolean', ['get', 'selected'], false], 1, 0],
    },
    paint: {
      'line-color': [
        'case',
        ['boolean', ['get', 'recommended'], false],
        ROUTE_RECOMMENDED_CASING,
        paper,
      ],
      'line-width': ['case', ['boolean', ['get', 'selected'], false], 11, 9],
    },
  })
  map.addLayer({
    id: ROUTE_LINE_LAYER,
    type: 'line',
    source: ROUTES_SOURCE,
    layout: {
      'line-join': 'round',
      'line-cap': 'round',
      'line-sort-key': ['case', ['boolean', ['get', 'selected'], false], 1, 0],
    },
    paint: {
      'line-color': [
        'case',
        ['boolean', ['get', 'selected'], false],
        ROUTE_SELECTED_COLOR,
        ROUTE_OTHER_COLOR,
      ],
      'line-width': ['case', ['boolean', ['get', 'selected'], false], 6, 4],
    },
  })
  // A text label too, so the recommendation is not shown by line styling alone.
  map.addLayer({
    id: 'route-recommended-label',
    type: 'symbol',
    source: ROUTES_SOURCE,
    filter: ['boolean', ['get', 'recommended'], false],
    layout: {
      'symbol-placement': 'line',
      'symbol-spacing': 320,
      'text-field': ['concat', 'Recommended: Route ', ['get', 'routeId']],
      'text-font': ['Noto Sans Bold'],
      'text-size': 12,
      'text-offset': [0, -1.2],
      'text-keep-upright': true,
    },
    paint: {
      'text-color': ROUTE_RECOMMENDED_CASING,
      'text-halo-color': paper,
      'text-halo-width': 2,
    },
  })
  map.addLayer({
    id: CHECKPOINT_LAYER,
    type: 'circle',
    source: CHECKPOINTS_SOURCE,
    paint: {
      'circle-color': ['get', 'color'],
      'circle-radius': ['case', ['boolean', ['get', 'selected'], false], 9, 6],
      'circle-stroke-color': ['case', ['boolean', ['get', 'selected'], false], ink, paper],
      'circle-stroke-width': ['case', ['boolean', ['get', 'selected'], false], 3, 2],
    },
  })
}

/** UI-1, UI-2: all routes, the selected one emphasised, its checkpoints coloured by risk. */
export function MapView({
  routes,
  selectedRouteId,
  recommendedRouteId,
  selectedCheckpoint,
  onSelectRoute,
  onSelectCheckpoint,
  loading,
  compact,
  heatmapId,
  onHeatmapExpired,
}: MapViewProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<MapLibreMap | null>(null)
  const popupRef = useRef<Popup | null>(null)
  const [popupNode] = useState(() => document.createElement('div'))
  // MapLibre takes plain pixel numbers, so theme spacing is converted from its CSS string.
  const theme = useTheme()
  const fitPadding = parseFloat(theme.spacing(6))
  const popupOffset = parseFloat(theme.spacing(1.5))
  const [mapReady, setMapReady] = useState(false)
  const [mapFailed, setMapFailed] = useState(false)

  // One click handler decides what a click means: a checkpoint opens its details, another
  // route's line selects that route, anything else closes the details.
  const handleMapClick = useEffectEvent((checkpointIndex: unknown, routeId: unknown) => {
    if (typeof checkpointIndex === 'number') onSelectCheckpoint(checkpointIndex)
    else if (typeof routeId === 'string' && routeId !== selectedRouteId) onSelectRoute(routeId)
    else if (selectedCheckpoint) onSelectCheckpoint(null)
  })
  const handlePopupClosed = useEffectEvent(() => {
    if (selectedCheckpoint) onSelectCheckpoint(null)
  })

  useEffect(() => {
    const container = containerRef.current
    if (!container) return
    const map = new MapLibreMap({
      container,
      style: STYLE_URL,
      ...INITIAL_VIEW,
      attributionControl: { compact: true },
    })
    map.addControl(new NavigationControl({ showCompass: false }), 'top-right')
    // The map's parent box, so the heatmap card and legend stay on screen in full screen.
    map.addControl(
      new FullscreenControl({ container: container.parentElement ?? container }),
      'top-right',
    )
    map.on('error', (event) => {
      console.error('Map error', event.error)
      if (!map.isStyleLoaded()) setMapFailed(true)
    })
    map.on('load', () => {
      addRouteLayers(map)
      setMapFailed(false)
      setMapReady(true)
    })
    map.on('click', (event: MapMouseEvent) => {
      if (!map.getLayer(CHECKPOINT_LAYER)) return
      // A few pixels of slack so thin lines and small dots are easy to hit, including by touch.
      const { x, y } = event.point
      const area: [[number, number], [number, number]] = [
        [x - CLICK_TOLERANCE_PX, y - CLICK_TOLERANCE_PX],
        [x + CLICK_TOLERANCE_PX, y + CLICK_TOLERANCE_PX],
      ]
      const [checkpoint] = map.queryRenderedFeatures(area, { layers: [CHECKPOINT_LAYER] })
      const [route] = map.queryRenderedFeatures(area, { layers: [ROUTE_LINE_LAYER] })
      handleMapClick(checkpoint?.properties.index, route?.properties.routeId)
    })
    for (const layer of [CHECKPOINT_LAYER, ROUTE_LINE_LAYER]) {
      map.on('mouseenter', layer, () => {
        map.getCanvas().style.cursor = 'pointer'
      })
      map.on('mouseleave', layer, () => {
        map.getCanvas().style.cursor = ''
      })
    }
    mapRef.current = map
    return () => {
      map.remove()
      mapRef.current = null
      popupRef.current = null
      // A remount (StrictMode, hot reload) builds a new map that must load its layers again.
      setMapReady(false)
    }
  }, [])

  useEffect(() => {
    const handler = mapRef.current?.cooperativeGestures
    if (!handler) return
    if (compact) handler.enable()
    else handler.disable()
  }, [mapReady, compact])

  useEffect(() => {
    const map = mapRef.current
    if (!mapReady || !map) return
    const logFailure = (error: unknown) => {
      console.error('Map source update failed', error)
    }
    map
      .getSource<GeoJSONSource>(ROUTES_SOURCE)
      ?.setData(routeLinesGeoJson(routes, selectedRouteId, recommendedRouteId))
      .catch(logFailure)
    map
      .getSource<GeoJSONSource>(CHECKPOINTS_SOURCE)
      ?.setData(checkpointsGeoJson(routes, selectedRouteId, selectedCheckpoint?.index ?? null))
      .catch(logFailure)
  }, [mapReady, routes, selectedRouteId, recommendedRouteId, selectedCheckpoint])

  useEffect(() => {
    const map = mapRef.current
    const bounds = boundsOfRoutes(routes)
    if (!mapReady || !map || !bounds) return
    map.fitBounds(bounds, { padding: fitPadding, duration: 600 })
  }, [mapReady, routes, fitPadding])

  useEffect(() => {
    const map = mapRef.current
    if (!mapReady || !map) return
    if (!selectedCheckpoint || compact) popupRef.current?.remove()
    if (!selectedCheckpoint) return
    if (compact) {
      // Keep the dot in the top half, clear of the details card along the bottom.
      map.easeTo({
        center: selectedCheckpoint.coord,
        offset: [0, -map.getContainer().clientHeight / 4],
      })
      return
    }
    if (!popupRef.current) {
      popupRef.current = new Popup({
        offset: popupOffset,
        maxWidth: '300px',
        closeOnClick: false,
        // Keep focus where the user chose the checkpoint (e.g. the trip timeline), not in the map.
        focusAfterOpen: false,
      }).setDOMContent(popupNode)
      popupRef.current.on('close', () => {
        handlePopupClosed()
      })
    }
    popupRef.current.setLngLat(selectedCheckpoint.coord)
    // addTo() on an open popup removes it first, firing 'close', which would clear the selection
    // just made. An open popup only needs to move.
    if (!popupRef.current.isOpen()) popupRef.current.addTo(map)
    if (!map.getBounds().contains(selectedCheckpoint.coord)) {
      map.easeTo({ center: selectedCheckpoint.coord })
    }
  }, [mapReady, selectedCheckpoint, popupNode, compact, popupOffset])

  // Escape closes the checkpoint details from anywhere, as the close button does.
  useEffect(() => {
    if (!selectedCheckpoint) return
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') handlePopupClosed()
    }
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [selectedCheckpoint])

  return (
    <Box sx={{ position: 'relative', width: '100%', height: '100%' }}>
      <Box
        ref={containerRef}
        role="region"
        aria-label="Map of route options"
        sx={{ position: 'absolute', inset: 0 }}
      />
      {loading && (
        <LinearProgress
          aria-label="Loading routes"
          sx={{ position: 'absolute', top: 0, left: 0, right: 0 }}
        />
      )}
      {mapFailed && (
        <Alert
          severity="warning"
          sx={{
            position: 'absolute',
            top: theme.spacing(2),
            left: theme.spacing(2),
            right: theme.spacing(2),
          }}
        >
          The map couldn’t load. Route results in the panel are still accurate.
        </Alert>
      )}
      {routes.length > 0 && heatmapId && (
        <HeatmapOverlay
          key={heatmapId}
          mapRef={mapRef}
          mapReady={mapReady}
          heatmapId={heatmapId}
          onExpired={onHeatmapExpired}
        />
      )}
      {routes.length > 0 && !(compact && selectedCheckpoint) && <MapLegend />}
      {selectedCheckpoint && selectedRouteId && compact && (
        <Paper
          role="dialog"
          aria-label="Checkpoint details"
          sx={{
            position: 'absolute',
            left: theme.spacing(1),
            right: theme.spacing(1),
            bottom: theme.spacing(1),
            p: 1.5,
            boxShadow: 4,
            // Above MapLibre's controls (z-index 2), which would otherwise cover the card.
            zIndex: 3,
          }}
        >
          <IconButton
            aria-label="Close checkpoint details"
            size="small"
            onClick={() => {
              onSelectCheckpoint(null)
            }}
            sx={{ position: 'absolute', top: theme.spacing(0.5), right: theme.spacing(0.5) }}
          >
            <span aria-hidden="true">×</span>
          </IconButton>
          <CheckpointDetails routeId={selectedRouteId} checkpoint={selectedCheckpoint} dense />
        </Paper>
      )}
      {selectedCheckpoint &&
        selectedRouteId &&
        !compact &&
        createPortal(
          <CheckpointDetails routeId={selectedRouteId} checkpoint={selectedCheckpoint} />,
          popupNode,
        )}
    </Box>
  )
}
