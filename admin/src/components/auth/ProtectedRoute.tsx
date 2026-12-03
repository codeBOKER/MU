import { Navigate, useLocation } from "react-router-dom"
import { useTranslation } from "react-i18next"
import { useAdminAuth } from "@/hooks/useAdminAuth"
import { LogoLoader } from "@/components/shared/LogoLoader"

interface ProtectedRouteProps {
  children: React.ReactNode
}

export function ProtectedRoute({ children }: ProtectedRouteProps) {
  const { t } = useTranslation()
  const location = useLocation()
  const { data: admin, isLoading, isError } = useAdminAuth()

  if (isLoading) {
    return (
      <div className="flex h-screen items-center justify-center">
        <LogoLoader label={t("common.loading")} size="large" />
      </div>
    )
  }

  if (isError || !admin) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }

  return <>{children}</>
}
