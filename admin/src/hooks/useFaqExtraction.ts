import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "@/lib/api-client"
import type {
  FaqExtractionConversationPage,
  FaqExtractionJob,
  FaqExtractionStartPayload,
  FaqExtractionSuggestion,
} from "@/types/api"

const BASE = "/admin/modules/faq/extraction"
const RUNNING_STATUSES = ["pending", "processing"]

export function useFaqExtractionConversations(
  accountId: string | null,
  search: string,
  offset: number
) {
  return useQuery({
    queryKey: ["faq", "extraction", "conversations", accountId, search, offset],
    queryFn: async () => {
      const { data } = await apiClient.get<FaqExtractionConversationPage>(
        `${BASE}/accounts/${accountId}/conversations`,
        { params: { search, offset, limit: 100 } }
      )
      return data
    },
    enabled: Boolean(accountId),
  })
}

export function useLatestFaqExtraction() {
  return useQuery({
    queryKey: ["faq", "extraction", "latest"],
    queryFn: async () => {
      const { data } = await apiClient.get<FaqExtractionJob | null>(`${BASE}/jobs/latest`)
      return data
    },
    refetchInterval: (query) =>
      query.state.data && RUNNING_STATUSES.includes(query.state.data.status) ? 2500 : false,
  })
}

export function useFaqExtractionJob(jobId: string | null) {
  return useQuery({
    queryKey: ["faq", "extraction", "jobs", jobId],
    queryFn: async () => {
      const { data } = await apiClient.get<FaqExtractionJob>(`${BASE}/jobs/${jobId}`)
      return data
    },
    enabled: Boolean(jobId),
    refetchInterval: (query) =>
      query.state.data && RUNNING_STATUSES.includes(query.state.data.status) ? 2000 : false,
  })
}

export function useFaqExtractionSuggestions(jobId: string | null, enabled: boolean) {
  return useQuery({
    queryKey: ["faq", "extraction", "jobs", jobId, "suggestions"],
    queryFn: async () => {
      const { data } = await apiClient.get<FaqExtractionSuggestion[]>(
        `${BASE}/jobs/${jobId}/suggestions`
      )
      return data
    },
    enabled: Boolean(jobId) && enabled,
  })
}

export function useStartFaqExtraction() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (payload: FaqExtractionStartPayload) => {
      const { data } = await apiClient.post<FaqExtractionJob>(`${BASE}/jobs`, payload)
      return data
    },
    onSuccess: (job) => {
      queryClient.setQueryData(["faq", "extraction", "jobs", job.id], job)
      queryClient.invalidateQueries({ queryKey: ["faq", "extraction", "latest"] })
    },
  })
}

export function useRetryFaqExtraction() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (jobId: string) => {
      const { data } = await apiClient.post<FaqExtractionJob>(`${BASE}/jobs/${jobId}/retry`)
      return data
    },
    onSuccess: (job) => {
      queryClient.setQueryData(["faq", "extraction", "jobs", job.id], job)
      queryClient.invalidateQueries({ queryKey: ["faq", "extraction", "latest"] })
    },
  })
}

export function useEditFaqExtractionSuggestion(jobId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({
      id,
      question,
      answer,
    }: {
      id: string
      question: string
      answer: string
    }) => {
      const { data } = await apiClient.put<FaqExtractionSuggestion>(
        `${BASE}/suggestions/${id}`,
        { question, answer }
      )
      return data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["faq", "extraction", "jobs", jobId] })
      queryClient.invalidateQueries({
        queryKey: ["faq", "extraction", "jobs", jobId, "suggestions"],
      })
      queryClient.invalidateQueries({ queryKey: ["faq", "extraction", "latest"] })
    },
  })
}

export function useApproveFaqExtractionSuggestion(jobId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({
      id,
      question,
      answer,
    }: {
      id: string
      question: string
      answer: string
    }) => {
      const { data } = await apiClient.post<FaqExtractionSuggestion>(
        `${BASE}/suggestions/${id}/approve`,
        { question, answer }
      )
      return data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["faq", "entries"] })
      queryClient.invalidateQueries({ queryKey: ["faq", "extraction", "jobs", jobId] })
      queryClient.invalidateQueries({
        queryKey: ["faq", "extraction", "jobs", jobId, "suggestions"],
      })
      queryClient.invalidateQueries({ queryKey: ["faq", "extraction", "latest"] })
    },
  })
}

export function useDismissFaqExtractionSuggestion(jobId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (suggestionId: string) => {
      const { data } = await apiClient.post<FaqExtractionSuggestion>(
        `${BASE}/suggestions/${suggestionId}/dismiss`
      )
      return data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["faq", "extraction", "jobs", jobId] })
      queryClient.invalidateQueries({
        queryKey: ["faq", "extraction", "jobs", jobId, "suggestions"],
      })
      queryClient.invalidateQueries({ queryKey: ["faq", "extraction", "latest"] })
    },
  })
}
