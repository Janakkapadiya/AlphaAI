import { createContext, useContext } from 'react'
import type { Artifact } from '@/lib/artifacts'

/** Lets artifact cards deep inside a rendered answer open the right-hand panel. */
export interface ArtifactContextValue {
  /** id of the artifact shown in the panel (to mark its card as open). */
  activeId: string | null
  open: (artifact: Artifact) => void
}

export const ArtifactContext = createContext<ArtifactContextValue>({
  activeId: null,
  open: () => {},
})

export const useArtifacts = () => useContext(ArtifactContext)
