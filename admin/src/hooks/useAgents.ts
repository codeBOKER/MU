import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "@/lib/api-client"
import type { Agent, AgentPayload } from "@/types/api"
import { listSampleAgents, stubConversations } from "@/lib/dev-sample-conversations"

export function useAgents() {
  return useQuery({
    queryKey: ["agents"],
    queryFn: async () => {
      if (stubConversations) return listSampleAgents()
      const { data } = await apiClient.get<{ items: Agent[] }>("/admin/agents")
      return data.items
    },
  })
}

function useAgentMutation<TVariables>(
  mutationFn: (variables: TVariables) => Promise<Agent>
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: (agent) => {
      queryClient.setQueryData<Agent[]>(["agents"], (current) =>
        current?.some((item) => item.id === agent.id)
          ? current.map((item) => (item.id === agent.id ? agent : item))
          : [...(current ?? []), agent]
      )
      queryClient.invalidateQueries({ queryKey: ["agents"] })
      queryClient.invalidateQueries({ queryKey: ["tools"] })
      queryClient.invalidateQueries({ queryKey: ["personas"] })
    },
  })
}

export function useCreateAgent() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (payload: Pick<Agent, "name" | "instructions">) => {
      const { data } = await apiClient.post<Agent>("/admin/agents", payload)
      return data
    },
    onSuccess: (agent) => {
      queryClient.setQueryData<Agent[]>(["agents"], (current) => [
        ...(current ?? []).filter((item) => item.id !== agent.id),
        agent,
      ])
      queryClient.invalidateQueries({ queryKey: ["agents"] })
    },
  })
}

export function useUpdateAgent(agentId: string) {
  return useAgentMutation<AgentPayload>(async (payload) => {
    const { data } = await apiClient.put<Agent>(`/admin/agents/${agentId}`, payload)
    return data
  })
}

export function useDeleteAgent() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (agentId: string) => {
      await apiClient.delete(`/admin/agents/${agentId}`)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agents"] })
      queryClient.invalidateQueries({ queryKey: ["personas"] })
      queryClient.invalidateQueries({ queryKey: ["contacts"] })
      queryClient.invalidateQueries({ queryKey: ["tools"] })
    },
  })
}
