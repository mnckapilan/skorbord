import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Lightbulb } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { SendStatus } from '@/components/SendStatus'
import { takeHint } from '@/lib/api'
import { myHintsQuery } from '@/lib/queries'

const pts = (n: number) => `${n} ${n === 1 ? 'pt' : 'pts'}`

/**
 * A challenge's hint: shown once your team took it, else (while the round runs) a button that
 * asks twice, because it costs points.
 */
export function HintBox({
  token,
  challengeId,
  cost,
  open,
}: {
  token: string
  challengeId: string
  cost: number
  open: boolean
}) {
  const queryClient = useQueryClient()
  const hints = useQuery(myHintsQuery(token))
  const [confirming, setConfirming] = useState(false)
  const take = useMutation({
    mutationFn: () => takeHint(token, challengeId),
    onSettled: () => queryClient.invalidateQueries(),
  })
  const taken = hints.data?.find((h) => h.challenge_id === challengeId) ?? take.data

  if (taken) {
    return (
      <Card className="bg-yellow-100">
        <CardContent className="space-y-1">
          <p className="flex items-center gap-2 text-sm">
            <Lightbulb aria-hidden="true" className="size-5" />
            Hint (−{pts(taken.cost)}, asked by {taken.player_name})
          </p>
          <p className="text-xl font-heading">{taken.hint}</p>
        </CardContent>
      </Card>
    )
  }
  if (!open || !hints.isSuccess) return null
  return (
    <div className="space-y-2">
      <Button
        variant="neutral"
        className="w-full"
        disabled={take.isPending}
        onClick={() => (confirming ? take.mutate() : setConfirming(true))}
      >
        <Lightbulb aria-hidden="true" />
        {take.isPaused
          ? 'Waiting for connection…'
          : confirming
            ? `Yes, show the hint (−${pts(cost)})`
            : `Get a hint (costs ${pts(cost)})`}
      </Button>
      {confirming && !take.isPending && (
        <p className="text-sm">
          Your team loses {pts(cost)} whatever happens. Tap again to see it.
        </p>
      )}
      <SendStatus send={take} what="hint request" />
    </div>
  )
}
