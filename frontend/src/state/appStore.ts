/** Zustand store that coordinates frontend bootstrap, settings, and chat state. */

import { create } from 'zustand';
import {
  type AppSettings,
  type AttachmentReference,
  type ChatRequest,
  type ConversationDetail,
  type ConversationSummary,
  type DiscoveredModel,
  type RuntimeHealth,
  fetchBootstrap,
  fetchConversation,
  fetchRuntimeHealth,
  deleteConversation as deleteConversationRequest,
  resetSettings,
  streamChat,
  updateSettings,
  uploadAttachment,
} from '../lib/api';

/** Available top-level frontend views. */
type ViewMode = 'chat' | 'settings';

/** Shape of the shared application store consumed across the UI. */
interface AppStore {
  bootstrapped: boolean;
  loading: boolean;
  view: ViewMode;
  settings: AppSettings | null;
  modelsRootExists: boolean;
  runtimeHealth: RuntimeHealth | null;
  models: DiscoveredModel[];
  conversations: ConversationSummary[];
  activeConversation: ConversationDetail | null;
  pendingAttachments: AttachmentReference[];
  streamingAssistantText: string;
  streamingReasoningSummary: string;
  isStreaming: boolean;
  errorMessage: string | null;
  bootstrap: () => Promise<void>;
  openSettings: () => void;
  openChat: () => void;
  selectConversation: (conversationId: string) => Promise<void>;
  deleteConversation: (conversationId: string) => Promise<void>;
  startNewChat: () => void;
  addAttachment: (file: File) => Promise<void>;
  removeAttachment: (attachmentId: string) => void;
  saveSettings: (settings: AppSettings) => Promise<void>;
  restoreDefaults: () => Promise<void>;
  refreshRuntimeHealth: () => Promise<void>;
  sendMessage: (input: Omit<ChatRequest, 'conversation_id'>) => Promise<void>;
}

const defaultConversationTitle = 'New Chat';

/** Central application store for UI state, bootstrap flows, and chat actions. */
export const useAppStore = create<AppStore>((set, get) => ({
  bootstrapped: false,
  loading: false,
  view: 'chat',
  settings: null,
  modelsRootExists: true,
  runtimeHealth: null,
  models: [],
  conversations: [],
  activeConversation: null,
  pendingAttachments: [],
  streamingAssistantText: '',
  streamingReasoningSummary: '',
  isStreaming: false,
  errorMessage: null,

  bootstrap: async () => {
    set({ loading: true, errorMessage: null });
    try {
      const bootstrap = await fetchBootstrap();
      set({
        bootstrapped: true,
        loading: false,
        settings: bootstrap.settings,
        modelsRootExists: bootstrap.modelsRootExists,
        runtimeHealth: bootstrap.runtimeHealth,
        models: bootstrap.models,
        conversations: bootstrap.conversations,
      });

      if (bootstrap.conversations[0]) {
        await get().selectConversation(bootstrap.conversations[0].conversation_id);
      }
    } catch (error) {
      set({ loading: false, errorMessage: error instanceof Error ? error.message : 'Failed to load MyGPT.' });
    }
  },

  openSettings: () => set({ view: 'settings' }),
  openChat: () => set({ view: 'chat' }),

  selectConversation: async (conversationId: string) => {
    set({ loading: true, errorMessage: null, view: 'chat' });
    try {
      const activeConversation = await fetchConversation(conversationId);
      set({ loading: false, activeConversation });
    } catch (error) {
      set({ loading: false, errorMessage: error instanceof Error ? error.message : 'Failed to load conversation.' });
    }
  },

  deleteConversation: async (conversationId: string) => {
    set({ loading: true, errorMessage: null });
    try {
      await deleteConversationRequest(conversationId);
      const { conversations } = get();
      const nextConversations = conversations.filter((conversation) => conversation.conversation_id !== conversationId);
      const nextSelectedConversationId =
        get().activeConversation?.conversation_id === conversationId ? nextConversations[0]?.conversation_id ?? null : get().activeConversation?.conversation_id ?? null;

      set((state) => ({
        loading: false,
        conversations: nextConversations,
        activeConversation:
          state.activeConversation?.conversation_id === conversationId ? null : state.activeConversation,
      }));

      if (nextSelectedConversationId) {
        await get().selectConversation(nextSelectedConversationId);
        return;
      }

      set({
        activeConversation: null,
        pendingAttachments: [],
        streamingAssistantText: '',
        streamingReasoningSummary: '',
        isStreaming: false,
        view: 'chat',
      });
    } catch (error) {
      set({ loading: false, errorMessage: error instanceof Error ? error.message : 'Failed to delete conversation.' });
    }
  },

  startNewChat: () =>
    set({
      view: 'chat',
      activeConversation: {
        conversation_id: `draft-${Date.now()}`,
        title: defaultConversationTitle,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        group_label: 'Today',
        selected: true,
        messages: [],
      },
      pendingAttachments: [],
      streamingAssistantText: '',
      streamingReasoningSummary: '',
      errorMessage: null,
    }),

  addAttachment: async (file: File) => {
    set({ loading: true, errorMessage: null });
    try {
      const uploaded = await uploadAttachment(file);
      set((state) => ({
        loading: false,
        pendingAttachments: [...state.pendingAttachments, uploaded],
      }));
    } catch (error) {
      set({ loading: false, errorMessage: error instanceof Error ? error.message : 'Attachment upload failed.' });
    }
  },

  removeAttachment: (attachmentId: string) =>
    set((state) => ({
      pendingAttachments: state.pendingAttachments.filter((attachment) => attachment.attachment_id !== attachmentId),
    })),

  saveSettings: async (settings: AppSettings) => {
    set({ loading: true, errorMessage: null });
    try {
      const saved = await updateSettings(settings);
      set({ settings: saved, loading: false });
      const bootstrap = await fetchBootstrap();
      set({
        runtimeHealth: bootstrap.runtimeHealth,
        models: bootstrap.models,
        modelsRootExists: bootstrap.modelsRootExists,
        conversations: bootstrap.conversations,
      });
    } catch (error) {
      set({ loading: false, errorMessage: error instanceof Error ? error.message : 'Failed to save settings.' });
    }
  },

  restoreDefaults: async () => {
    set({ loading: true, errorMessage: null });
    try {
      const saved = await resetSettings();
      const bootstrap = await fetchBootstrap();
      set({
        settings: saved,
        runtimeHealth: bootstrap.runtimeHealth,
        models: bootstrap.models,
        modelsRootExists: bootstrap.modelsRootExists,
        conversations: bootstrap.conversations,
        loading: false,
      });
    } catch (error) {
      set({ loading: false, errorMessage: error instanceof Error ? error.message : 'Failed to restore defaults.' });
    }
  },

  refreshRuntimeHealth: async () => {
    try {
      const runtimeHealth = await fetchRuntimeHealth();
      set({ runtimeHealth });
    } catch {
      set({
        runtimeHealth: {
          state: {
            status: 'offline',
            detail: 'Runtime health check failed',
          },
          process_running: false,
          reachable: false,
          selected_model_path: get().settings?.selected_model_path ?? '',
          selected_mmproj_path: get().settings?.selected_mmproj_path ?? null,
          last_failure: null,
        },
      });
    }
  },

  sendMessage: async (input) => {
    const state = get();
    if (!input.content.trim() && state.pendingAttachments.length === 0) {
      return;
    }
    const pendingAttachments = state.pendingAttachments;
    const conversationId = state.activeConversation?.conversation_id.startsWith('draft-')
      ? null
      : state.activeConversation?.conversation_id;

    const userMessage = {
      message_id: `local-user-${Date.now()}`,
      role: 'user' as const,
      content: input.content,
      created_at: new Date().toISOString(),
      attachments: state.pendingAttachments,
      reasoning_summary: null,
    };

    set((current) => ({
      isStreaming: true,
      errorMessage: null,
      pendingAttachments: [],
      streamingAssistantText: '',
      streamingReasoningSummary: '',
      activeConversation: current.activeConversation
        ? {
            ...current.activeConversation,
            messages: [...current.activeConversation.messages, userMessage],
            title:
              current.activeConversation.title === defaultConversationTitle && input.content.trim()
                ? input.content.trim().slice(0, 48)
                : current.activeConversation.title,
          }
        : {
            conversation_id: `draft-${Date.now()}`,
            title: input.content.trim().slice(0, 48) || defaultConversationTitle,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            group_label: 'Today',
            selected: true,
            messages: [userMessage],
          },
    }));

    let streamConversationId = conversationId;
    try {
      await streamChat(
        {
          ...input,
          conversation_id: conversationId,
          attachments: pendingAttachments.map((attachment) => attachment.attachment_id),
        },
        (event) => {
          streamConversationId = event.conversation_id;
          if (event.type === 'reasoning_summary') {
            set({ streamingReasoningSummary: event.reasoning_summary ?? '' });
          }
          if (event.type === 'delta') {
            set((current) => ({
              streamingAssistantText: `${current.streamingAssistantText}${event.delta ?? ''}`,
            }));
          }
          if (event.type === 'error') {
            set({ errorMessage: event.error ?? 'Streaming failed.' });
          }
        },
      );

      const bootstrap = await fetchBootstrap();
      const nextConversationId = streamConversationId ?? bootstrap.conversations[0]?.conversation_id;
      const activeConversation = nextConversationId ? await fetchConversation(nextConversationId) : null;
      set({
        conversations: bootstrap.conversations,
        models: bootstrap.models,
        modelsRootExists: bootstrap.modelsRootExists,
        runtimeHealth: bootstrap.runtimeHealth,
        activeConversation,
        isStreaming: false,
        pendingAttachments: [],
        streamingAssistantText: '',
        streamingReasoningSummary: '',
      });
    } catch (error) {
      set({
        isStreaming: false,
        pendingAttachments,
        errorMessage: error instanceof Error ? error.message : 'Failed to send message.',
      });
    }
  },
}));
