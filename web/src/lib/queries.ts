import { queryOptions } from '@tanstack/react-query'
import { fetchAdmin, fetchGame, fetchJoinInfo, fetchMe } from './api'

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
