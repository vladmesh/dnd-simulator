import type { LevelUpRequest, PlayerStatus } from "@/types/game"
import { get, post } from "@/transport/requestCore"
import type {
  CreatePlayerRequest,
  CreateSessionRequest,
  PlayerStatusResponse,
  SessionResponse,
  SetupConfigResponse,
} from "@/types/api"

export const playerClient = {
  getSetupConfig: () => get<SetupConfigResponse>("/api/player/setup-config"),
  createSession: (data: CreateSessionRequest) => post<SessionResponse>("/api/player/sessions", data),
  createCharacter: (sessionId: string, data: CreatePlayerRequest) => post<PlayerStatusResponse>(`/api/player/sessions/${sessionId}/character`, data),
  getStatus: (sessionId: string) => get<PlayerStatusResponse>(`/api/player/sessions/${sessionId}/status`),
  levelUp: (sessionId: string, body: LevelUpRequest) => post<PlayerStatus>(`/api/player/sessions/${sessionId}/level-up`, body),
}
