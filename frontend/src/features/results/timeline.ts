import type { Checkpoint } from '../../api/schemas'

/** Checkpoints in the order the truck reaches them (UI-8). */
export function checkpointsByEta(checkpoints: readonly Checkpoint[]): Checkpoint[] {
  return [...checkpoints].sort((a, b) => Date.parse(a.eta) - Date.parse(b.eta))
}
