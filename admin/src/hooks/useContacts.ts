import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query"
import { apiClient } from "@/lib/api-client"
import {
  getSampleContact,
  listSampleContacts,
  listSampleMemories,
  listSampleMessages,
  sendSampleMessage,
  setSampleMode,
  setSampleAgent,
  setSamplePersona,
  stubConversations,
} from "@/lib/dev-sample-conversations"
import type {
  ContactDetail,
  ContactListItem,
  AgentAssignmentResponse,
  ConversationMode,
  MemoryItem,
  MessageItem,
  ModeResponse,
  PersonaAssignmentResponse,
  Paginated,
  PaginationParams,
} from "@/types/api"

// Poll quickly enough for inbound WhatsApp events to appear without a refresh.
export const INBOX_POLL_MS = 2000
// Secondary counters (sidebar/tab badges) poll less aggressively to cut DB load.
export const INBOX_BADGE_POLL_MS = 10000

export type PollOption = boolean | "badge" | number

export function resolvePollInterval(poll?: PollOption): number | undefined {
  if (poll === true) return INBOX_POLL_MS
  if (poll === "badge") return INBOX_BADGE_POLL_MS
  if (typeof poll === "number" && poll > 0) return poll
  return undefined
}

export function useContacts(
  params: PaginationParams & { mode?: ConversationMode; channel?: string },
  options?: { poll?: PollOption }
) {
  return useQuery({
    queryKey: ["contacts", params],
    queryFn: async () => {
      if (stubConversations) return listSampleContacts(params)
      const { data } = await apiClient.get<Paginated<ContactListItem>>(
        "/admin/contacts",
        { params }
      )
      return data
    },
    placeholderData: keepPreviousData,
    refetchInterval: resolvePollInterval(options?.poll),
  })
}

export function useContact(contactId: string, options?: { poll?: PollOption }) {
  return useQuery({
    queryKey: ["contacts", contactId],
    queryFn: async () => {
      if (stubConversations) {
        const sample = getSampleContact(contactId)
        if (!sample) throw new Error(`Sample contact not found: ${contactId}`)
        return sample
      }
      const { data } = await apiClient.get<ContactDetail>(
        `/admin/contacts/${contactId}`
      )
      return data
    },
    refetchInterval: resolvePollInterval(options?.poll),
  })
}

export function useContactMessages(
  contactId: string,
  params: PaginationParams,
  options?: { poll?: PollOption }
) {
  return useQuery({
    queryKey: ["contacts", contactId, "messages", params],
    queryFn: async () => {
      if (stubConversations) return listSampleMessages(contactId, params)
      const { data } = await apiClient.get<Paginated<MessageItem>>(
        `/admin/contacts/${contactId}/messages`,
        { params }
      )
      return data
    },
    placeholderData: keepPreviousData,
    refetchInterval: resolvePollInterval(options?.poll),
  })
}

export function useContactMemories(contactId: string) {
  return useQuery({
    queryKey: ["contacts", contactId, "memories"],
    queryFn: async () => {
      if (stubConversations) return listSampleMemories(contactId)
      const { data } = await apiClient.get<{ items: MemoryItem[] }>(
        `/admin/contacts/${contactId}/memories`
      )
      return data.items
    },
  })
}

// --- Inbox writes (Sprint 7, ADR-004) ---

export function useSetMode(contactId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (mode: ConversationMode) => {
      if (stubConversations) return setSampleMode(contactId, mode)
      const { data } = await apiClient.put<ModeResponse>(
        `/admin/contacts/${contactId}/mode`,
        { mode }
      )
      return data
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["contacts"] }),
  })
}

export function useSetPersona(contactId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (personaId: string) => {
      if (stubConversations) {
        const result = setSamplePersona(contactId, personaId)
        if (!result) throw new Error(`Sample persona not found: ${personaId}`)
        return result
      }
      const { data } = await apiClient.put<PersonaAssignmentResponse>(
        `/admin/contacts/${contactId}/persona`,
        { persona_id: personaId }
      )
      return data
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["contacts"] }),
  })
}

export function useSetAgent(contactId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (agentId: string) => {
      if (stubConversations) {
        const result = setSampleAgent(contactId, agentId)
        if (!result) throw new Error(`Sample agent not found: ${agentId}`)
        return result
      }
      const { data } = await apiClient.put<AgentAssignmentResponse>(
        `/admin/contacts/${contactId}/agent`,
        { agent_id: agentId }
      )
      return data
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["contacts"] }),
  })
}

export interface OperatorMessagePayload {
  type?: "text" | "image" | "document" | "audio"
  text?: string | null
  // base64 data: URI — the mirror of the inbound contract (ADR-004)
  media_data_uri?: string | null
  filename?: string | null
}

export function useSendOperatorMessage(contactId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (payload: OperatorMessagePayload) => {
      if (stubConversations) {
        const sample = sendSampleMessage(contactId, payload)
        if (!sample) throw new Error(`Sample contact not found: ${contactId}`)
        return sample
      }
      const { data } = await apiClient.post<MessageItem>(
        `/admin/contacts/${contactId}/messages`,
        payload
      )
      return data
    },
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: ["contacts", contactId] }),
  })
}
