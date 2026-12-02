import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "@/lib/api-client"
import type { Persona, PersonaPayload } from "@/types/api"
import { listSamplePersonas, stubConversations } from "@/lib/dev-sample-conversations"

export function usePersonas() {
  return useQuery({
    queryKey: ["personas"],
    queryFn: async () => {
      if (stubConversations) return listSamplePersonas()
      const { data } = await apiClient.get<{ items: Persona[] }>("/admin/personas")
      return data.items
    },
  })
}

function usePersonaMutation<TVariables>(
  mutationFn: (variables: TVariables) => Promise<Persona>
) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSuccess: (persona) => {
      queryClient.setQueryData<Persona[]>(["personas"], (current) =>
        current?.some((item) => item.id === persona.id)
          ? current.map((item) => (item.id === persona.id ? persona : item))
          : [...(current ?? []), persona]
      )
      queryClient.invalidateQueries({ queryKey: ["personas"] })
      queryClient.invalidateQueries({ queryKey: ["agents"] })
    },
  })
}

export function useCreatePersona() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (payload: PersonaPayload) => {
      const { data } = await apiClient.post<Persona>("/admin/personas", payload)
      return data
    },
    onSuccess: (persona) => {
      queryClient.setQueryData<Persona[]>(["personas"], (current) => [
        ...(current ?? []).filter((item) => item.id !== persona.id),
        persona,
      ])
      queryClient.invalidateQueries({ queryKey: ["personas"] })
    },
  })
}

export function useUpdatePersona(personaId: string) {
  return usePersonaMutation<PersonaPayload>(async (payload) => {
    const { data } = await apiClient.put<Persona>(`/admin/personas/${personaId}`, payload)
    return data
  })
}

export function useDeletePersona() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (personaId: string) => {
      await apiClient.delete(`/admin/personas/${personaId}`)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["personas"] })
      queryClient.invalidateQueries({ queryKey: ["contacts"] })
    },
  })
}
