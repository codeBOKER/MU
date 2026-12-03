import { useQuery } from "@tanstack/react-query"
import { apiClient } from "@/lib/api-client"
import type { MediaUrlResponse } from "@/types/api"

// Keep S3 URLs fresh before their server-side expiry. Local data URIs are also
// refreshed on this interval so the cache behavior stays the same per backend.
const MEDIA_URL_STALE_MS = 4 * 60 * 1000

export function useMediaUrl(messageId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["media", messageId],
    queryFn: async () => {
      const { data } = await apiClient.get<MediaUrlResponse>(
        `/admin/media/${messageId}`
      )
      return data
    },
    enabled,
    staleTime: MEDIA_URL_STALE_MS,
    gcTime: MEDIA_URL_STALE_MS,
    retry: 1,
  })
}
