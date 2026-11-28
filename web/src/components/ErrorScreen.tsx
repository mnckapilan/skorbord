import { Screen } from '@/components/Screen'
import { Button } from '@/components/ui/button'

export function ErrorScreen({
  title,
  message,
  onRetry,
}: {
  title: string
  message: string
  onRetry?: () => void
}) {
  return (
    <Screen title={title}>
      <p role="alert">{message}</p>
      {onRetry && (
        <Button size="xl" className="w-full" onClick={onRetry}>
          Try again
        </Button>
      )}
    </Screen>
  )
}
