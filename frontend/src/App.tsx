/** Top-level application shell that coordinates view state, bootstrap, and setup prompts. */

import { useEffect, useState } from 'react';
import { AlertCircle, FolderSearch, Sparkles } from 'lucide-react';
import { ChatView } from './components/ChatView';
import { Composer } from './components/Composer';
import { SettingsView } from './components/SettingsView';
import { Sidebar } from './components/Sidebar';
import { useAppStore } from './state/appStore';

/** Root application component for the desktop chat interface. */
export default function App() {
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [showMissingModelsPrompt, setShowMissingModelsPrompt] = useState(false);
  const [focusModelsFolderInput, setFocusModelsFolderInput] = useState(false);
  const {
    bootstrapped,
    loading,
    view,
    settings,
    modelsRootExists,
    runtimeHealth,
    models,
    conversations,
    activeConversation,
    pendingAttachments,
    streamingAssistantText,
    streamingReasoningSummary,
    isStreaming,
    errorMessage,
    bootstrap,
    openSettings,
    openChat,
    selectConversation,
    deleteConversation,
    startNewChat,
    addAttachment,
    removeAttachment,
    saveSettings,
    restoreDefaults,
    refreshRuntimeHealth,
    sendMessage,
  } = useAppStore();

  useEffect(() => {
    if (!bootstrapped && !loading) {
      void bootstrap();
    }
  }, [bootstrapped, bootstrap, loading]);

  useEffect(() => {
    if (!bootstrapped) {
      return;
    }

    void refreshRuntimeHealth();
    const intervalId = window.setInterval(() => {
      void refreshRuntimeHealth();
    }, 3000);

    return () => {
      window.clearInterval(intervalId);
    };
  }, [bootstrapped, refreshRuntimeHealth]);

  useEffect(() => {
    if (!bootstrapped || !settings) {
      return;
    }

    setShowMissingModelsPrompt(!modelsRootExists);
  }, [bootstrapped, modelsRootExists, settings]);

  const selectedModelPath = settings?.selected_model_path ?? models[0]?.model_path ?? '';
  const thinkingMode = settings?.prompt.thinking_default ?? 'thinking';
  const webEnabled = settings?.retrieval.enabled_by_default ?? false;
  const enterSendsMessage = settings?.ui.enter_sends_message ?? false;
  const isSettingsView = view === 'settings' && !!settings;

  /** Route the missing-models prompt directly to the settings screen. */
  function handleOpenSettingsForModels() {
    setFocusModelsFolderInput(true);
    setShowMissingModelsPrompt(false);
    openSettings();
  }

  useEffect(() => {
    if (!isSettingsView) {
      setFocusModelsFolderInput(false);
      return;
    }

    requestAnimationFrame(() => {
      const settingsContainer = document.querySelector('.workspace-content.settings-mode');
      const pageContainer = document.scrollingElement;

      if (settingsContainer instanceof HTMLElement) {
        settingsContainer.scrollTo({ top: 0, behavior: 'auto' });
      }

      if (pageContainer instanceof HTMLElement) {
        pageContainer.scrollTo({ top: 0, behavior: 'auto' });
      }

      window.scrollTo({ top: 0, behavior: 'auto' });
    });
  }, [isSettingsView]);

  return (
    <div className={`app-shell ${sidebarCollapsed ? 'sidebar-collapsed' : ''} ${isSettingsView ? 'settings-open' : ''}`}>
      {!isSettingsView ? (
        <Sidebar
          conversations={conversations}
          runtimeHealth={runtimeHealth}
          webEnabledByDefault={webEnabled}
          selectedConversationId={activeConversation?.conversation_id ?? null}
          isCollapsed={sidebarCollapsed}
          onNewChat={startNewChat}
          onOpenSettings={openSettings}
          onDeleteConversation={(conversationId) => void deleteConversation(conversationId)}
          onSelectConversation={(conversationId) => void selectConversation(conversationId)}
          onToggleCollapse={() => setSidebarCollapsed((value) => !value)}
        />
      ) : null}

      <main className="workspace">
        {errorMessage ? (
          <div className="error-banner">
            <AlertCircle size={18} />
            <span>{errorMessage}</span>
          </div>
        ) : null}

        {isSettingsView ? (
          <div className="workspace-content settings-mode">
            <SettingsView
              settings={settings}
              models={models}
              modelsRootExists={modelsRootExists}
              runtimeHealth={runtimeHealth}
              onSave={saveSettings}
              onReset={restoreDefaults}
              onBack={openChat}
              focusModelsFolderInput={focusModelsFolderInput}
            />
          </div>
        ) : (
          <>
            <div className="workspace-content">
              <ChatView
                conversation={activeConversation}
                isStreaming={isStreaming}
                streamingAssistantText={streamingAssistantText}
                streamingReasoningSummary={streamingReasoningSummary}
                webEnabled={webEnabled}
              />
            </div>
            {settings ? (
              <div className="composer-dock">
                <Composer
                  attachments={pendingAttachments}
                  models={models}
                  selectedModelPath={selectedModelPath}
                  defaultThinkingMode={thinkingMode}
                  defaultWebEnabled={webEnabled}
                  enterSendsMessage={enterSendsMessage}
                  isStreaming={isStreaming}
                  onUploadFiles={(files) => {
                    Array.from(files).forEach((file) => {
                      void addAttachment(file);
                    });
                  }}
                  onRemoveAttachment={removeAttachment}
                  onSend={({ content, thinkingMode: nextThinkingMode, modelPath, webEnabled: nextWebEnabled }) =>
                    sendMessage({
                      content,
                      thinking_mode: nextThinkingMode,
                      model_path: modelPath,
                      web_enabled: nextWebEnabled,
                      attachments: [],
                    })
                  }
                />
              </div>
            ) : null}
          </>
        )}
      </main>

      {showMissingModelsPrompt && settings ? (
        <div className="modal-scrim" role="presentation">
          <div aria-labelledby="models-folder-modal-title" aria-modal="true" className="setup-modal" role="dialog">
            <div className="setup-modal-accent">
              <Sparkles size={16} />
              <span>First-Time Setup</span>
            </div>
            <div className="setup-modal-icon">
              <FolderSearch size={26} />
            </div>
            <div className="setup-modal-copy">
              <h2 id="models-folder-modal-title">Models folder not detected</h2>
              <p>
                MyGPT could not find the configured models folder, so local model discovery is unavailable until you point the app at the correct directory.
              </p>
            </div>
            <div className="setup-modal-path-card">
              <span className="setup-modal-label">Current models folder</span>
              <code>{settings.models_root}</code>
            </div>
            <div className="setup-modal-actions">
              <button className="settings-action-button primary" onClick={handleOpenSettingsForModels} type="button">
                Open Settings
              </button>
              <button className="settings-action-button" onClick={() => setShowMissingModelsPrompt(false)} type="button">
                Not Now
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
