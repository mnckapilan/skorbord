import { Camera, Hash, MessageSquareText } from 'lucide-react'
import type { PublicChallenge } from '@/lib/api'

const KINDS = {
  text: { Icon: MessageSquareText, label: 'Text answer' },
  number: { Icon: Hash, label: 'Number challenge' },
  photo: { Icon: Camera, label: 'Photo challenge' },
}

/** What a challenge asks a team to hand in. */
export function KindIcon({
  kind,
  className,
}: {
  kind: PublicChallenge['kind']
  className?: string
}) {
  const { Icon, label } = KINDS[kind]
  return <Icon role="img" aria-label={label} className={className ?? 'size-5 shrink-0'} />
}
