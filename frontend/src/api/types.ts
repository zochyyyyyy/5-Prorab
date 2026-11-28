// Types mirror CONTRACT.md exactly. Do not add fields that are not in the contract.

export interface HealthResponse {
  status: string
  model: string
}

export interface DocumentInfo {
  id: string
  name: string
  size: number
  chars: number
}

export interface DocumentsResponse {
  documents: DocumentInfo[]
}

export interface AnalyzeRequest {
  task: string
  document_ids: string[]
}

export interface ExtractedField {
  name: string
  value: string
  source: string
  confidence: number
}

export interface MissingItem {
  name: string
  reason: string
  question: string
}

export interface SourceQuote {
  document_id: string
  quote: string
}

export interface AnalyzeResponse {
  result: string
  fields: ExtractedField[]
  missing: MissingItem[]
  sources: SourceQuote[]
}

export type ChatRole = 'user' | 'assistant'

export interface ChatMessage {
  role: ChatRole
  content: string
}

export interface ChatRequest {
  messages: ChatMessage[]
  document_ids: string[]
}

export interface ChatResponse {
  reply: string
}

export interface ApiErrorBody {
  error: string
}
