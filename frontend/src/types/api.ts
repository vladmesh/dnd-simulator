import type { PlayerStatus } from "./game"

// --- Request models ---

export interface CreateSessionRequest {
  world_name?: string
  lang?: string
}

export interface CreatePlayerRequest {
  name?: string
  race?: string
  char_class?: string
  alignment?: string
  appearance?: string
  start_location?: string
  ability_scores: Record<string, number>
  fighting_style?: string
  combat_position?: number[] | null
}

/** Mirrors `EntityKind` (core/models.py). */
export type EntityKind = "player" | "npc" | "creature" | "container" | "monster"

/** Mirrors `BrainType` (core/brain.py). */
export type BrainType = "rule_based" | "llm"

/** Mirrors `SpawnCreatureRequest` (adapters/api/schemas.py). */
export interface SpawnCreatureRequest {
  id: string
  name: string
  entity_type: EntityKind
  start_location: string
  hp: number
  ac: number
  speed: number
  attacks?: Array<Record<string, unknown>> | null
  ability_scores?: Record<string, number> | null
  /** Battle-map cell [x, y] in feet. */
  combat_position?: number[] | null
  role?: string | null
  personality?: string | null
  settlement_id?: string | null
  ai?: BrainType
  xp_value?: number | null
}

/** Mirrors `PatchCreatureRequest` (adapters/api/schemas.py). */
export interface PatchCreatureRequest {
  current_hp?: number | null
  max_hp?: number | null
  ac?: number | null
  location_id?: string | null
  conditions?: string[] | null
  gold?: number | null
  level?: number | null
  experience?: number | null
  xp_value?: number | null
  resource_pools?: Array<Record<string, unknown>> | null
  personality?: string | null
}

export interface SetBrainRequest {
  type: string
  model?: string
}

export type GmActivationOverride = "active" | "dormant" | "automatic"

export interface SetActivationOverrideRequest {
  override: GmActivationOverride
}

export interface SetActivationTriggerRequest {
  armed: boolean
}

export interface PatchNationRequest {
  wealth?: number | null
  military?: number | null
  stability?: number | null
}

export interface PatchSettlementRequest {
  population?: number | null
  prosperity?: number | null
  defenses?: number | null
}

export interface CreateWorldRequest {
  id: string
  name: string
  description?: string
  regions?: Record<string, unknown>
  locations?: Record<string, unknown>
  nations?: Record<string, unknown>
  npcs?: Record<string, unknown>
}

export interface AssembleWorldRequest {
  id: string
  name: string
  description?: string
  layer_selections: Record<string, string>
  default_player_faction?: string
}

export interface AdvanceTimeRequest {
  hours?: number
}

export interface SetLangRequest {
  lang: string
}

export interface GiveItemRequest {
  name: string
  type: string // "potion", "weapon", "armor", "shield"
  price?: number | null
  // Potion fields
  heal_dice?: string | null
  // Weapon fields
  weapon_id?: string | null
  category?: string | null
  attack_name?: string | null
  damage?: Array<{ dice: string; type: string }> | null
  ability?: string | null
  reach?: number | null
  is_magic?: boolean | null
  is_finesse?: boolean | null
  grant_actions?: string[] | null
}

// --- Response models ---

export interface SetupConfigResponse {
  starting_gold: number
  point_buy_budget: number
  public_demo: boolean
}

export interface SessionResponse {
  session_id: string
  player_name: string
  player_location: string
  time: string
}

export interface WorldListItem {
  id: string
  name: string
  description: string
  editable: boolean
}

export interface ForkWorldRequest {
  new_id: string
}

// REST `player_status` and the WS status payload are the same backend contract
// (`PlayerStatusData`) — one type, no hand-maintained twin.
export type PlayerStatusResponse = PlayerStatus

// --- World-state rows (wire shape of get_world_state) ---

export interface WeatherSummary {
  condition: string
  temperature: number
}

export interface Region {
  id: string
  name: string
  latitude: number
  longitude: number
  elevation: number
  terrain: string
  water_proximity: number
  weather: WeatherSummary
  temperature: number
}

export interface LeaderInfo {
  name: string
  age: number
  trait: string
}

export interface Nation {
  id: string
  name: string
  regions: string[]
  wealth: number
  military: number
  stability: number
  leader: LeaderInfo | null
}

export interface Settlement {
  id: string
  name: string
  region_id: string
  type: string
  population: number
  prosperity: number
  defenses: number
}

export interface WorldStateResponse {
  session_id: string
  time: string
  regions: Region[]
  nations: Nation[]
  settlements: Settlement[]
  entities: Array<Record<string, unknown>>
}

export interface InventoryItem {
  id: string
  name: string
  item_type: string
}

export interface EquippedWeapon {
  weapon_id: string
  attack_name: string
  damage: string
}

export interface InnerSelfResponse {
  relations: Array<{ target_id: string; type: string; intensity: number }>
  mood: string
  goals: Array<{ type?: string; target_id?: string; text?: string; status: string }>
  alignment: { law_chaos: number; good_evil: number }
  journal: string
  thoughts: string[]
  current_conversation: string
}

export interface CreatureResponse {
  id: string
  name: string
  location_id: string
  active: boolean
  hp: number
  max_hp: number
  ac: number
  conditions?: string[]
  entity_type?: string
  race?: string
  char_class?: string
  level?: number
  gold?: number
  role?: string
  personality?: string
  ai_type?: string
  settlement_id?: string
  inner_self?: InnerSelfResponse | null
  inventory?: InventoryItem[]
  equipped_weapon?: EquippedWeapon | null
  gm_activation_override: GmActivationOverride
  activation_triggers: ActivationTriggerResponse[]
}

export interface ActivationTriggerResponse {
  id: string
  armed: boolean
  active: boolean
}

export interface TemplateListItem {
  slug: string
  name: string
  layer_type: string
  version: string
  description: string
  tags: string[]
  requires_geography: string[]
}

export interface LayerInfo {
  layer_type: string
  source: "library" | "custom"
  template: string | null
  version: string | null
}

export interface WorldManifestResponse {
  world_id: string
  name: string
  layers: LayerInfo[]
}

export interface MessageResponse {
  message: string
}

export interface SetBrainResponse {
  message: string
  brain_type: string
  warning?: string | null
}

export interface LayerFilesResponse {
  files: Record<string, string>
}

export interface LayerFileResponse {
  filename: string
  content: string
}

export interface UpdateLayerFileRequest {
  content: string
}

// --- Content CRUD types ---

export interface SchemaInfo {
  entity_type: string
  label: string
}

export interface RefOption {
  id: string
  name: string
}

export interface EntityEntry {
  [key: string]: unknown
}

export interface CatalogEntry {
  [key: string]: unknown
}

// JSON Schema types (subset we handle)
export interface JsonSchema {
  type?: string
  title?: string
  description?: string
  properties?: Record<string, JsonSchema>
  required?: string[]
  items?: JsonSchema
  enum?: string[]
  $ref?: string
  $defs?: Record<string, JsonSchema>
  anyOf?: JsonSchema[]
  default?: unknown
  additionalProperties?: boolean | JsonSchema
  "x-ref-type"?: string
  "x-localized"?: boolean
}

export interface SessionListItem {
  session_id: string
  player_name: string
  player_location: string
  time: string
  world_name: string
}
