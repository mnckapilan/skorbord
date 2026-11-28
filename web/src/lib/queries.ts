import { queryOptions } from '@tanstack/react-query'
import {
  fetchAdmin,
  fetchCatalogueStatus,
  fetchGame,
  fetchJoinInfo,
  fetchLeaderboard,
  fetchMe,
  fetchMySubmissions,
  searchCatalogue,
} from './api'

export const gameQuery = (gameId: string) =>
  queryOptions({ queryKey: ['game', gameId], queryFn: () => fetchGame(gameId) })

export const meQuery = (token: string) =>
  queryOptions({ queryKey: ['me', token], queryFn: () => fetchMe(token), retry: false })

export const adminQuery = (gameId: string, token: string) =>
  queryOptions({
    queryKey: ['admin', gameId, token],
    queryFn: () => fetchAdmin(gameId, token),
    retry: false,
  })

export const joinInfoQuery = (code: string) =>
  queryOptions({
    queryKey: ['join', code],
    queryFn: () => fetchJoinInfo(code),
    retry: false,
  })

export const mySubmissionsQuery = (token: string) =>
  queryOptions({
    queryKey: ['me', 'submissions', token],
    queryFn: () => fetchMySubmissions(token),
    retry: false,
  })

export const leaderboardQuery = (gameId: string) =>
  queryOptions({
    queryKey: ['leaderboard', gameId],
    queryFn: () => fetchLeaderboard(gameId),
  })

export const catalogueStatusQuery = (gameId: string, token: string) =>
  queryOptions({
    queryKey: ['admin', gameId, token, 'catalogue'],
    queryFn: () => fetchCatalogueStatus(gameId, token),
    retry: false,
  })

export const catalogueSearchQuery = (gameId: string, token: string, q: string) =>
  queryOptions({
    queryKey: ['admin', gameId, token, 'catalogue', 'search', q],
    queryFn: () => searchCatalogue(gameId, token, q),
    enabled: q !== '',
    retry: false,
  })
