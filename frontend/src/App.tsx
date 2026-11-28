import { useEffect, useRef, useState } from 'react'
import * as api from './api/client'
import type { AnalyzeResponse, ChatMessage, DocumentInfo, MissingItem } from './api/types'
import { ChatPanel } from './components/ChatPanel'
import { DocumentPanel } from './components/DocumentPanel'
import { FieldsTable } from './components/FieldsTable'
import { Header } from './components/Header'
import { MissingList } from './components/MissingList'
import { ResultView } from './components/ResultView'
import { SourcesList } from './components/SourcesList'
import { TaskForm } from './components/TaskForm'
import { Card, ErrorNote, Spinner } from './components/ui'

export default function App() {
  const [documents, setDocuments] = useState<DocumentInfo[]>([])
  const [uploading, setUploading] = useState(false)
  const [docError, setDocError] = useState<string | null>(null)

  const [task, setTask] = useState('Prepare a reimbursement request')
  const [analyzing, setAnalyzing] = useState(false)
  const [analysis, setAnalysis] = useState<AnalyzeResponse | null>(null)
  const [analyzeError, setAnalyzeError] = useState<string | null>(null)

  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [sending, setSending] = useState(false)
  const [chatError, setChatError] = useState<string | null>(null)
  const chatInputRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    api
      .listDocuments()
      .then(({ documents }) => setDocuments(documents))
      .catch((err: unknown) => setDocError(api.errorMessage(err)))
  }, [])

  const docName = (id: string) => documents.find((d) => d.id === id)?.name ?? id
  const documentIds = documents.map((d) => d.id)

  const handleUpload = async (files: File[]) => {
    setUploading(true)
    setDocError(null)
    try {
      const { documents: created } = await api.uploadDocuments(files)
      setDocuments((prev) => [...prev, ...created.filter((c) => !prev.some((p) => p.id === c.id))])
    } catch (err) {
      setDocError(api.errorMessage(err))
    } finally {
      setUploading(false)
    }
  }

  const handleDelete = async (id: string) => {
    setDocError(null)
    try {
      await api.deleteDocument(id)
      setDocuments((prev) => prev.filter((d) => d.id !== id))
    } catch (err) {
      setDocError(api.errorMessage(err))
    }
  }

  const handleAnalyze = async () => {
    setAnalyzing(true)
    setAnalyzeError(null)
    try {
      setAnalysis(await api.analyze({ task: task.trim(), document_ids: documentIds }))
    } catch (err) {
      setAnalyzeError(api.errorMessage(err))
    } finally {
      setAnalyzing(false)
    }
  }

  const handleSend = async (text: string) => {
    const next: ChatMessage[] = [...messages, { role: 'user', content: text }]
    setMessages(next)
    setSending(true)
    setChatError(null)
    try {
      const { reply } = await api.chat({ messages: next, document_ids: documentIds })
      setMessages([...next, { role: 'assistant', content: reply }])
    } catch (err) {
      setChatError(api.errorMessage(err))
    } finally {
      setSending(false)
    }
  }

  const handleAnswerMissing = (item: MissingItem) => {
    setMessages((prev) => [...prev, { role: 'assistant', content: item.question }])
    chatInputRef.current?.focus()
  }

  return (
    <div className="min-h-screen">
      <Header />
      <main className="mx-auto grid max-w-[1600px] gap-4 p-4 lg:grid-cols-[280px_minmax(0,1fr)] xl:grid-cols-[300px_minmax(0,1fr)_380px]">
        <aside className="space-y-4 lg:sticky lg:top-[4.5rem] lg:self-start">
          <DocumentPanel
            documents={documents}
            uploading={uploading}
            error={docError}
            onUpload={handleUpload}
            onDelete={handleDelete}
          />
        </aside>

        <div className="min-w-0 space-y-4">
          <TaskForm
            task={task}
            onTaskChange={setTask}
            onAnalyze={handleAnalyze}
            loading={analyzing}
            documentCount={documents.length}
          />

          {analyzeError && <ErrorNote message={analyzeError} />}

          {analyzing && !analysis && (
            <Card className="flex items-center justify-center gap-3 py-16 text-slate-500">
              <Spinner className="h-5 w-5" /> Reading documents and preparing the result…
            </Card>
          )}

          {!analyzing && !analysis && !analyzeError && (
            <Card className="py-16 text-center text-sm text-slate-500">
              Upload your documents, describe the task and press <b>Analyze</b>.
            </Card>
          )}

          {analysis && (
            <div className={`space-y-4 transition-opacity ${analyzing ? 'opacity-50' : ''}`}>
              <MissingList missing={analysis.missing} onAnswer={handleAnswerMissing} />
              <ResultView result={analysis.result} />
              <FieldsTable fields={analysis.fields} docName={docName} />
              <SourcesList sources={analysis.sources} docName={docName} />
            </div>
          )}
        </div>

        <aside className="lg:col-span-2 xl:sticky xl:top-[4.5rem] xl:col-span-1 xl:self-start">
          <ChatPanel
            messages={messages}
            sending={sending}
            error={chatError}
            onSend={handleSend}
            onClear={() => {
              setMessages([])
              setChatError(null)
            }}
            inputRef={chatInputRef}
          />
        </aside>
      </main>
    </div>
  )
}
