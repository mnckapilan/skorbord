import { queryOptions } from '@tanstack/react-query'
import { fetchGame } from './api'

export const gameQuery = queryOptions({ queryKey: ['game'], queryFn: fetchGame })
