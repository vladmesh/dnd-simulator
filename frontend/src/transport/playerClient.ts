import type { LevelUpRequest, PlayerStatus } from "@/types/game"
import { get, post, put } from "@/transport/requestCore"
import type {
  CreatePlayerRequest,
  CreateSessionRequest,
  MessageResponse,
  PlayerStatusResponse,
  SessionResponse,
  SetLangRequest,
  SetupConfigResponse,
} from "@/types/api"

export const playerClient = {
  getSetupConfig: () => get<SetupConfigResponse>("/api/player/setup-config"),
  createSession: (data: CreateSessionRequest) => post<SessionResponse>("/api/player/sessions", data),
  createCharacter: (sessionId: string, data: CreatePlayerRequest) => post<PlayerStatusResponse>(`/api/player/sessions/${sessionId}/character`, data),
  getStatus: (sessionId: string) => get<PlayerStatusResponse>(`/api/player/sessions/${sessionId}/status`),
  levelUp: (sessionId: string, body: LevelUpRequest) => post<PlayerStatus>(`/api/player/sessions/${sessionId}/level-up`, body),
  setLang: (sessionId: string, data: SetLangRequest) => put<MessageResponse>(`/api/player/sessions/${sessionId}/lang`, data),
}
