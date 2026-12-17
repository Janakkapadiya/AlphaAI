import { Sparkles } from 'lucide-react'
import { cn } from '@/lib/utils'

const SIZES = {
  sm: 'size-7 rounded-lg [&_svg]:size-4',
  md: 'size-8 rounded-lg [&_svg]:size-[18px]',
  lg: 'size-12 rounded-2xl [&_svg]:size-6',
} as const

/** The AlphaAI mark: a sparkle on the brand gradient. */
export function LogoMark({ size = 'md', className }: { size?: keyof typeof SIZES; className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        'brand-gradient inline-grid shrink-0 place-items-center text-white shadow-sm shadow-primary/30',
        SIZES[size],
        className,
      )}
    >
      <Sparkles strokeWidth={2.2} />
    </span>
  )
}
