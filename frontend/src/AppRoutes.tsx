import { Navigate, Route, Routes } from "react-router"
import App from "./App"
import { LandingPage } from "./components/LandingPage"
import { SetupScreen } from "./components/setup/SetupScreen"
import { GameScreen } from "./components/game/GameScreen"
import { MasterGate } from "./components/master/MasterGate"
import { MasterScreen } from "./components/master/MasterScreen"
import { SessionView } from "./components/master/SessionView"

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<App />}>
        <Route index element={<LandingPage />} />
        <Route path="play" element={<SetupScreen />} />
        <Route path="play/:sessionId" element={<GameScreen />} />
        <Route element={<MasterGate />}>
          <Route path="master" element={<MasterScreen />} />
          <Route path="master/:sessionId" element={<SessionView />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
