import { createBrowserRouter, Navigate } from "react-router-dom"
import { AdminLayout } from "@/components/layout/AdminLayout"
import { ProtectedRoute } from "@/components/auth/ProtectedRoute"
import {
  ConversationDetailPage,
  ConversationsPage,
  DashboardPage,
  FaqPage,
  KnowledgeBasePage,
  LeadsPage,
  LoginPage,
  PromptPage,
  SettingsPage,
  ToolsPage,
  ChannelsPage,
} from "@/pages"

export const router = createBrowserRouter([
  {
    path: "/login",
    element: <LoginPage />,
  },
  {
    path: "/",
    element: (
      <ProtectedRoute>
        <AdminLayout />
      </ProtectedRoute>
    ),
    children: [
      { index: true, element: <DashboardPage /> },
      { path: "prompt", element: <PromptPage /> },
      { path: "faq", element: <FaqPage /> },
      { path: "knowledge", element: <KnowledgeBasePage /> },
      { path: "tools", element: <ToolsPage /> },
      { path: "conversations", element: <ConversationsPage /> },
      { path: "conversations/:contactId", element: <ConversationDetailPage /> },
      { path: "leads", element: <LeadsPage /> },
      { path: "channels", element: <ChannelsPage /> },
      { path: "whatsapp", element: <Navigate to="/channels" replace /> },
      { path: "settings", element: <SettingsPage /> },
    ],
  },
])
