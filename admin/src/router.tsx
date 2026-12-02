import { createBrowserRouter, Navigate } from "react-router-dom"
import { AdminLayout } from "@/components/layout/AdminLayout"
import { ProtectedRoute } from "@/components/auth/ProtectedRoute"
import {
  ConversationDetailPage,
  ConversationsPage,
  DashboardPage,
  AssistantSetupPage,
  FaqPage,
  KnowledgeBasePage,
  LeadsPage,
  LoginPage,
  AgentPage,
  SettingsPage,
  PersonaPage,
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
      { path: "assistant-setup", element: <AssistantSetupPage /> },
      { path: "agents", element: <AgentPage /> },
      { path: "prompt", element: <Navigate to="/agents" replace /> },
      { path: "faq", element: <FaqPage /> },
      { path: "knowledge", element: <KnowledgeBasePage /> },
      { path: "personas", element: <PersonaPage /> },
      { path: "tools", element: <Navigate to="/personas" replace /> },
      { path: "conversations", element: <ConversationsPage /> },
      { path: "conversations/:contactId", element: <ConversationDetailPage /> },
      { path: "leads", element: <LeadsPage /> },
      { path: "channels", element: <ChannelsPage /> },
      { path: "whatsapp", element: <Navigate to="/channels" replace /> },
      { path: "settings", element: <SettingsPage /> },
    ],
  },
])
