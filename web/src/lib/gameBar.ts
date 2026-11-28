import { createContext } from 'react'

/** True under GameLayout, whose top bar already clears the notch. */
export const InGameBar = createContext(false)

/** True while the bottom TabBar is on screen, so a StickyBar sits above it. */
export const ShowsTabs = createContext(false)
