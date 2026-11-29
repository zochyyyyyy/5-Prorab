import type { IconName } from '../components/Icon'

export type View = 'week' | 'changes' | 'courses' | 'sources' | 'reminders' | 'receipt'
export type Filter = 'todo' | 'review' | 'confirmed' | 'done' | 'dismissed'
export const navigation: { id: View; name: string; icon: IconName }[] = [
  { id: 'week', name: 'My week', icon: 'grid' },
  { id: 'changes', name: 'What changed', icon: 'changes' },
  { id: 'courses', name: 'My courses', icon: 'book' },
  { id: 'sources', name: 'Sources', icon: 'link' },
  { id: 'reminders', name: 'Reminders', icon: 'bell' },
  { id: 'receipt', name: 'Time well saved', icon: 'receipt' },
]
