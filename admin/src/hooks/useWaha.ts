import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { apiClient } from "@/lib/api-client"
import type {
  WahaChannel,
  WahaChannelCreate,
  WahaChatSyncResponse,
  WahaQrResponse,
  WahaStatusResponse,
} from "@/types/api"

export const WAHA_STATUS_POLL_MS = 2500
export const WAHA_QR_REFRESH_MS = 15000

export function useWahaChannels() {
  return useQuery({
    queryKey: ["waha", "channels"],
    queryFn: async () => {
      const { data } = await apiClient.get<WahaChannel[]>("/admin/waha/channels")
      return data
    },
    refetchInterval: (query) => {
      const statuses = query.state.data?.map((channel) => channel.status) ?? []
      if (statuses.some((status) => ["STARTING", "SCAN_QR_CODE"].includes(status))) {
        return WAHA_STATUS_POLL_MS
      }
      return statuses.includes("UNREACHABLE") ? 15000 : false
    },
  })
}

export function useCreateWahaChannel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (payload: WahaChannelCreate) => {
      const { data } = await apiClient.post<WahaChannel>(
        "/admin/waha/channels",
        payload
      )
      return data
    },
    onSuccess: (created) => {
      queryClient.setQueryData<WahaChannel[]>(["waha", "channels"], (current) =>
        current ? [...current.filter((item) => item.id !== created.id), created] : [created]
      )
      queryClient.invalidateQueries({ queryKey: ["waha", "channels"] })
    },
  })
}

export function useWahaChannelQr(channelId: string | null, enabled: boolean) {
  return useQuery({
    queryKey: ["waha", "channels", channelId, "qr"],
    queryFn: async () => {
      const { data } = await apiClient.get<WahaQrResponse>(
        `/admin/waha/channels/${channelId}/qr`
      )
      return data
    },
    enabled: Boolean(channelId) && enabled,
    retry: false,
    refetchInterval: enabled ? WAHA_QR_REFRESH_MS : false,
  })
}

export function useWahaChannelAction() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({ channelId, action }: { channelId: string; action: "restart" | "disconnect" }) => {
      const { data } = await apiClient.post<WahaChannel>(
        `/admin/waha/channels/${channelId}/${action}`
      )
      return data
    },
    onSuccess: (updated) => {
      queryClient.setQueryData<WahaChannel[]>(["waha", "channels"], (current) =>
        current?.map((item) => (item.id === updated.id ? updated : item))
      )
      queryClient.invalidateQueries({ queryKey: ["waha", "channels"] })
    },
  })
}

export function useDeleteWahaChannel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (channelId: string) => {
      await apiClient.delete(`/admin/waha/channels/${channelId}`)
      return channelId
    },
    onSuccess: (deletedId) => {
      queryClient.setQueryData<WahaChannel[]>(["waha", "channels"], (current) =>
        current?.filter((item) => item.id !== deletedId)
      )
      queryClient.invalidateQueries({ queryKey: ["waha", "channels"] })
    },
  })
}

export function useWahaChannelSyncChats(channelId: string | null) {
  const queryClient = useQueryClient()
  return useMutation<WahaChatSyncResponse, Error, number>({
    mutationFn: async (limit = 20) => {
      const { data } = await apiClient.post<WahaChatSyncResponse>(
        `/admin/waha/channels/${channelId}/chats/sync`,
        null,
        { params: { limit } }
      )
      return data
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["contacts"] }),
  })
}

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
