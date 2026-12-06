import { useEffect, useState } from 'react'
import { MIN_SUGGEST_CHARS, suggestPlaces } from '../../api/client'

/** Wait for a pause in typing, so each keystroke is not a request. */
const DEBOUNCE_MS = 300

/**
 * IN-6: place suggestions for what is typed, fetched after a pause. A newer text cancels
 * the older request. Suggestions are a convenience: when they fail the field still takes
 * free text, so the failure is logged and the list is just empty.
 */
export function usePlaceSuggestions(text: string, enabled: boolean): string[] {
  const [result, setResult] = useState<{ text: string; labels: string[] }>({
    text: '',
    labels: [],
  })
  const query = text.trim()
  const wanted = enabled && query.length >= MIN_SUGGEST_CHARS

  useEffect(() => {
    if (!wanted) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      suggestPlaces(query, controller.signal)
        .then((labels) => {
          setResult({ text: query, labels })
        })
        .catch((error: unknown) => {
          if (error instanceof DOMException && error.name === 'AbortError') return
          console.warn('Place suggestions failed', error)
          setResult({ text: query, labels: [] })
        })
    }, DEBOUNCE_MS)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [query, wanted])

  // Older answers stay visible while the next one loads, but never for a cleared field.
  return wanted ? result.labels : []
}
