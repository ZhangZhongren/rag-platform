import http from "./http";

const prefix = "/api/v1";

export interface AuthUser {
  id: string;
  username: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export async function login(body: { username: string; password: string }) {
  const { data } = await http.post<{ access_token: string; token_type: string }>(`${prefix}/auth/login`, body);
  return data;
}

export async function getMe() {
  const { data } = await http.get<AuthUser>(`${prefix}/auth/me`);
  return data;
}

export async function listUsers() {
  const { data } = await http.get<AuthUser[]>(`${prefix}/auth/users`);
  return data;
}

export async function createUser(body: { username: string; password: string }) {
  const { data } = await http.post<AuthUser>(`${prefix}/auth/users`, body);
  return data;
}

export interface Tenant {
  id: string;
  name: string;
  status: string;
  created_at: string;
}

export interface KnowledgeBase {
  id: string;
  tenant_id: string;
  name: string;
  description: string | null;
  status: string;
  created_at: string;
  /** 向量库是否可连通（按流水线索引配置探测） */
  vector_store_status?: "online" | "offline";
}

export interface ConfigInstance {
  id: string;
  tenant_id: string;
  kb_id: string | null;
  module: string;
  provider: string;
  version: string;
  payload: Record<string, unknown>;
  is_active: boolean;
  created_at: string;
}

export interface IngestionTaskStatus {
  id: string;
  tenant_id: string;
  kb_id: string;
  document_id: string;
  status: string;
  payload: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

/** 解析当前默认租户 ID（取列表第一个），并做简单缓存；多租户能力完善前前端不再暴露租户选择。 */
let _cachedDefaultTenantId: string | null = null;

export function invalidateDefaultTenantIdCache() {
  _cachedDefaultTenantId = null;
}

export async function resolveDefaultTenantId(): Promise<string> {
  if (_cachedDefaultTenantId) return _cachedDefaultTenantId;
  const { data } = await http.get<Tenant[]>(`${prefix}/tenants`);
  if (!data?.length) {
    throw new Error("系统中没有租户，请先在数据库或种子数据中创建租户。");
  }
  _cachedDefaultTenantId = data[0].id;
  return _cachedDefaultTenantId;
}

export async function getHealth() {
  const { data } = await http.get<{ status: string; app: string; env: string }>(`${prefix}/health`);
  return data;
}

export async function listKnowledgeBases() {
  const tenantId = await resolveDefaultTenantId();
  const { data } = await http.get<KnowledgeBase[]>(`${prefix}/tenants/${tenantId}/knowledge-bases`);
  return data;
}

export async function createKnowledgeBase(body: { name: string; description?: string | null; status?: string }) {
  const tenantId = await resolveDefaultTenantId();
  const { data } = await http.post<KnowledgeBase>(`${prefix}/tenants/${tenantId}/knowledge-bases`, body);
  return data;
}

export async function deleteKnowledgeBase(kbId: string) {
  const tenantId = await resolveDefaultTenantId();
  await http.delete(`${prefix}/tenants/${tenantId}/knowledge-bases/${kbId}`);
}

export async function getPipelineConfig(tenantId: string, kbId: string) {
  const { data } = await http.get<Record<string, unknown>>(`${prefix}/configs/pipeline/${tenantId}/${kbId}`);
  return data;
}

export async function listConfigInstances(params: { tenant_id: string; kb_id?: string | null; active_only?: boolean }) {
  const { data } = await http.get<ConfigInstance[]>(`${prefix}/configs/instances`, { params });
  return data;
}

export async function upsertConfigInstance(body: {
  tenant_id: string;
  kb_id?: string | null;
  module: string;
  provider: string;
  version?: string;
  payload: Record<string, unknown>;
  is_active?: boolean;
  validate_effective?: boolean;
}) {
  const { data } = await http.post<ConfigInstance>(`${prefix}/configs/instances`, body);
  return data;
}

export async function patchConfigInstance(
  id: string,
  body: { payload?: Record<string, unknown>; is_active?: boolean; validate_effective?: boolean }
) {
  const { data } = await http.patch<ConfigInstance>(`${prefix}/configs/instances/${id}`, body);
  return data;
}

export async function validatePipeline(body: { tenant_id: string; kb_id: string }) {
  const { data } = await http.post<{ ok: boolean; pipeline: Record<string, unknown> }>(
    `${prefix}/configs/pipeline/validate`,
    body
  );
  return data;
}

export interface DocumentLibrary {
  id: string;
  tenant_id: string;
  kb_id: string;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentSummary {
  id: string;
  tenant_id: string;
  kb_id: string;
  library_id: string | null;
  filename: string;
  mime_type: string;
  status: string;
  source_uri: string;
  created_at: string;
  updated_at: string;
  vector_synced_at: string | null;
}

export interface DocumentDetail extends DocumentSummary {
  draft_content: Record<string, unknown> | null;
}

export async function listDocuments(kbId: string) {
  const tenantId = await resolveDefaultTenantId();
  const { data } = await http.get<DocumentSummary[]>(
    `${prefix}/tenants/${tenantId}/knowledge-bases/${kbId}/documents`
  );
  return data;
}

export async function listDocumentLibraries() {
  const tenantId = await resolveDefaultTenantId();
  const { data } = await http.get<DocumentLibrary[]>(`${prefix}/tenants/${tenantId}/document-libraries`);
  return data;
}

export async function createDocumentLibrary(body: { name: string; kb_id: string; description?: string | null }) {
  const tenantId = await resolveDefaultTenantId();
  const { data } = await http.post<DocumentLibrary>(`${prefix}/tenants/${tenantId}/document-libraries`, body);
  return data;
}

export async function deleteDocumentLibrary(libraryId: string) {
  const tenantId = await resolveDefaultTenantId();
  await http.delete(`${prefix}/tenants/${tenantId}/document-libraries/${libraryId}`);
}

export async function listDocumentsInLibrary(libraryId: string) {
  const tenantId = await resolveDefaultTenantId();
  const { data } = await http.get<DocumentSummary[]>(
    `${prefix}/tenants/${tenantId}/document-libraries/${libraryId}/documents`
  );
  return data;
}

export async function getDocument(documentId: string) {
  const { data } = await http.get<DocumentDetail>(`${prefix}/documents/${documentId}`);
  return data;
}

export async function patchDocumentDraft(documentId: string, draft_content: Record<string, unknown>) {
  const { data } = await http.patch<DocumentDetail>(`${prefix}/documents/${documentId}/draft`, {
    draft_content,
  });
  return data;
}

export async function syncDocumentVector(documentId: string) {
  const { data } = await http.post<{
    document_id: string;
    chunk_count: number;
    embedding_dimension: number;
    duration_ms: number;
  }>(`${prefix}/documents/${documentId}/sync-vector`);
  return data;
}

export async function deleteDocument(documentId: string) {
  await http.delete(`${prefix}/documents/${documentId}`);
}

export async function uploadIngestion(fd: FormData) {
  const { data } = await http.post<{ task_id: string; document_id: string; status: string }>(
    `${prefix}/ingestion/upload`,
    fd
  );
  return data;
}

/** 下载 Excel 批量导入模版（需登录） */
export async function downloadExcelTemplate() {
  const res = await http.get(`${prefix}/ingestion/excel-template`, { responseType: "blob" });
  const blob = new Blob([res.data], {
    type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "knowledge_import_template.xlsx";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export interface ExcelImportItem {
  row: number;
  task_id: string;
  document_id: string;
}

export interface ExcelImportResponse {
  items: ExcelImportItem[];
  skipped_empty_rows: number;
}

export async function importExcelIngestion(fd: FormData) {
  const { data } = await http.post<ExcelImportResponse>(`${prefix}/ingestion/import-excel`, fd);
  return data;
}

export async function getIngestionTask(taskId: string) {
  const { data } = await http.get<IngestionTaskStatus>(`${prefix}/ingestion/tasks/${taskId}`);
  return data;
}

export async function retrievalSearch(body: {
  kb_id: string;
  query: string;
  top_k?: number;
  expand_neighbor_chunks?: number;
  filters?: Record<string, unknown>;
}) {
  const tenant_id = await resolveDefaultTenantId();
  const { data } = await http.post(`${prefix}/retrieval/search`, { ...body, tenant_id });
  return data;
}

export interface LlmOption {
  id: string;
  label: string;
}

export type LlmProvider = "openai_compatible" | "ollama";

/** 创建/更新对话时提交的 LLM 配置（可含 api_key） */
export interface LlmRuntimeConfigPayload {
  provider?: LlmProvider;
  base_url?: string | null;
  api_key?: string | null;
  model?: string;
  max_tokens?: number;
  temperature?: number;
  top_p?: number | null;
}

export interface LlmConfigResponse {
  provider: LlmProvider;
  base_url: string | null;
  model: string;
  max_tokens: number;
  temperature: number;
  top_p: number | null;
  api_key_set: boolean;
}

export interface ChatConversation {
  id: string;
  title: string;
  tenant_id: string;
  kb_ids: string[];
  kb_id: string;
  llm_model: string;
  llm_config: LlmConfigResponse;
  model_preset_id: string | null;
  /** 知识库完全未命中时是否仍用大模型通用回答 */
  allow_llm_without_kb: boolean;
  created_at: string;
  updated_at: string;
}

/** 用户级模型预设（知识查询可选用） */
export interface ModelPreset {
  id: string;
  name: string;
  sort_order: number;
  provider: LlmProvider;
  base_url: string | null;
  model: string;
  max_tokens: number;
  temperature: number;
  top_p: number | null;
  api_key_set: boolean;
  created_at: string;
  updated_at: string;
}

/** 知识查询系统提示词预设 */
export interface SystemPromptPreset {
  id: string;
  name: string;
  sort_order: number;
  prompt_rag: string;
  prompt_no_kb: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatRagProfile {
  model_presets: ModelPreset[];
  system_prompts: SystemPromptPreset[];
  default_kb_ids: string[];
  default_model_preset_id: string | null;
  default_system_prompt_id: string | null;
}

export async function getChatRagProfile() {
  const { data } = await http.get<ChatRagProfile>(`${prefix}/chat/rag-profile`);
  return data;
}

export async function patchChatRagProfile(body: {
  default_kb_ids?: string[];
  default_model_preset_id?: string | null;
  default_system_prompt_id?: string | null;
}) {
  const { data } = await http.patch<ChatRagProfile>(`${prefix}/chat/rag-profile`, body);
  return data;
}

export async function createModelPreset(body: {
  name: string;
  provider?: LlmProvider;
  base_url?: string | null;
  api_key?: string | null;
  model: string;
  max_tokens?: number;
  temperature?: number;
  top_p?: number | null;
}) {
  const { data } = await http.post<ModelPreset>(`${prefix}/chat/model-presets`, body);
  return data;
}

export async function patchModelPreset(
  id: string,
  body: Partial<{
    name: string;
    provider: LlmProvider;
    base_url: string | null;
    api_key: string | null;
    model: string;
    max_tokens: number;
    temperature: number;
    top_p: number | null;
  }>
) {
  const { data } = await http.patch<ModelPreset>(`${prefix}/chat/model-presets/${id}`, body);
  return data;
}

export async function deleteModelPreset(id: string) {
  await http.delete(`${prefix}/chat/model-presets/${id}`);
}

export async function reorderModelPresets(orderedIds: string[]) {
  const { data } = await http.put<ModelPreset[]>(`${prefix}/chat/model-presets/reorder`, {
    ordered_ids: orderedIds,
  });
  return data;
}

export async function createSystemPrompt(body: {
  name: string;
  prompt_rag?: string;
  prompt_no_kb?: string | null;
}) {
  const { data } = await http.post<SystemPromptPreset>(`${prefix}/chat/system-prompts`, body);
  return data;
}

export async function patchSystemPrompt(
  id: string,
  body: Partial<{ name: string; prompt_rag: string; prompt_no_kb: string | null }>
) {
  const { data } = await http.patch<SystemPromptPreset>(`${prefix}/chat/system-prompts/${id}`, body);
  return data;
}

export async function deleteSystemPrompt(id: string) {
  await http.delete(`${prefix}/chat/system-prompts/${id}`);
}

export async function reorderSystemPrompts(orderedIds: string[]) {
  const { data } = await http.put<SystemPromptPreset[]>(`${prefix}/chat/system-prompts/reorder`, {
    ordered_ids: orderedIds,
  });
  return data;
}

export interface ChatMessage {
  id: string;
  role: string;
  content: string;
  sources?: { chunk_id?: string; document_id?: string; text?: string; score?: number }[] | null;
  liked: boolean | null;
  created_at: string;
}

export async function getLlmOptions() {
  const { data } = await http.get<LlmOption[]>(`${prefix}/chat/llm-options`);
  return data;
}

export async function listChatConversations() {
  const { data } = await http.get<ChatConversation[]>(`${prefix}/chat/conversations`);
  return data;
}

export async function createChatConversation(body: {
  kb_ids?: string[];
  kb_id?: string;
  llm_model?: string;
  llm_config?: LlmRuntimeConfigPayload;
  model_preset_id?: string | null;
  allow_llm_without_kb?: boolean;
  title?: string | null;
}) {
  const { data } = await http.post<ChatConversation>(`${prefix}/chat/conversations`, body);
  return data;
}

export async function patchChatConversation(
  id: string,
  body: {
    title?: string | null;
    kb_ids?: string[];
    kb_id?: string | null;
    llm_model?: string | null;
    llm_config?: LlmRuntimeConfigPayload;
    model_preset_id?: string | null;
    clear_model_preset_link?: boolean;
    allow_llm_without_kb?: boolean;
  }
) {
  const { data } = await http.patch<ChatConversation>(`${prefix}/chat/conversations/${id}`, body);
  return data;
}

export async function deleteChatConversation(id: string) {
  await http.delete(`${prefix}/chat/conversations/${id}`);
}

export async function listChatMessages(conversationId: string) {
  const { data } = await http.get<ChatMessage[]>(`${prefix}/chat/conversations/${conversationId}/messages`);
  return data;
}

export async function sendChatMessage(conversationId: string, content: string) {
  const { data } = await http.post<{
    user_message: ChatMessage;
    assistant_message: ChatMessage;
  }>(`${prefix}/chat/conversations/${conversationId}/messages`, { content });
  return data;
}

/** 知识查询：上传图片，Docling 提取文字（服务端不保存图片） */
export interface ImageExtractOut {
  text: string;
}

export async function extractChatImage(file: File) {
  const fd = new FormData();
  fd.append("file", file);
  // 首次 EasyOCR/模型下载可能较久
  const { data } = await http.post<ImageExtractOut>(`${prefix}/chat/extract-image`, fd, {
    timeout: 300000,
  });
  return data;
}

export type ChatMessageStreamHandlers = {
  onUser: (userMessage: ChatMessage) => void;
  onChunk: (delta: string) => void;
  onDone: (assistantMessage: ChatMessage) => void;
};

/** SSE：先 user，再若干 chunk，最后 done；固定回答无 chunk。 */
export async function sendChatMessageStream(
  conversationId: string,
  content: string,
  handlers: ChatMessageStreamHandlers
): Promise<void> {
  const token = localStorage.getItem("rag_access_token");
  const res = await fetch(`${prefix}/chat/conversations/${conversationId}/messages/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ content }),
  });

  if (res.status === 401) {
    localStorage.removeItem("rag_access_token");
    if (!window.location.pathname.endsWith("/login")) {
      const base = import.meta.env.BASE_URL || "/";
      window.location.href = new URL("login", `${window.location.origin}${base}`).pathname;
    }
    throw new Error("未登录或令牌无效");
  }

  if (!res.ok) {
    let detail = `请求失败 (${res.status})`;
    try {
      const j = (await res.json()) as { detail?: unknown };
      if (typeof j.detail === "string") detail = j.detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }

  const reader = res.body?.getReader();
  if (!reader) {
    throw new Error("无响应流");
  }

  const decoder = new TextDecoder();
  let buffer = "";

  const parseBlock = (block: string) => {
    const lines = block.split("\n").map((l) => l.trimEnd());
    for (const line of lines) {
      if (!line.startsWith("data:")) continue;
      const jsonStr = line.slice(5).trimStart();
      if (!jsonStr) continue;
      let data: Record<string, unknown>;
      try {
        data = JSON.parse(jsonStr) as Record<string, unknown>;
      } catch {
        continue;
      }
      const ev = data.event as string | undefined;
      if (ev === "user" && data.user_message) {
        handlers.onUser(data.user_message as ChatMessage);
      } else if (ev === "chunk" && typeof data.delta === "string") {
        handlers.onChunk(data.delta);
      } else if (ev === "done" && data.assistant_message) {
        handlers.onDone(data.assistant_message as ChatMessage);
      } else if (ev === "error") {
        const d = typeof data.detail === "string" ? data.detail : "流式响应错误";
        throw new Error(d);
      }
    }
  };

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      for (;;) {
        const idx = buffer.indexOf("\n\n");
        if (idx < 0) break;
        const block = buffer.slice(0, idx);
        buffer = buffer.slice(idx + 2);
        if (block.trim()) parseBlock(block);
      }
    }
    if (buffer.trim()) parseBlock(buffer);
  } finally {
    reader.releaseLock();
  }
}

export async function likeChatMessage(messageId: string, liked: boolean | null) {
  const { data } = await http.patch<ChatMessage>(`${prefix}/chat/messages/${messageId}/like`, { liked });
  return data;
}

export async function submitChatFeedback(body: {
  user_message_id: string;
  assistant_message_id: string;
  comment?: string | null;
}) {
  const { data } = await http.post(`${prefix}/chat/feedback`, body);
  return data;
}

export interface ChatFeedbackRow {
  id: string;
  user_id: string;
  conversation_id: string;
  kb_id: string;
  kb_name: string;
  question: string;
  answer: string;
  sources?: unknown[] | null;
  comment: string | null;
  created_at: string;
}

export async function listChatFeedback() {
  const { data } = await http.get<ChatFeedbackRow[]>(`${prefix}/chat/feedback`);
  return data;
}
