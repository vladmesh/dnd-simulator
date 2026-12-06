import { act, render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, it, expect, vi } from "vitest"
import { MemoryRouter, Routes, Route } from "react-router"
import "@/i18n"
import { api } from "@/transport/apiClient"
import type { SetupConfigResponse } from "@/types/api"
import { LandingPage } from "../LandingPage"

vi.mock("@/transport/apiClient", () => ({
  api: { player: { getSetupConfig: vi.fn() } },
}))

const mockPlayer = vi.mocked(api.player)

function config(publicDemo: boolean): SetupConfigResponse {
  return { starting_gold: 100, point_buy_budget: 27, public_demo: publicDemo }
}

function setup() {
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/play" element={<div>SetupScreen</div>} />
        <Route path="/master" element={<div>MasterScreen</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe("LandingPage", () => {
  beforeEach(() => {
    vi.resetAllMocks()
    mockPlayer.getSetupConfig.mockResolvedValue(config(false))
  })

  it("renders Play and Dungeon Master cards", async () => {
    setup()
    expect(screen.getByRole("link", { name: /play/i })).toBeInTheDocument()
    expect(await screen.findByRole("link", { name: /dungeon master/i })).toBeInTheDocument()
  })

  it("navigates to /play when Play is clicked", async () => {
    const user = userEvent.setup()
    setup()
    await user.click(screen.getByRole("link", { name: /play/i }))
    expect(screen.getByText("SetupScreen")).toBeInTheDocument()
  })

  it("navigates to /master when Dungeon Master is clicked", async () => {
    const user = userEvent.setup()
    setup()
    await user.click(await screen.findByRole("link", { name: /dungeon master/i }))
    expect(screen.getByText("MasterScreen")).toBeInTheDocument()
  })

  it.each([
    ["public demo mode", () => mockPlayer.getSetupConfig.mockResolvedValue(config(true))],
    ["an unreadable setup config", () => mockPlayer.getSetupConfig.mockRejectedValue(new Error("down"))],
  ])("shows only Play in %s", async (_mode, arrange) => {
    arrange()
    setup()

    // A macrotask lets the settled config, including a rejection, reach state.
    await act(() => new Promise((resolve) => setTimeout(resolve, 0)))

    expect(mockPlayer.getSetupConfig).toHaveBeenCalledExactlyOnceWith()
    expect(screen.getByRole("link", { name: /play/i })).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: /dungeon master/i })).not.toBeInTheDocument()
    expect(screen.getAllByRole("link")).toHaveLength(1)
  })
})
