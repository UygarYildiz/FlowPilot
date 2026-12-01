import { useQuery } from '@tanstack/react-query'
import { api } from './api'

export const keys = {
  authConfig: ['authConfig'] as const,
  me: ['me'] as const,
  counts: ['counts'] as const,
  emails: ['emails'] as const,
  email: (id: string) => ['email', id] as const,
  audit: ['audit'] as const,
  mailboxes: ['mailboxes'] as const,
  mailboxPresets: ['mailboxPresets'] as const,
  companyProfile: ['companyProfile'] as const,
  departments: ['departments'] as const,
  pilotApplications: ['pilotApplications'] as const,
  procurementRecords: (tab: string, q: string, offset: number) =>
    ['procurementRecords', tab, q, offset] as const,
}

export function useAuthConfig(enabled = true) {
  return useQuery({
    queryKey: keys.authConfig,
    queryFn: api.authConfig,
    enabled,
    retry: false,
    staleTime: 60_000,
  })
}

export function useMe() {
  return useQuery({ queryKey: keys.me, queryFn: api.me, retry: false })
}

export function useCounts() {
  return useQuery({ queryKey: keys.counts, queryFn: api.counts })
}

export function useCompanyProfile(enabled = true) {
  return useQuery({
    queryKey: keys.companyProfile,
    queryFn: api.companyProfile,
    enabled,
    retry: false,
  })
}
