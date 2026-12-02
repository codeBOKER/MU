import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "@/lib/api-client"
import type {
  AgentKnowledgeGroupsResponse,
  KnowledgeGroup,
  KnowledgeGroupPayload,
} from "@/types/api"

const BASE = "/admin/modules/knowledge"
const GROUPS_KEY = ["knowledge", "groups"]

export function useKnowledgeGroups() {
  return useQuery({
    queryKey: GROUPS_KEY,
    queryFn: async () => {
      const { data } = await apiClient.get<KnowledgeGroup[]>(`${BASE}/groups`)
      return data
    },
  })
}

export function useCreateKnowledgeGroup() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (payload: KnowledgeGroupPayload) => {
      const { data } = await apiClient.post<KnowledgeGroup>(`${BASE}/groups`, payload)
      return data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: GROUPS_KEY })
      queryClient.invalidateQueries({ queryKey: ["knowledge", "agent-groups"] })
      queryClient.invalidateQueries({ queryKey: ["knowledge", "search"] })
      queryClient.invalidateQueries({ queryKey: ["faq", "search"] })
    },
  })
}

export function useUpdateKnowledgeGroup() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, ...payload }: KnowledgeGroupPayload & { id: string }) => {
      const { data } = await apiClient.put<KnowledgeGroup>(`${BASE}/groups/${id}`, payload)
      return data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: GROUPS_KEY })
      queryClient.invalidateQueries({ queryKey: ["knowledge", "agent-groups"] })
      queryClient.invalidateQueries({ queryKey: ["knowledge", "search"] })
      queryClient.invalidateQueries({ queryKey: ["faq", "search"] })
    },
  })
}

export function useDeleteKnowledgeGroup() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      await apiClient.delete(`${BASE}/groups/${id}`)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: GROUPS_KEY })
      queryClient.invalidateQueries({ queryKey: ["knowledge", "agent-groups"] })
      queryClient.invalidateQueries({ queryKey: ["knowledge", "search"] })
      queryClient.invalidateQueries({ queryKey: ["faq", "search"] })
    },
  })
}

export function useAgentKnowledgeGroups(agentId: string | undefined) {
  return useQuery({
    queryKey: ["knowledge", "agent-groups", agentId],
    queryFn: async () => {
      const { data } = await apiClient.get<AgentKnowledgeGroupsResponse>(
        `${BASE}/agents/${agentId}/groups`
      )
      return data.group_ids
    },
    enabled: Boolean(agentId),
  })
}

export function useSetAgentKnowledgeGroups(agentId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (groupIds: string[]) => {
      const { data } = await apiClient.put<AgentKnowledgeGroupsResponse>(
        `${BASE}/agents/${agentId}/groups`,
        { group_ids: groupIds }
      )
      return data.group_ids
    },
    onSuccess: (groupIds) => {
      queryClient.setQueryData(["knowledge", "agent-groups", agentId], groupIds)
      queryClient.invalidateQueries({ queryKey: GROUPS_KEY })
      queryClient.invalidateQueries({ queryKey: ["knowledge", "search"] })
      queryClient.invalidateQueries({ queryKey: ["faq", "search"] })
    },
  })
}
