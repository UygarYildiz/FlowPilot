import { QueryClient } from '@tanstack/react-query'
import type { RouteObject } from 'react-router'
import AuditLog from './pages/AuditLog'
import Departments from './pages/Departments'
import EmailPage from './pages/EmailPage'
import Inbox from './pages/Inbox'
import Kvkk from './pages/Kvkk'
import Layout from './pages/Layout'
import Login from './pages/Login'
import Mailboxes from './pages/Mailboxes'
import PilotApplications from './pages/PilotApplications'
import ProcurementRecords from './pages/ProcurementRecords'

export const routes: RouteObject[] = [
  { path: '/giris', element: <Login /> },
  { path: '/kvkk', element: <Kvkk /> },
  {
    element: <Layout />,
    children: [
      { index: true, element: <Inbox mode="all" /> },
      { path: 'inceleme', element: <Inbox mode="review" /> },
      { path: 'onay', element: <Inbox mode="approval" /> },
      { path: 'denetim', element: <AuditLog /> },
      { path: 'ayarlar/departmanlar', element: <Departments /> },
      { path: 'ayarlar/pilot-basvurulari', element: <PilotApplications /> },
      { path: 'ayarlar/posta-kutulari', element: <Mailboxes /> },
      { path: 'departman/procurement/kayitlar', element: <ProcurementRecords /> },
      { path: 'departman/:key', element: <Inbox mode="department" /> },
      { path: 'eposta/:id', element: <EmailPage /> },
    ],
  },
]

export function createQueryClient() {
  return new QueryClient({ defaultOptions: { queries: { staleTime: 15_000, refetchOnWindowFocus: true } } })
}
