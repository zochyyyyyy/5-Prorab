// In-memory mock backend with realistic synthetic data (no real personal data).
import type {
  AnalyzeRequest,
  AnalyzeResponse,
  ChatRequest,
  ChatResponse,
  DocumentInfo,
  DocumentsResponse,
  HealthResponse,
} from './types'

const delay = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))

let nextId = 4
let documents: DocumentInfo[] = [
  { id: 'doc_1', name: 'train_ticket_KE-BA.pdf', size: 48213, chars: 1210 },
  { id: 'doc_2', name: 'hotel_invoice_bratislava.pdf', size: 91544, chars: 2874 },
  { id: 'doc_3', name: 'taxi_receipt.txt', size: 812, chars: 640 },
]

export async function health(): Promise<HealthResponse> {
  await delay(100)
  return { status: 'ok', model: 'mock' }
}

export async function listDocuments(): Promise<DocumentsResponse> {
  await delay(150)
  return { documents: [...documents] }
}

export async function uploadDocuments(files: File[]): Promise<DocumentsResponse> {
  await delay(600)
  const created = files.map((file) => ({
    id: `doc_${nextId++}`,
    name: file.name,
    size: file.size,
    chars: Math.max(1, Math.round(file.size * 0.6)),
  }))
  documents = [...documents, ...created]
  return { documents: created }
}

export async function deleteDocument(id: string): Promise<void> {
  await delay(150)
  documents = documents.filter((d) => d.id !== id)
}

export async function analyze(req: AnalyzeRequest): Promise<AnalyzeResponse> {
  await delay(1400)
  const [a = 'doc_1', b = a, c = b] = req.document_ids
  const task = req.task.trim() || 'Prepare a reimbursement request'

  const result = `# ${task}

**Employee:** Ján Novák (synthetic)
**Trip:** Košice → Bratislava, 12–14 Nov 2026
**Purpose:** Client workshop at DT IT Bratislava office

| # | Item | Date | Amount |
|---|------|------|-------:|
| 1 | Train ticket KE–BA, return, 2nd class | 12 Nov 2026 | 39.80 EUR |
| 2 | Hotel Danube, 2 nights incl. breakfast | 12–14 Nov 2026 | 168.00 EUR |
| 3 | Taxi Hlavná stanica → hotel | 12 Nov 2026 | 12.70 EUR |
| | **Total to reimburse** | | **220.50 EUR** |

I hereby request reimbursement of the travel expenses listed above. All receipts are attached.

> ⚠️ Before submitting, please provide the **IBAN** for the payout and the **cost center**.
`

  return {
    result,
    fields: [
      { name: 'employee_name', value: 'Ján Novák', source: b, confidence: 0.82 },
      { name: 'trip_dates', value: '12–14 Nov 2026', source: b, confidence: 0.95 },
      { name: 'train_ticket', value: '39.80 EUR', source: a, confidence: 0.97 },
      { name: 'hotel', value: '168.00 EUR', source: b, confidence: 0.93 },
      { name: 'taxi', value: '12.70 EUR', source: c, confidence: 0.71 },
      { name: 'total_amount', value: '220.50 EUR', source: b, confidence: 0.88 },
    ],
    missing: [
      {
        name: 'iban',
        reason: 'not found in any document',
        question: 'What IBAN should the reimbursement be paid to?',
      },
      {
        name: 'cost_center',
        reason: 'required by the reimbursement form, not mentioned in documents',
        question: 'Which cost center or project should this trip be charged to?',
      },
      {
        name: 'trip_purpose_confirmation',
        reason: 'inferred from hotel invoice note, low confidence',
        question: 'Was the purpose of the trip the client workshop on 13 Nov?',
      },
    ],
    sources: [
      { document_id: a, quote: 'Košice → Bratislava hl.st., spiatočný, 2. trieda – 39,80 €' },
      { document_id: b, quote: 'Accommodation 12.11.–14.11.2026, 2 nights, total 168.00 EUR' },
      { document_id: b, quote: 'Guest: Ján Novák · Note: DT IT workshop' },
      { document_id: c, quote: 'TAXI BA · Hlavná stanica → Hotel Danube · 12,70 EUR' },
    ],
  }
}

export async function chat(req: ChatRequest): Promise<ChatResponse> {
  await delay(800)
  const last = [...req.messages].reverse().find((m) => m.role === 'user')?.content ?? ''
  const iban = last.replace(/\s/g, '').match(/[A-Z]{2}\d{2}[A-Z0-9]{10,30}/i)
  if (iban) {
    return {
      reply: `Thanks! I added the IBAN **${iban[0].toUpperCase()}** to the request. Still missing: **cost center**.`,
    }
  }
  if (/cost|center|centre|project|stredisk/i.test(last)) {
    return { reply: 'Got it – the cost center is now filled in. The request is ready to review.' }
  }
  return {
    reply: `_(mock reply)_ I looked through ${req.document_ids.length} document(s). Could you tell me more, e.g. your **IBAN** or **cost center**?`,
  }
}
