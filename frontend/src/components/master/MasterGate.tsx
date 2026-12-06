import { Navigate, Outlet } from "react-router"
import { useMasterAccess } from "@/hooks/useMasterAccess"

/** Layout route for the master screens: redirects to the landing page when master access is closed. */
export function MasterGate() {
  const access = useMasterAccess()
  if (access === "pending") return null
  if (access === "closed") return <Navigate to="/" replace />
  return <Outlet />
}
