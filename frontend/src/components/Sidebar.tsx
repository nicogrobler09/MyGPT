/** Sidebar navigation for conversations, runtime status, and app-level actions. */

import { Check, Cog, Globe2, MessageSquarePlus, PanelLeftClose, PanelLeftOpen, Sparkles, Trash2, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import type { ConversationSummary, RuntimeHealth } from '../lib/api';

/** Props for the collapsible left navigation rail. */
interface SidebarProps {
  conversations: ConversationSummary[];
  runtimeHealth: RuntimeHealth | null;
  webEnabledByDefault: boolean;
  selectedConversationId: string | null;
  isCollapsed: boolean;
  onNewChat: () => void;
  onOpenSettings: () => void;
  onDeleteConversation: (conversationId: string) => void;
  onSelectConversation: (conversationId: string) => void;
  onToggleCollapse: () => void;
}

/** Group conversations by the date bucket label shown in the sidebar. */
function groupConversations(conversations: ConversationSummary[]) {
  const groups = new Map<string, ConversationSummary[]>();
  for (const conversation of conversations) {
    const entries = groups.get(conversation.group_label) ?? [];
    entries.push(conversation);
    groups.set(conversation.group_label, entries);
  }
  return groups;
}

/** Render the conversation sidebar in expanded or collapsed form. */
export function Sidebar({
  conversations,
  runtimeHealth,
  webEnabledByDefault,
  selectedConversationId,
  isCollapsed,
  onNewChat,
  onOpenSettings,
  onDeleteConversation,
  onSelectConversation,
  onToggleCollapse,
}: SidebarProps) {
  const [pendingDeleteConversationId, setPendingDeleteConversationId] = useState<string | null>(null);
  const grouped = groupConversations(conversations);
  const logoSrc = `${import.meta.env.BASE_URL}logo.png`;
  const runtimeStatus = runtimeHealth?.state.status ?? 'offline';
  const runtimeFailure = runtimeHealth?.last_failure;
  const runtimeTooltip = runtimeFailure?.detail ?? runtimeHealth?.state.detail ?? 'Runtime status unavailable';
  const runtimeLabel =
    runtimeStatus === 'ready'
      ? 'Local Server Ready'
      : runtimeFailure?.summary ?? runtimeHealth?.state.detail ?? 'Runtime unavailable';

  useEffect(() => {
    if (!pendingDeleteConversationId) {
      return;
    }

    const stillExists = conversations.some((conversation) => conversation.conversation_id === pendingDeleteConversationId);
    if (!stillExists) {
      setPendingDeleteConversationId(null);
    }
  }, [conversations, pendingDeleteConversationId]);

  if (isCollapsed) {
    return (
      <aside className="sidebar collapsed">
        <button className="sidebar-icon-button collapsed-brand" onClick={onToggleCollapse} type="button" aria-label="Open sidebar">
          <PanelLeftOpen size={20} />
        </button>

        <button className="sidebar-icon-button primary" onClick={onNewChat} type="button" aria-label="New chat">
          <MessageSquarePlus size={20} />
        </button>

        <button className="sidebar-icon-button" onClick={onOpenSettings} type="button" aria-label="Open settings">
          <Cog size={20} />
        </button>

        <div className="collapsed-status-dot" title={runtimeTooltip} />

        <img className="brand-logo collapsed-logo" src={logoSrc} alt="MyGPT logo" />
      </aside>
    );
  }

  return (
    <aside className="sidebar">
      <div className="sidebar-leading-slot">
        <button className="sidebar-icon-button" onClick={onToggleCollapse} type="button" aria-label="Hide sidebar">
          <PanelLeftClose size={20} />
        </button>
      </div>

      <div className="nav-stack">
        <button className="rail-action primary" onClick={onNewChat} type="button">
          <span className="rail-action-icon">
            <MessageSquarePlus size={20} />
          </span>
          <span className="rail-action-label">New Chat</span>
        </button>
        <button className="rail-action" onClick={onOpenSettings} type="button">
          <span className="rail-action-icon">
            <Cog size={20} />
          </span>
          <span className="rail-action-label">Settings</span>
        </button>
      </div>

      <div className="history-stack">
        {[...grouped.entries()].map(([label, items]) => (
          <section key={label} className="history-group">
            <div className="history-label">{label}</div>
            <div className="history-items">
              {items.map((item) => (
                <div
                  key={item.conversation_id}
                  className={`history-item ${selectedConversationId === item.conversation_id ? 'selected' : ''}`}
                >
                  <button
                    className="history-item-button"
                    onClick={() => {
                      setPendingDeleteConversationId(null);
                      onSelectConversation(item.conversation_id);
                    }}
                    type="button"
                  >
                    <span>{item.title}</span>
                  </button>

                  {pendingDeleteConversationId === item.conversation_id ? (
                    <div className="history-confirm-actions">
                      <button
                        aria-label={`Confirm delete ${item.title}`}
                        className="history-confirm-button"
                        onClick={(event) => {
                          event.stopPropagation();
                          setPendingDeleteConversationId(null);
                          onDeleteConversation(item.conversation_id);
                        }}
                        type="button"
                      >
                        <Check size={15} />
                      </button>
                      <button
                        aria-label={`Cancel delete ${item.title}`}
                        className="history-cancel-button"
                        onClick={(event) => {
                          event.stopPropagation();
                          setPendingDeleteConversationId(null);
                        }}
                        type="button"
                      >
                        <X size={15} />
                      </button>
                    </div>
                  ) : (
                    <button
                      aria-label={`Delete ${item.title}`}
                      className="history-delete-button"
                      onClick={(event) => {
                        event.stopPropagation();
                        setPendingDeleteConversationId(item.conversation_id);
                      }}
                      type="button"
                    >
                      <Trash2 size={15} />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </section>
        ))}
      </div>

      <div className="sidebar-footer">
        <div className="sidebar-badges">
          <div className={`status-pill status-${runtimeStatus}`} title={runtimeTooltip}>
            <Sparkles size={14} />
            <span>{runtimeLabel}</span>
          </div>
          <div className="status-pill neutral">
            <Globe2 size={14} />
            <span>{webEnabledByDefault ? 'Web optional' : 'Local only by default'}</span>
          </div>
        </div>

        <div className="sidebar-footer-brand" aria-hidden="true">
          <img className="collapsed-logo" src={logoSrc} alt="" />
        </div>
      </div>
    </aside>
  );
}
