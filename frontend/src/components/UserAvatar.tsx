import type { User } from 'firebase/auth'
import { Avatar, AvatarFallback, AvatarImage } from '@/components/ui/avatar'
import { cn } from '@/lib/utils'

/** Google photo if there is one (falls back to the initial if it fails to load). */
export function UserAvatar({ user, className }: { user: User; className?: string }) {
  const initial = (user.displayName || user.email || '?').charAt(0).toUpperCase()
  return (
    <Avatar className={cn('size-8 rounded-lg', className)}>
      {user.photoURL && <AvatarImage src={user.photoURL} alt="" referrerPolicy="no-referrer" />}
      <AvatarFallback className="rounded-lg bg-primary/15 font-medium text-primary">{initial}</AvatarFallback>
    </Avatar>
  )
}
