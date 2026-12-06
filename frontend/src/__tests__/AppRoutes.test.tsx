import { render, screen } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { MemoryRouter, useLocation } from "react-router"
import "@/i18n"
import { api } from "@/transport/apiClient"
import type { SetupConfigResponse } from "@/types/api"
import { AppRoutes } from "../AppRoutes"

vi.mock("@/transport/apiClient", () => ({
  api: { player: { getSetupConfig: vi.fn() } },
}))
vi.mock("../App", async () => {
  const { Outlet } = await import("react-router")
  return { default: () => <Outlet /> }
})
vi.mock("../components/master/MasterScreen", () => ({ MasterScreen: () => <div>MasterScreen</div> }))
vi.mock("../components/master/SessionView", () => ({ SessionView: () => <div>SessionView</div> }))
vi.mock("../components/setup/SetupScreen", () => ({ SetupScreen: () => <div>SetupScreen</div> }))
vi.mock("../components/game/GameScreen", () => ({ GameScreen: () => <div>GameScreen</div> }))

const mockPlayer = vi.mocked(api.player)

function config(publicDemo: boolean): SetupConfigResponse {
  return { starting_gold: 100, point_buy_budget: 27, public_demo: publicDemo }
}

function CurrentPath() {
  return <div data-testid="path">{useLocation().pathname}</div>
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AppRoutes />
      <CurrentPath />
    </MemoryRouter>,
  )
}

describe("AppRoutes master gate", () => {
  beforeEach(() => {
    vi.resetAllMocks()
  })

  it.each([
    ["/master", "MasterScreen"],
    ["/master/session-1", "SessionView"],
  ])("renders %s outside public demo mode", async (path, screenName) => {
    mockPlayer.getSetupConfig.mockResolvedValue(config(false))
    renderAt(path)

    expect(await screen.findByText(screenName)).toBeInTheDocument()
    expect(screen.getByTestId("path")).toHaveTextContent(path)
  })

  it.each(["/master", "/master/session-1"])("redirects %s to the landing page in public demo mode", async (path) => {
    mockPlayer.getSetupConfig.mockResolvedValue(config(true))
    renderAt(path)

    expect(await screen.findByRole("link", { name: /play/i })).toBeInTheDocument()
    expect(screen.getByTestId("path")).toHaveTextContent(/^\/$/)
    expect(screen.queryByText("MasterScreen")).not.toBeInTheDocument()
    expect(screen.queryByText("SessionView")).not.toBeInTheDocument()
  })

  it("shows no master screen while the setup config is loading", () => {
    mockPlayer.getSetupConfig.mockReturnValue(new Promise<SetupConfigResponse>(() => {}))
    renderAt("/master")

    expect(screen.queryByText("MasterScreen")).not.toBeInTheDocument()
    expect(screen.getByTestId("path")).toHaveTextContent("/master")
  })

  it("keeps the player routes open in public demo mode", async () => {
    mockPlayer.getSetupConfig.mockResolvedValue(config(true))
    renderAt("/play")

    expect(await screen.findByText("SetupScreen")).toBeInTheDocument()
  })
})
