import { queryOptions } from '@tanstack/react-query'
import {
  fetchAdjustments,
  fetchAdmin,
  fetchFeed,
  fetchCatalogueStatus,
  fetchGallery,
  fetchGame,
  fetchJoinInfo,
  fetchJudging,
  fetchLeaderboard,
  fetchMe,
  fetchMyHints,
  fetchMySubmissions,
  fetchRecap,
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

export const myHintsQuery = (token: string) =>
  queryOptions({
    queryKey: ['me', 'hints', token],
    queryFn: () => fetchMyHints(token),
    retry: false,
  })

export const feedQuery = (gameId: string) =>
  queryOptions({ queryKey: ['feed', gameId], queryFn: () => fetchFeed(gameId) })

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

export const judgingQuery = (gameId: string, token: string) =>
  queryOptions({
    queryKey: ['judging', gameId, token],
    queryFn: () => fetchJudging(gameId, token),
    retry: false,
  })

export const galleryQuery = (gameId: string) =>
  queryOptions({
    queryKey: ['gallery', gameId],
    queryFn: () => fetchGallery(gameId),
    retry: false,
  })

/** Answers and every team's entries for the rounds that are over. */
export const recapQuery = (gameId: string) =>
  queryOptions({
    queryKey: ['recap', gameId],
    queryFn: () => fetchRecap(gameId),
  })

export const adjustmentsQuery = (gameId: string, token: string) =>
  queryOptions({
    queryKey: ['admin', gameId, token, 'adjustments'],
    queryFn: () => fetchAdjustments(gameId, token),
    retry: false,
  })
