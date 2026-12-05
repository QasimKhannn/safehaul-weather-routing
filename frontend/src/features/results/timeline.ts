import type { Checkpoint } from '../../api/schemas'

/** Checkpoints in the order the truck reaches them (UI-8). */
export function checkpointsByEta(checkpoints: readonly Checkpoint[]): Checkpoint[] {
  return [...checkpoints].sort((a, b) => Date.parse(a.eta) - Date.parse(b.eta))
}

export type TimelineEntry =
  { kind: 'calm'; checkpoints: Checkpoint[] } | { kind: 'checkpoint'; checkpoint: Checkpoint }

/**
 * Folds each run of two or more Low checkpoints into one "calm" entry, so the timeline
 * leads with the checkpoints that need attention. Order is kept; nothing is dropped.
 */
export function groupCalmStretches(ordered: readonly Checkpoint[]): TimelineEntry[] {
  const entries: TimelineEntry[] = []
  let run: Checkpoint[] = []
  const flush = () => {
    if (run.length >= 2) entries.push({ kind: 'calm', checkpoints: run })
    else run.forEach((checkpoint) => entries.push({ kind: 'checkpoint', checkpoint }))
    run = []
  }
  for (const checkpoint of ordered) {
    if (checkpoint.risk === 'low') {
      run.push(checkpoint)
    } else {
      flush()
      entries.push({ kind: 'checkpoint', checkpoint })
    }
  }
  flush()
  return entries
}
