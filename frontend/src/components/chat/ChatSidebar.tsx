import { useEffect, useRef, useState } from 'react'
import type { User } from 'firebase/auth'
import { ChevronsUpDown, LogOut, MoreHorizontal, Pencil, Plus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInput,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSkeleton,
  SidebarRail,
  useSidebar,
} from '@/components/ui/sidebar'
import type { Conversation } from '@/lib/chatApi'
import { LogoMark } from '../LogoMark'
import { UserAvatar } from '../UserAvatar'

interface ChatSidebarProps {
  conversations: Conversation[]
  loading: boolean
  error: string | null
  activeId: string | null
  user: User
  onNewChat: () => void
  onSelect: (id: string) => void
  onRename: (id: string, title: string) => Promise<void>
  onSignOut: () => void
}

export function ChatSidebar({
  conversations,
  loading,
  error,
  activeId,
  user,
  onNewChat,
  onSelect,
  onRename,
  onSignOut,
}: ChatSidebarProps) {
  const { isMobile, setOpenMobile } = useSidebar()
  const [editingId, setEditingId] = useState<string | null>(null)

  // On phones the sidebar is a sheet: close it after picking something.
  const closeOnMobile = () => {
    if (isMobile) setOpenMobile(false)
  }

  return (
    <Sidebar>
      <SidebarHeader className="gap-3 p-3">
        <div className="flex items-center gap-2.5 px-1 pt-1">
          <LogoMark />
          <span className="text-base font-semibold tracking-tight">AlphaAI</span>
        </div>
        <Button
          variant="outline"
          className="w-full justify-start gap-2"
          onClick={() => {
            onNewChat()
            closeOnMobile()
          }}
        >
          <Plus />
          New chat
        </Button>
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup>
          <SidebarGroupLabel>Recent</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {loading &&
                Array.from({ length: 5 }, (_, i) => (
                  <SidebarMenuItem key={i}>
                    <SidebarMenuSkeleton />
                  </SidebarMenuItem>
                ))}

              {!loading && error && <p className="px-2 py-1.5 text-xs text-destructive">{error}</p>}

              {!loading && !error && conversations.length === 0 && (
                <p className="px-2 py-1.5 text-xs text-muted-foreground">No chats yet. Start one!</p>
              )}

              {!loading &&
                conversations.map((c) =>
                  c._id === editingId ? (
                    <SidebarMenuItem key={c._id}>
                      <RenameInput
                        initial={c.title}
                        onDone={async (title) => {
                          setEditingId(null)
                          if (title && title !== c.title) await onRename(c._id, title)
                        }}
                      />
                    </SidebarMenuItem>
                  ) : (
                    <SidebarMenuItem key={c._id}>
                      <SidebarMenuButton
                        isActive={c._id === activeId}
                        title={c.title}
                        onClick={() => {
                          onSelect(c._id)
                          closeOnMobile()
                        }}
                      >
                        <span>{c.title}</span>
                      </SidebarMenuButton>
                      <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                          <SidebarMenuAction showOnHover aria-label={`Options for “${c.title}”`}>
                            <MoreHorizontal />
                          </SidebarMenuAction>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent
                          side={isMobile ? 'bottom' : 'right'}
                          align="start"
                          // keep focus on the rename input instead of returning it to "…"
                          onCloseAutoFocus={(e) => e.preventDefault()}
                        >
                          <DropdownMenuItem onSelect={() => setEditingId(c._id)}>
                            <Pencil />
                            Rename
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </SidebarMenuItem>
                  ),
                )}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter className="p-3">
        <SidebarMenu>
          <SidebarMenuItem>
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <SidebarMenuButton size="lg" className="data-[state=open]:bg-sidebar-accent">
                  <UserAvatar user={user} />
                  <div className="grid flex-1 text-left text-sm leading-tight">
                    <span className="truncate font-medium">{user.displayName || user.email || 'Signed in'}</span>
                    {user.displayName && user.email && (
                      <span className="truncate text-xs text-muted-foreground">{user.email}</span>
                    )}
                  </div>
                  <ChevronsUpDown className="ml-auto" />
                </SidebarMenuButton>
              </DropdownMenuTrigger>
              <DropdownMenuContent
                side={isMobile ? 'top' : 'right'}
                align="end"
                className="min-w-56"
              >
                <DropdownMenuLabel className="flex items-center gap-2 font-normal">
                  <UserAvatar user={user} />
                  <div className="grid text-sm leading-tight">
                    <span className="truncate font-medium">{user.displayName || 'Signed in'}</span>
                    <span className="truncate text-xs text-muted-foreground">{user.email}</span>
                  </div>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onSelect={onSignOut}>
                  <LogOut />
                  Sign out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>

      <SidebarRail />
    </Sidebar>
  )
}

function RenameInput({ initial, onDone }: { initial: string; onDone: (title: string | null) => void }) {
  const [value, setValue] = useState(initial)
  const inputRef = useRef<HTMLInputElement>(null)
  // Enter/Escape unmount the input, which can also fire blur: finish only once.
  const finished = useRef(false)
  const finish = (title: string | null) => {
    if (finished.current) return
    finished.current = true
    onDone(title)
  }

  // Focus after the "…" menu has finished closing.
  useEffect(() => {
    const id = requestAnimationFrame(() => {
      inputRef.current?.focus()
      inputRef.current?.select()
    })
    return () => cancelAnimationFrame(id)
  }, [])

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        finish(value.trim() || null)
      }}
    >
      <SidebarInput
        ref={inputRef}
        value={value}
        maxLength={100}
        aria-label="Conversation title"
        className="h-8"
        onChange={(e) => setValue(e.target.value)}
        onBlur={() => finish(value.trim() || null)}
        onKeyDown={(e) => {
          if (e.key === 'Escape') finish(null)
        }}
      />
    </form>
  )
}
