import { useEffect, useState } from "react"
import { api } from "@/transport/apiClient"

export type MasterAccess = "pending" | "open" | "closed"

/** Whether the master UI may be shown: closed in public demo mode, "pending" until the setup config arrives. */
export function useMasterAccess(): MasterAccess {
  const [access, setAccess] = useState<MasterAccess>("pending")

  useEffect(() => {
    let active = true
    api.player
      .getSetupConfig()
      .then((config) => {
        if (active) setAccess(config.public_demo ? "closed" : "open")
      })
      // Without the config the mode is unknown; a public demo must not expose the master UI.
      .catch(() => {
        if (active) setAccess("closed")
      })
    return () => {
      active = false
    }
  }, [])

  return access
}
