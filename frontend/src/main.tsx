import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { BrowserRouter } from "react-router"
import "./index.css"

import "./i18n"

// Report uncaught errors to backend for server-side debugging
function reportError(message: string, stack?: string) {
  fetch("/api/frontend-error", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, stack }),
  }).catch(() => {})
}
window.addEventListener("error", (e) => reportError(e.message, e.error?.stack))
window.addEventListener("unhandledrejection", (e) => reportError(String(e.reason), e.reason?.stack))
import { AppRoutes } from "./AppRoutes"
import { ErrorBoundary } from "./components/ErrorBoundary"

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </ErrorBoundary>
  </StrictMode>,
)
