// --- Auth ---
export interface AdminLoginResponse {
  access_token: string
  refresh_token: string
  token_type: string
}

export interface AdminUser {
  id: string
  email: string
  full_name: string
  role: string
  is_active: boolean
  created_at: string
  last_login_at: string | null
}

// --- Agent config (singleton) ---
export interface AgentConfig {
  id: string
  system_prompt: string
  enabled_tools: Record<string, boolean>
  tool_config: Record<string, Record<string, unknown>>
  updated_at: string
}

export interface AgentConfigUpdate {
  system_prompt?: string
  enabled_tools?: Record<string, boolean>
  tool_config?: Record<string, Record<string, unknown>>
}

export interface Agent {
  id: string
  name: string
  instructions: string
  enabled_tools: Record<string, boolean>
  tool_config: Record<string, Record<string, unknown>>
  is_default: boolean
  created_at: string
  updated_at: string
}

export interface AgentPayload {
  name?: string
  instructions?: string
  enabled_tools?: Record<string, boolean>
  tool_config?: Record<string, Record<string, unknown>>
}

export interface Persona {
  id: string
  name: string
  style_prompt: string
  is_default: boolean
  created_at: string
  updated_at: string
}

export interface PersonaPayload {
  name: string
  style_prompt: string
}

// --- Tool registry (/admin/tools) ---
export interface ToolInfo {
  name: string
  description: string
  enabled: boolean
}

// Flat JSON Schema (module config convention: str/int/float/bool fields only)
export interface ConfigSchemaProperty {
  type?: string
  title?: string
  description?: string
  default?: unknown
  minimum?: number
  maximum?: number
  exclusiveMinimum?: number
  exclusiveMaximum?: number
}

export interface ConfigSchema {
  title?: string
  description?: string
  properties: Record<string, ConfigSchemaProperty>
  required?: string[]
}

export interface ModuleInfo {
  name: string
  tools: ToolInfo[]
  config_key: string
  config_schema: ConfigSchema | null
  config: Record<string, unknown> | null
}

export interface ToolRegistryResponse {
  modules: ModuleInfo[]
}

// --- FAQ module (/admin/modules/faq) ---
export interface FaqEntry {
  id: string
  question: string
  answer: string
  tags: string[]
  has_embedding: boolean
  created_at: string
  updated_at: string
}

export interface FaqEntryPayload {
  question: string
  answer: string
  tags: string[]
}

export interface FaqSearchHit {
  entry: FaqEntry
  similarity: number
}

// --- WhatsApp FAQ extraction (/admin/modules/faq/extraction) ---
export type FaqExtractionLanguage = "source" | "en" | "es" | "ar"
export type FaqExtractionStatus = "pending" | "processing" | "completed" | "failed"
export type FaqExtractionSuggestionStatus = "pending" | "approved" | "dismissed"

export interface FaqExtractionConversation {
  id: string
  display_name: string | null
  wa_id: string | null
  message_count: number
  last_message_at: string
}

export interface FaqExtractionConversationPage {
  items: FaqExtractionConversation[]
  total: number
}

export interface FaqExtractionJob {
  id: string
  channel_instance_id: string
  target_language: FaqExtractionLanguage
  status: FaqExtractionStatus
  total_conversations: number
  processed_conversations: number
  total_messages: number
  processed_messages: number
  suggestion_count: number
  pending_suggestions: number
  error_detail: string | null
  created_at: string
  updated_at: string
}

export interface FaqExtractionSuggestion {
  id: string
  job_id: string
  conversation_id: string
  category: string
  generated_question: string
  generated_answer: string
  edited_question: string | null
  edited_answer: string | null
  source_message_ids: string[]
  source_messages: FaqExtractionSourceMessage[]
  status: FaqExtractionSuggestionStatus
  faq_entry_id: string | null
  created_at: string
  updated_at: string
}

export interface FaqExtractionSourceMessage {
  message_id: string
  direction: "in" | "out"
  text: string
  created_at: string
}

export interface FaqExtractionStartPayload {
  channel_instance_id: string
  conversation_ids: string[]
  target_language: FaqExtractionLanguage
}

// --- Knowledge module (/admin/modules/knowledge) ---
export type KnowledgeDocumentStatus = "pending" | "processing" | "ready" | "error"

export interface KnowledgeDocument {
  id: string
  filename: string
  mime_type: string
  size_bytes: number
  status: KnowledgeDocumentStatus
  error_detail: string | null
  chunk_count: number
  // false when extraction itself failed (e.g. a scanned PDF): nothing stored to retry from
  can_reprocess: boolean
  created_at: string
  updated_at: string
}

export interface KnowledgeSearchHit {
  document_id: string
  filename: string
  seq: number
  content: string
  similarity: number
}

export interface KnowledgeGroup {
  id: string
  name: string
  description: string | null
  document_ids: string[]
  faq_entry_ids: string[]
  agent_ids: string[]
  created_at: string
  updated_at: string
}

export interface KnowledgeGroupPayload {
  name: string
  description: string | null
  document_ids: string[]
  faq_entry_ids: string[]
  agent_ids: string[]
}

export interface AgentKnowledgeGroupsResponse {
  group_ids: string[]
}

// --- Conversation inspection (/admin/contacts) ---
export interface LastMessagePreview {
  direction: "in" | "out"
  type: string
  text: string | null
  created_at: string
}

export type ConversationMode = "agent" | "human"

export interface ContactListItem {
  id: string
  channel: string
  external_id: string
  wa_id: string | null
  display_name: string | null
  profile_picture_url: string | null
  created_at: string
  updated_at: string
  message_count: number
  last_message: LastMessagePreview | null
  // Inbox fields (ADR-004)
  mode: ConversationMode
  handoff_reason: string | null
  handoff_at: string | null
  // Anchor for WhatsApp's 24h customer-service window (computed client-side)
  last_inbound_at: string | null
  persona_id: string | null
  persona_name: string | null
}

export interface ContactDetail {
  id: string
  channel: string
  external_id: string
  wa_id: string | null
  display_name: string | null
  profile_picture_url: string | null
  meta: Record<string, unknown>
  created_at: string
  updated_at: string
  mode: ConversationMode
  handoff_reason: string | null
  handoff_at: string | null
  last_inbound_at: string | null
  persona_id: string | null
  persona_name: string | null
  agent_id: string | null
  agent_name: string | null
  agent_instructions: string | null
  agent_tools: string[]
}

export interface ModeResponse {
  mode: ConversationMode
}

export interface PersonaAssignmentResponse {
  persona_id: string
  persona_name: string
}

export interface AgentAssignmentResponse {
  agent_id: string
  agent_name: string
}

export interface MessageItem {
  id: string
  direction: "in" | "out"
  type: string
  text: string | null
  meta: Record<string, unknown>
  created_at: string
  // true = GET /admin/media/{id} returns media as a local data URI or S3 URL (ADR-003)
  has_media: boolean
}

export interface MediaUrlResponse {
  url: string
  expires_in: number
}

export interface MemoryItem {
  id: string
  content: string
  has_embedding: boolean
  created_at: string
}

// --- Leads (handoff module, /admin/modules/handoff/leads) ---
export interface Lead {
  id: string
  contact_id: string
  contact_display_name: string | null
  name: string
  interest: string | null
  email: string | null
  phone: string | null
  notes: string | null
  extra: Record<string, string>
  created_at: string
}

// --- Pagination ({items, total} envelope, limit/offset params) ---
export interface Paginated<T> {
  items: T[]
  total: number
}

export interface PaginationParams {
  limit?: number
  offset?: number
  search?: string
}

// --- WhatsApp WAHA (/admin/waha) ---
export type WahaSessionStatus =
  | "STOPPED"
  | "STARTING"
  | "SCAN_QR_CODE"
  | "WORKING"
  | "FAILED"
  | "UNCONFIGURED"
  | "UNREACHABLE"
  | string

export interface WahaStatusResponse {
  configured: boolean
  reachable: boolean
  session: string | null
  status: WahaSessionStatus
  exists: boolean
  me: {
    id?: string
    pushName?: string
    [key: string]: unknown
  } | null
  error: string | null
}

export interface WahaQrResponse {
  session: string
  channel_id?: string | null
  qr_data_uri: string
  mimetype: string
}

export interface WahaChannel {
  id: string
  session_id: string
  display_name: string
  status: WahaSessionStatus
  exists: boolean
  me: {
    id?: string
    pushName?: string
    [key: string]: unknown
  } | null
  phone_number: string | null
  last_connected_at: string | null
  last_error: string | null
  created_at: string
  updated_at: string
}

export interface WahaChannelCreate {
  display_name: string
  request_id: string
}

export interface WahaSyncedMessagePreview {
  direction: "in" | "out" | string
  type: string
  text: string | null
  created_at: string
}

export interface WahaSyncedChatItem {
  contact_id: string
  external_id: string
  wa_id: string | null
  display_name: string | null
  message_count: number
  new_messages: number
  last_message: WahaSyncedMessagePreview | null
}

export interface WahaChatSyncResponse {
  fetched_chats: number
  synced_messages: number
  chats: WahaSyncedChatItem[]
}
