import { RouterProvider } from "react-router-dom"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { Toaster } from "sonner"
import { useTranslation } from "react-i18next"
import { router } from "./router"

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 1000 * 60 * 5, // 5 minutes
      retry: 1,
    },
  },
})

export default function App() {
  const { i18n } = useTranslation()
  const direction = i18n.dir()

  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <Toaster
        richColors
        closeButton
        dir={direction}
        position={direction === "rtl" ? "top-left" : "top-right"}
      />
    </QueryClientProvider>
  )
}
