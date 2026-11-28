// Active EasySchool types follow CONTRACT.md v2. No frontend secrets or provider calls.
export type TaskKind = 'assignment' | 'test' | 'exam' | 'exam_registration' | 'project' | 'other'
export type TaskStatus = 'proposed' | 'confirmed' | 'dismissed' | 'done'
export type SourceType = 'course_page' | 'moodle' | 'mais' | 'mail' | 'timetable'
export interface Source {
  id: string
  type: SourceType
  name: string
  real: boolean
  url: string
  status: 'ok' | 'error' | 'stale'
  last_synced_at: string | null
  error: string | null
}
export interface Evidence {
  source_id: string
  source_type: SourceType
  url: string
  title: string
  quote: string
  quote_verified: boolean
  fetched_at: string
}
export interface Task {
  id: string
  course_code: string
  course_name: string
  kind: TaskKind
  title: string
  description: string
  deadline: string | null
  deadline_raw: string
  deadline_resolved_by: 'explicit' | 'timetable' | 'user' | 'none'
  deliverable: string
  submit_where: string
  points_max: number | null
  status: TaskStatus
  submission_status: 'submitted' | 'not_submitted' | 'unknown'
  confidence: number
  flags: ('new' | 'changed' | 'conflict' | 'uncertain')[]
  conflict: { field: string; values: { value: string; source_id: string }[] } | null
  evidence: Evidence[]
  reminders: string[]
  updated_at: string
}
export type TaskPatch = Partial<Pick<Task, 'status' | 'deadline' | 'title' | 'submit_where'>>
export interface Change {
  id: string
  task_id: string
  course_code: string
  kind: 'created' | 'deadline_changed' | 'updated' | 'removed' | 'conflict'
  field: string
  old_value: string | null
  new_value: string | null
  source_id: string
  detected_at: string
  seen: boolean
}
export interface ExamTerm {
  id: string
  date: string
  room: string
  capacity: number
  registered: number
  registration_open: boolean
  registration_closes: string
  is_registered: boolean
}
export interface Course {
  code: string
  name: string
  credits: number | null
  url: string
  points_current: number | null
  points_max_so_far: number | null
  points_needed: number | null
  points_max: number | null
  pass_rules_text: string
  pass_status: 'on_track' | 'at_risk' | 'failed' | 'passed' | 'unknown'
  points_still_needed: number | null
  open_tasks: number
  next_deadline: string | null
  exam_terms: ExamTerm[]
}
export interface ReminderRule {
  kind: TaskKind
  offsets_hours: number[]
  at_time: string
  day_of_at_time?: string
}
export interface ReminderSettings {
  rules: ReminderRule[]
  course_overrides: { course_code: string; kind: TaskKind; offsets_hours: number[] }[]
  instant: string[]
  weekly_digest: { enabled: boolean; weekday: number; time: string }
  quiet_hours: { from: string; to: string }
  channels: { discord: boolean; web_push: boolean }
}
export interface SyncResult {
  started_at: string
  duration_ms: number
  sources: { source_id: string; status: 'ok' | 'error'; items: number; error: string | null }[]
  tasks_total: number
  new: number
  changed: number
  conflicts: number
  uncertain: number
}
export interface Receipt {
  items: {
    label: string
    value: number
    unit: string
    kind: 'measured' | 'estimated' | 'simulated'
  }[]
}
export interface Health {
  status: string
  version: string
  model: string
  simulator: string
  now?: string
}
export interface ClockStatus {
  now: string
  teaching_week: number | null
  planning_week: number | null
  weeks: number
}
export interface Workspace {
  tasks: Task[]
  sources: Source[]
  changes: Change[]
  courses: Course[]
  settings: ReminderSettings | null
  receipt: Receipt | null
}
export interface EasySchoolApi {
  mode: 'live' | 'demo'
  connectionNotice?: string
  sources(): Promise<Source[]>
  addSource(source: Pick<Source, 'type' | 'name' | 'url'>): Promise<Source>
  deleteSource(id: string): Promise<void>
  tasks(): Promise<Task[]>
  task(id: string): Promise<Task>
  patchTask(id: string, patch: TaskPatch): Promise<Task>
  resolveConflict(id: string, sourceId: string): Promise<Task>
  sync(sourceIds?: string[]): Promise<SyncResult>
  changes(): Promise<Change[]>
  markSeen(ids: string[]): Promise<void>
  courses(): Promise<Course[]>
  reminders(): Promise<ReminderSettings>
  saveReminders(settings: ReminderSettings): Promise<ReminderSettings>
  receipt(): Promise<Receipt>
  notify(): Promise<{ sent: boolean }>
  calendar(): Promise<Blob>
  /** Teaching week from the backend clock; the demo has none. */
  clock?(): Promise<ClockStatus>
}
