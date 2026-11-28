import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "@/lib/api-client"
import type {
  WahaChatSyncResponse,
  WahaQrResponse,
  WahaStatusResponse,
} from "@/types/api"

export const WAHA_STATUS_POLL_MS = 2500
export const WAHA_QR_REFRESH_MS = 15000

export function useWahaStatus() {
  return useQuery({
    queryKey: ["waha", "status"],
    queryFn: async () => {
      const { data } = await apiClient.get<WahaStatusResponse>("/admin/waha/status")
      return data
    },
    refetchInterval: (query) => {
      const status = query.state.data?.status
      if (status === "STARTING" || status === "SCAN_QR_CODE") {
        return WAHA_STATUS_POLL_MS
      }
      return false
    },
  })
}

export function useWahaQr(enabled: boolean) {
  return useQuery({
    queryKey: ["waha", "qr"],
    queryFn: async () => {
      const { data } = await apiClient.get<WahaQrResponse>("/admin/waha/qr")
      return data
    },
    enabled,
    retry: false,
    refetchInterval: enabled ? WAHA_QR_REFRESH_MS : false,
  })
}

export function useWahaStart() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const { data } = await apiClient.post<WahaStatusResponse>(
        "/admin/waha/session/start"
      )
      return data
    },
    onSuccess: (data) => {
      queryClient.setQueryData(["waha", "status"], data)
      queryClient.invalidateQueries({ queryKey: ["waha", "qr"] })
    },
  })
}

export function useWahaRestart() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const { data } = await apiClient.post<WahaStatusResponse>(
        "/admin/waha/session/restart"
      )
      return data
    },
    onSuccess: (data) => {
      queryClient.setQueryData(["waha", "status"], data)
      queryClient.invalidateQueries({ queryKey: ["waha", "qr"] })
    },
  })
}

export function useWahaLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const { data } = await apiClient.post<WahaStatusResponse>(
        "/admin/waha/session/logout"
      )
      return data
    },
    onSuccess: (data) => {
      queryClient.setQueryData(["waha", "status"], data)
      queryClient.removeQueries({ queryKey: ["waha", "qr"] })
    },
  })
}

export function useWahaSyncChats() {
  const queryClient = useQueryClient()
  return useMutation<WahaChatSyncResponse, Error, number>({
    mutationFn: async (limit: number = 20) => {
      const { data } = await apiClient.post<WahaChatSyncResponse>(
        "/admin/waha/chats/sync",
        null,
        { params: { limit } }
      )
      return data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["contacts"] })
    },
  })
}
