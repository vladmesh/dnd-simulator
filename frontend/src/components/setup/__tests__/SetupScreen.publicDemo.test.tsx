import { cleanup, render, screen } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { MemoryRouter, Route, Routes } from "react-router"
import i18n from "@/i18n"
import { api } from "@/transport/apiClient"
import type { SessionResponse, SetupConfigResponse, WorldListItem } from "@/types/api"
import { SetupScreen } from "../SetupScreen"

vi.mock("@/transport/apiClient", () => ({
  api: {
    master: { getWorlds: vi.fn() },
    player: { getSetupConfig: vi.fn(), createSession: vi.fn(), createCharacter: vi.fn() },
  },
}))

const master = vi.mocked(api.master)
const player = vi.mocked(api.player)
const worlds: WorldListItem[] = [
  { id: "sword_vale", name: "Sword Vale", description: "", editable: false },
  { id: "second_world", name: "Second World", description: "", editable: false },
]
const session: SessionResponse = { session_id: "demo-session", player_name: "", player_location: "", time: "" }

function config(publicDemo: boolean): SetupConfigResponse {
  return { starting_gold: 100, point_buy_budget: 27, public_demo: publicDemo }
}

function setup() {
  return render(
    <MemoryRouter initialEntries={["/play"]}>
      <Routes>
        <Route path="/play" element={<SetupScreen />} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(async () => {
  vi.resetAllMocks()
  await i18n.changeLanguage("en")
  master.getWorlds.mockResolvedValue(worlds)
  player.createSession.mockResolvedValue(session)
})

afterEach(async () => {
  cleanup()
  await i18n.changeLanguage("en")
})

describe("SetupScreen in public demo mode", () => {
  beforeEach(() => {
    player.getSetupConfig.mockResolvedValue(config(true))
  })

  it("starts a session in the first listed world and opens character creation without a world picker", async () => {
    setup()

    expect(await screen.findByRole("heading", { name: "Create Your Character" })).toBeInTheDocument()
    expect(screen.getByText("Session: demo-session")).toBeInTheDocument()
    expect(master.getWorlds).toHaveBeenCalledExactlyOnceWith("en")
    expect(player.createSession).toHaveBeenCalledExactlyOnceWith({ world_name: "sword_vale", lang: "en" })
    expect(screen.queryByRole("heading", { name: "Choose a World" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "New Session" })).not.toBeInTheDocument()
    expect(screen.queryByText("Join Existing Session")).not.toBeInTheDocument()
  })

  it("keeps the language toggle during character creation without starting another session", async () => {
    const user = userEvent.setup()
    setup()
    await screen.findByRole("heading", { name: "Create Your Character" })

    await user.click(screen.getByRole("button", { name: "RU" }))

    expect(await screen.findByRole("heading", { name: "Создайте персонажа" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "EN" })).toBeInTheDocument()
    expect(player.createSession).toHaveBeenCalledOnce()
  })

  it("starts the session in the language chosen before entering", async () => {
    await i18n.changeLanguage("ru")
    setup()

    expect(await screen.findByRole("heading", { name: "Создайте персонажа" })).toBeInTheDocument()
    expect(player.createSession).toHaveBeenCalledExactlyOnceWith({ world_name: "sword_vale", lang: "ru" })
  })

  it.each([
    { label: "a failed session request", arrange: () => player.createSession.mockRejectedValue(new Error("404")) },
    { label: "an empty world list", arrange: () => master.getWorlds.mockResolvedValue([]) },
  ])("reports $label instead of opening character creation", async ({ arrange }) => {
    arrange()
    setup()

    expect(await screen.findByText("Failed to create session")).toBeInTheDocument()
    expect(screen.queryByRole("heading", { name: "Create Your Character" })).not.toBeInTheDocument()
    expect(screen.getByRole("button", { name: "RU" })).toBeInTheDocument()
  })
})

describe("SetupScreen outside public demo mode", () => {
  it("shows the world picker and starts no session until a world is chosen", async () => {
    player.getSetupConfig.mockResolvedValue(config(false))
    const user = userEvent.setup()
    setup()

    expect(await screen.findByText("Second World")).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "Choose a World" })).toBeInTheDocument()
    expect(screen.getByText("Join Existing Session")).toBeInTheDocument()
    expect(player.createSession).not.toHaveBeenCalled()

    await user.click(screen.getAllByRole("button", { name: "New Session" })[1])

    expect(await screen.findByRole("heading", { name: "Create Your Character" })).toBeInTheDocument()
    expect(player.createSession).toHaveBeenCalledExactlyOnceWith({ world_name: "second_world", lang: "en" })
  })
})
