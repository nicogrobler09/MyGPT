/** Shared API types and HTTP helpers used by the React frontend. */

interface DesktopBridgeApi {
  pick_models_folder(currentPath?: string): Promise<string | null>;
  pick_runtime_executable(currentPath?: string): Promise<string | null>;
  pick_multimodal_executable(currentPath?: string): Promise<string | null>;
}

interface PywebviewWindow extends Window {
  pywebview?: {
    api?: DesktopBridgeApi;
  };
}

const PICKER_METHOD_NAMES = [
  'pick_models_folder',
  'pick_runtime_executable',
  'pick_multimodal_executable',
] as const;

export type ThinkingMode = 'thinking' | 'no_thinking';

/** Runtime health payload returned by the backend health endpoint. */
export interface RuntimeHealth {
  state: {
    status: 'ready' | 'degraded' | 'offline';
    detail: string;
  };
  process_running: boolean;
  reachable: boolean;
  selected_model_path: string;
  selected_mmproj_path?: string | null;
  last_failure?: {
    kind: 'timeout' | 'process-exit' | 'resource-issue';
    summary: string;
    detail: string;
    exit_code?: number | null;
    observed_at: string;
  } | null;
}

/** Runtime launch settings persisted by the backend. */
export interface RuntimeSettings {
  server_executable: string;
  multimodal_cli_executable: string;
  host: string;
  port: number;
  context_length: number;
  n_predict: number;
  temperature: number;
  top_k: number;
  top_p: number;
  seed: number;
  repeat_penalty: number;
  presence_penalty: number;
  frequency_penalty: number;
  gpu_layers: number;
  batch_size: number;
  thread_count: number;
  enable_jinja: boolean;
  disable_warmup: boolean;
  persistent_server: boolean;
  stream_by_default: boolean;
  request_timeout_seconds: number;
}

/** Complete application settings payload exchanged with the backend. */
export interface AppSettings {
  app_name: string;
  models_root: string;
  selected_model_path: string;
  selected_mmproj_path: string;
  runtime: RuntimeSettings;
  attachments: {
    max_file_size_mb: number;
    max_audio_size_mb: number;
    allowed_image_extensions: string[];
    allowed_audio_extensions: string[];
    allowed_text_extensions: string[];
  };
  retrieval: {
    enabled_by_default: boolean;
    provider?: string | null;
    max_results: number;
    timeout_seconds: number;
  };
  prompt: {
    system_prompt: string;
    thinking_default: ThinkingMode;
  };
  ui: {
    enter_sends_message: boolean;
  };
}

/** Stored reference to an uploaded attachment. */
export interface AttachmentReference {
  attachment_id: string;
  kind: 'image' | 'audio' | 'text' | 'document';
  filename: string;
  content_type?: string | null;
  size_bytes: number;
  preview_text?: string | null;
  thumbnail_url?: string | null;
  transcription_job_id?: string;
}

/** One chat message returned in conversation payloads. */
export interface MessagePayload {
  message_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  created_at: string;
  reasoning_summary?: string | null;
  attachments: AttachmentReference[];
}

/** Sidebar summary for a stored conversation. */
export interface ConversationSummary {
  conversation_id: string;
  title: string;
  updated_at: string;
  created_at: string;
  group_label: string;
  selected: boolean;
}

/** Full conversation payload including messages. */
export interface ConversationDetail extends ConversationSummary {
  messages: MessagePayload[];
}

/** Chat request payload sent by the composer. */
export interface ChatRequest {
  conversation_id?: string | null;
  content: string;
  thinking_mode: ThinkingMode;
  web_enabled: boolean;
  model_path?: string | null;
  attachments: string[];
}

/** Server-sent event payload returned by streaming chat responses. */
export interface StreamEvent {
  type: 'start' | 'delta' | 'reasoning_summary' | 'attachment_status' | 'done' | 'cancelled' | 'error';
  conversation_id: string;
  message_id?: string | null;
  delta?: string | null;
  reasoning_summary?: string | null;
  runtime_used?: string | null;
  used_web_retrieval?: boolean | null;
  error?: string | null;
  created_at: string;
}

/** Metadata for one model discovered under the configured models root. */
export interface DiscoveredModel {
  model_path: string;
  model_name: string;
  size_bytes: number;
  mmproj_path?: string | null;
  is_default: boolean;
  modality: string;
}

/** Combined result returned by the model discovery bootstrap call. */
export interface ModelDiscoveryResult {
  models: DiscoveredModel[];
  count: number;
  models_root: string;
  models_root_exists: boolean;
}

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8008';

function getDesktopBridge(): DesktopBridgeApi | null {
  return (window as PywebviewWindow).pywebview?.api ?? null;
}

function hasPickerMethods(bridge: DesktopBridgeApi | null): bridge is DesktopBridgeApi {
  return (
    bridge !== null &&
    PICKER_METHOD_NAMES.every((methodName) => typeof bridge[methodName] === 'function')
  );
}

async function waitForDesktopBridge(timeoutMs = 3000): Promise<DesktopBridgeApi | null> {
  const existingBridge = getDesktopBridge();
  if (hasPickerMethods(existingBridge)) {
    return existingBridge;
  }

  await new Promise<void>((resolve) => {
    let pollId = 0;

    const finish = () => {
      window.clearTimeout(timeoutId);
      window.clearInterval(pollId);
      window.removeEventListener('pywebviewready', handleReady);
      resolve();
    };

    const handleReady = () => {
      pollId = window.setInterval(() => {
        if (hasPickerMethods(getDesktopBridge())) {
          finish();
        }
      }, 50);
    };

    const timeoutId = window.setTimeout(() => {
      finish();
    }, timeoutMs);

    if (getDesktopBridge()) {
      handleReady();
      return;
    }

    window.addEventListener('pywebviewready', handleReady, { once: true });
  });

  const desktopBridge = getDesktopBridge();
  return hasPickerMethods(desktopBridge) ? desktopBridge : null;
}

async function requireDesktopBridge(): Promise<DesktopBridgeApi> {
  const desktopBridge = await waitForDesktopBridge();
  if (!desktopBridge) {
    throw new Error('Native file pickers are only available in the desktop app.');
  }
  return desktopBridge;
}

/** Build an absolute API URL for preview links and browser-opened resources. */
export function buildApiUrl(path: string) {
  return new URL(path, `${API_BASE}/`).toString();
}

/** Issue a JSON request and parse the typed response body. */
async function readJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!response.ok) {
    throw new Error(`Request failed for ${path}: ${response.status}`);
  }

  return (await response.json()) as T;
}

/** Load the core app state needed to bootstrap the frontend. */
export async function fetchBootstrap() {
  const [settings, runtimeHealth, modelDiscovery, conversations] = await Promise.all([
    readJson<AppSettings>('/settings'),
    readJson<RuntimeHealth>('/health/runtime'),
    readJson<ModelDiscoveryResult>('/models/discover'),
    readJson<ConversationSummary[]>('/conversations'),
  ]);

  return {
    settings,
    runtimeHealth,
    models: modelDiscovery.models,
    modelsRootExists: modelDiscovery.models_root_exists,
    conversations,
  };
}

/** Fetch the current runtime health without reloading the full bootstrap payload. */
export function fetchRuntimeHealth() {
  return readJson<RuntimeHealth>('/health/runtime');
}

/** Fetch one conversation and all of its messages. */
export function fetchConversation(conversationId: string) {
  return readJson<ConversationDetail>(`/conversations/${conversationId}`);
}

/** Delete a stored conversation by identifier. */
export async function deleteConversation(conversationId: string) {
  const response = await fetch(`${API_BASE}/conversations/${conversationId}`, {
    method: 'DELETE',
  });

  if (!response.ok) {
    throw new Error(`Delete failed for /conversations/${conversationId}: ${response.status}`);
  }
}

/** Persist a full settings payload. */
export function updateSettings(settings: AppSettings) {
  return readJson<AppSettings>('/settings', {
    method: 'PUT',
    body: JSON.stringify(settings),
  });
}

/** Reset backend settings to their built-in defaults. */
export function resetSettings() {
  return readJson<AppSettings>('/settings/reset', {
    method: 'POST',
  });
}

/** Upload one attachment and return the stored attachment reference. */
export async function uploadAttachment(file: File) {
  const formData = new FormData();
  formData.append('file', file);
  const response = await fetch(`${API_BASE}/attachments/process`, {
    method: 'POST',
    body: formData,
  });

  if (!response.ok) {
    throw new Error(`Attachment upload failed: ${response.status}`);
  }

  return (await response.json()) as AttachmentReference;
}

/** Create a temporary HTML preview and normalize the returned preview URL. */
export async function createHtmlPreview(html: string) {
  const preview = await readJson<{ path: string; preview_url: string }>('/preview/html', {
    method: 'POST',
    body: JSON.stringify({ html }),
  });

  return {
    ...preview,
    preview_url: buildApiUrl(preview.preview_url),
  };
}

/** Fetch the latest status for an audio transcription job. */
export function fetchTranscription(jobId: string) {
  return readJson(`/attachments/transcription/${jobId}`);
}

/** Consume the streaming chat endpoint and forward parsed SSE events to the caller. */
export async function streamChat(payload: ChatRequest, onEvent: (event: StreamEvent) => void) {
  const response = await fetch(`${API_BASE}/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok || !response.body) {
    throw new Error(`Stream request failed: ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  let sawTerminalEvent = false;

  while (true) {
    const { done, value } = await reader.read();
    if (done) {
      break;
    }
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split('\n\n');
    buffer = chunks.pop() ?? '';
    for (const chunk of chunks) {
      const line = chunk.trim();
      if (!line.startsWith('data: ')) {
        continue;
      }
      const event = JSON.parse(line.slice(6)) as StreamEvent;
      if (event.type === 'done' || event.type === 'error' || event.type === 'cancelled') {
        sawTerminalEvent = true;
      }
      onEvent(event);
    }
  }

  if (!sawTerminalEvent) {
    throw new Error('Streaming stopped unexpectedly before completion.');
  }
}

/** Open a native folder picker when the app is running inside pywebview. */
export async function pickModelsFolder(currentPath: string) {
  const desktopBridge = await requireDesktopBridge();
  return desktopBridge.pick_models_folder(currentPath);
}

/** Open a native file picker for the llama-server executable. */
export async function pickRuntimeExecutable(currentPath: string) {
  const desktopBridge = await requireDesktopBridge();
  return desktopBridge.pick_runtime_executable(currentPath);
}

/** Open a native file picker for the multimodal helper executable. */
export async function pickMultimodalExecutable(currentPath: string) {
  const desktopBridge = await requireDesktopBridge();
  return desktopBridge.pick_multimodal_executable(currentPath);
}
