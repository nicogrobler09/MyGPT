/** Settings screen for runtime paths, model defaults, and local UI preferences. */

import { AlertTriangle, ArrowLeft, CheckCircle2, FolderOpen, Info, RotateCcw, SlidersHorizontal } from 'lucide-react';
import { useEffect, useState } from 'react';
import { pickModelsFolder, pickMultimodalExecutable, pickRuntimeExecutable } from '../lib/api';
import type { AppSettings, DiscoveredModel, RuntimeHealth } from '../lib/api';

/** Maximum context length allowed by the settings form. */
const MAX_CONTEXT_LENGTH = 65536;

/** Clamp a user-entered context length into the supported runtime range. */
function clampContextLength(value: number) {
  if (!Number.isFinite(value)) {
    return 4096;
  }

  return Math.min(MAX_CONTEXT_LENGTH, Math.max(256, Math.round(value)));
}

/** Props for the settings screen component. */
interface SettingsViewProps {
  settings: AppSettings;
  models: DiscoveredModel[];
  modelsRootExists: boolean;
  runtimeHealth: RuntimeHealth | null;
  onSave: (settings: AppSettings) => Promise<void>;
  onReset: () => Promise<void>;
  onBack: () => void;
  focusModelsFolderInput?: boolean;
}

type SetupNoticeStatus = 'ready' | 'warning' | 'info';

interface SetupNotice {
  title: string;
  detail: string;
  status: SetupNoticeStatus;
}

function isWindowsExecutablePath(path: string) {
  return path.trim().toLowerCase().endsWith('.exe');
}

function renderSetupNoticeIcon(status: SetupNoticeStatus) {
  if (status === 'ready') {
    return <CheckCircle2 size={18} />;
  }

  if (status === 'warning') {
    return <AlertTriangle size={18} />;
  }

  return <Info size={18} />;
}

/** Apply one of the built-in runtime presets to a settings draft. */
function applyPreset(settings: AppSettings, preset: string): AppSettings {
  const next = structuredClone(settings);
  if (preset === 'faster') {
    next.runtime.n_predict = 512;
    next.runtime.context_length = 2048;
    next.runtime.top_p = 0.1;
  }
  if (preset === 'balanced') {
    next.runtime.context_length = 4096;
    next.runtime.n_predict = 1024;
    next.runtime.temperature = 0.2;
  }
  if (preset === 'accurate') {
    next.runtime.temperature = 0.0;
    next.runtime.top_k = 1;
    next.runtime.top_p = 0.1;
    next.runtime.n_predict = 1536;
  }
  if (preset === 'vision') {
    next.runtime.context_length = 4096;
    next.attachments.max_file_size_mb = 75;
  }
  if (preset === 'long_context') {
    next.runtime.context_length = MAX_CONTEXT_LENGTH;
    next.runtime.n_predict = 4096;
  }
  next.runtime.context_length = clampContextLength(next.runtime.context_length);
  return next;
}

/** Render and edit the persisted application settings. */
export function SettingsView({
  settings,
  models,
  modelsRootExists,
  runtimeHealth,
  onSave,
  onReset,
  onBack,
  focusModelsFolderInput = false,
}: SettingsViewProps) {
  const [draft, setDraft] = useState(settings);
  const [pickerError, setPickerError] = useState<string | null>(null);
  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    setDraft(settings);
  }, [settings]);

  useEffect(() => {
    setSaveFeedback(null);
  }, [draft.models_root, draft.runtime.server_executable, draft.runtime.multimodal_cli_executable, draft.selected_model_path]);

  /** Open a native folder picker and update the models-root draft field. */
  async function handlePickModelsFolder() {
    try {
      const selectedPath = await pickModelsFolder(draft.models_root);
      if (selectedPath) {
        setDraft({ ...draft, models_root: selectedPath });
      }
      setPickerError(null);
    } catch (error) {
      setPickerError(error instanceof Error ? error.message : 'Unable to open the models folder picker.');
    }
  }

  /** Open a native file picker for the runtime executable field. */
  async function handlePickRuntimeExecutable() {
    try {
      const selectedPath = await pickRuntimeExecutable(draft.runtime.server_executable);
      if (selectedPath) {
        setDraft({ ...draft, runtime: { ...draft.runtime, server_executable: selectedPath } });
      }
      setPickerError(null);
    } catch (error) {
      setPickerError(error instanceof Error ? error.message : 'Unable to open the runtime executable picker.');
    }
  }

  /** Open a native file picker for the multimodal helper executable field. */
  async function handlePickMultimodalExecutable() {
    try {
      const selectedPath = await pickMultimodalExecutable(draft.runtime.multimodal_cli_executable);
      if (selectedPath) {
        setDraft({ ...draft, runtime: { ...draft.runtime, multimodal_cli_executable: selectedPath } });
      }
      setPickerError(null);
    } catch (error) {
      setPickerError(error instanceof Error ? error.message : 'Unable to open the multimodal executable picker.');
    }
  }

  const modelsRoot = draft.models_root.trim();
  const serverExecutable = draft.runtime.server_executable.trim();
  const multimodalExecutable = draft.runtime.multimodal_cli_executable.trim();
  const selectedModel = models.find((model) => model.model_path === draft.selected_model_path) ?? null;
  const selectedModelMissing = Boolean(draft.selected_model_path) && !selectedModel;
  const selectedModelSelectValue = selectedModel
    ? draft.selected_model_path
    : draft.selected_model_path
      ? '__missing__'
      : '';
  const selectedModelRequiresVisionSupport = selectedModel?.modality !== 'text';
  const hasProjectorSupport = Boolean(selectedModel?.mmproj_path || draft.selected_mmproj_path);
  const runtimeStatusDetail = runtimeHealth && runtimeHealth.state.status !== 'ready' ? runtimeHealth.state.detail : null;
  const selectedModelSummary = selectedModel
    ? `${selectedModel.model_name} is selected${selectedModel.modality !== 'text' ? ' and includes multimodal support.' : ' for text chat.'}`
    : '';
  const selectedModelFieldNote = selectedModel
    ? `${selectedModel.model_name} is ready${selectedModel.modality !== 'text' ? ' with multimodal support.' : ' for text chat.'}`
    : '';
  const missingRequiredPaths = [
    !modelsRoot ? 'models folder' : null,
    !serverExecutable ? 'llama-server.exe' : null,
    selectedModelRequiresVisionSupport && !multimodalExecutable ? 'llama-mtmd-cli.exe' : null,
  ].filter((value): value is string => value !== null);
  const saveBlockedMessage =
    missingRequiredPaths.length === 0
      ? null
      : `Add ${missingRequiredPaths.join(', ')} before saving these settings.`;

  const setupNotices: SetupNotice[] = [
    !modelsRoot
      ? {
          title: 'Models folder needs a path',
          detail: 'Pick the directory that contains your GGUF model files so discovery can run.',
          status: 'warning',
        }
      : !modelsRootExists
        ? {
            title: 'Models folder is not available',
            detail: 'The configured path does not exist yet or cannot be reached from this machine.',
            status: 'warning',
          }
        : models.length === 0
          ? {
              title: 'No models were discovered',
              detail: 'The folder exists, but MyGPT did not find any usable GGUF model files inside it.',
              status: 'warning',
            }
          : {
              title: 'Models folder looks good',
              detail: `${models.length} discovered model${models.length === 1 ? '' : 's'} available for selection.`,
              status: 'ready',
            },
    !draft.selected_model_path
      ? {
          title: 'Select a default model',
          detail: 'Choose one discovered model to use as the default chat runtime.',
          status: 'warning',
        }
      : selectedModelMissing
        ? {
            title: 'Saved model is no longer available',
            detail: 'The selected model path is not in the current discovery results. Pick a discovered model before relying on chat startup.',
            status: 'warning',
          }
        : {
            title: 'Default model is configured',
            detail: selectedModelSummary,
            status: 'ready',
          },
    !serverExecutable
      ? {
          title: 'Runtime executable is required',
          detail: 'Point this to llama-server.exe so MyGPT can launch the local runtime.',
          status: 'warning',
        }
      : !isWindowsExecutablePath(serverExecutable)
        ? {
            title: 'Runtime path should target a Windows executable',
            detail: 'On this machine the runtime path should normally end with llama-server.exe.',
            status: 'warning',
          }
        : {
            title: 'Runtime executable is configured',
            detail: 'Text and general model serving can start once the selected model is available.',
            status: 'ready',
          },
    selectedModelRequiresVisionSupport
      ? !multimodalExecutable
        ? {
            title: 'Vision helper executable is required for this model',
            detail: 'The selected model is multimodal, so set llama-mtmd-cli.exe before using image inputs.',
            status: 'warning',
          }
        : !isWindowsExecutablePath(multimodalExecutable)
          ? {
              title: 'Vision helper path should target a Windows executable',
              detail: 'On this machine the multimodal helper path should normally end with llama-mtmd-cli.exe.',
              status: 'warning',
            }
          : !hasProjectorSupport
            ? {
                title: 'Matching mmproj file is still missing',
                detail: 'This multimodal model needs a compatible mmproj file in the models folder before image analysis can work.',
                status: 'warning',
              }
            : {
                title: 'Vision support is configured',
                detail: 'The selected multimodal model has both the helper executable and projector support available.',
                status: 'ready',
              }
      : multimodalExecutable
        ? {
            title: 'Vision helper is configured',
            detail: 'This path is optional for text-only models and will be used when you switch to a multimodal model.',
            status: 'info',
          }
        : {
            title: 'Vision helper is optional right now',
            detail: 'You only need llama-mtmd-cli.exe when working with an image-capable model.',
            status: 'info',
          },
  ];

  const warningCount = setupNotices.filter((notice) => notice.status === 'warning').length;

  async function handleSave() {
    if (saveBlockedMessage) {
      setSaveFeedback(saveBlockedMessage);
      return;
    }

    setSaveFeedback(null);
    setIsSaving(true);
    try {
      await onSave(draft);
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <div className="settings-view">
      <div className="settings-header-row">
        <div className="settings-heading-group">
          <button className="back-arrow-button" onClick={onBack} type="button" aria-label="Back to chat">
            <ArrowLeft size={18} />
          </button>
          <h2>Settings</h2>
        </div>
      </div>

      <section className="settings-card settings-setup-card">
        <div className="settings-card-header">
          <div>
            <h3>Setup Checklist</h3>
            <p>Use this to confirm the app can discover a model and start the local runtime cleanly.</p>
          </div>
        </div>
        <div className={`settings-setup-summary ${warningCount > 0 ? 'warning' : 'ready'}`}>
          <strong>{warningCount > 0 ? `${warningCount} setup item${warningCount === 1 ? '' : 's'} still need attention` : 'Core setup looks ready'}</strong>
          <p>{runtimeStatusDetail ?? 'These checks are based on the current settings draft and discovered model list.'}</p>
        </div>
        <div className="settings-checklist">
          {setupNotices.map((notice) => (
            <div className={`settings-check-item ${notice.status}`} key={notice.title}>
              <div className="settings-check-icon">{renderSetupNoticeIcon(notice.status)}</div>
              <div className="settings-check-copy">
                <strong>{notice.title}</strong>
                <p>{notice.detail}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="settings-card">
        <div className="settings-card-header">
          <div>
            <h3>Model Location</h3>
            <p>Choose the models root and default model stack.</p>
          </div>
        </div>
        {pickerError ? <p className="settings-inline-error">{pickerError}</p> : null}
        <div className="settings-grid two-col">
          <label>
            <span>Models folder</span>
            <div className="settings-input-row">
              <input
                autoFocus={focusModelsFolderInput}
                value={draft.models_root}
                onChange={(event) => setDraft({ ...draft, models_root: event.target.value })}
              />
              <button className="settings-picker-button" onClick={() => void handlePickModelsFolder()} type="button">
                <FolderOpen size={16} />
                <span>Browse</span>
              </button>
            </div>
            <p className={`settings-field-note ${!modelsRoot ? 'warning' : !modelsRootExists ? 'warning' : models.length === 0 ? 'warning' : 'ready'}`}>
              {!modelsRoot
                ? 'Required. Choose the folder that contains your GGUF files.'
                : !modelsRootExists
                  ? 'This path is currently missing or unreachable.'
                  : models.length === 0
                    ? 'The folder is reachable, but no usable GGUF models were discovered yet.'
                    : `${models.length} discovered model${models.length === 1 ? '' : 's'} found in this folder.`}
            </p>
          </label>
          <label>
            <span>Default model</span>
            <select
              value={selectedModelSelectValue}
              disabled={models.length === 0}
              onChange={(event) => setDraft({ ...draft, selected_model_path: event.target.value })}
            >
              {models.length === 0 ? <option value="">No discovered models available yet</option> : null}
              {models.length > 0 ? <option value="">Select a discovered model</option> : null}
              {selectedModelMissing ? <option value="__missing__">Saved model is no longer available</option> : null}
              {models.map((model) => (
                <option key={model.model_path} value={model.model_path}>
                  {model.model_name}
                </option>
              ))}
            </select>
            <p className={`settings-field-note ${!draft.selected_model_path || selectedModelMissing ? 'warning' : 'ready'}`}>
              {!draft.selected_model_path
                ? 'Pick one discovered model to use as the default for new chats.'
                : selectedModelMissing
                  ? 'The saved model path is no longer in the current discovery results.'
                  : selectedModelFieldNote}
            </p>
          </label>
          <label>
            <span>`llama-server.exe`</span>
            <div className="settings-input-row">
              <input
                value={draft.runtime.server_executable}
                onChange={(event) =>
                  setDraft({ ...draft, runtime: { ...draft.runtime, server_executable: event.target.value } })
                }
              />
              <button className="settings-picker-button" onClick={() => void handlePickRuntimeExecutable()} type="button">
                <FolderOpen size={16} />
                <span>Browse</span>
              </button>
            </div>
            <p className={`settings-field-note ${!serverExecutable || !isWindowsExecutablePath(serverExecutable) ? 'warning' : 'info'}`}>
              {!serverExecutable
                ? 'Required. Point this to the llama.cpp server executable.'
                : !isWindowsExecutablePath(serverExecutable)
                  ? 'Expected a Windows executable path, usually llama-server.exe.'
                  : 'Used to launch the local inference server for chat requests.'}
            </p>
          </label>
          <label>
            <span>`llama-mtmd-cli.exe`</span>
            <div className="settings-input-row">
              <input
                value={draft.runtime.multimodal_cli_executable}
                onChange={(event) =>
                  setDraft({ ...draft, runtime: { ...draft.runtime, multimodal_cli_executable: event.target.value } })
                }
              />
              <button className="settings-picker-button" onClick={() => void handlePickMultimodalExecutable()} type="button">
                <FolderOpen size={16} />
                <span>Browse</span>
              </button>
            </div>
            <p className={`settings-field-note ${selectedModelRequiresVisionSupport && (!multimodalExecutable || !hasProjectorSupport) ? 'warning' : 'info'}`}>
              {selectedModelRequiresVisionSupport
                ? !multimodalExecutable
                  ? 'Required for the selected multimodal model when you want image input support.'
                  : !hasProjectorSupport
                    ? 'The executable is set, but this model still needs a matching mmproj file.'
                    : 'Ready for image-capable models and multimodal requests.'
                : 'Optional for text-only models. Add it now if you plan to switch to a vision model later.'}
            </p>
          </label>
        </div>
      </section>

      <section className="settings-card">
        <div className="settings-card-header">
          <div>
            <h3>Model Parameters</h3>
            <p>Expose the practical `llama.cpp` controls for local desktop use.</p>
          </div>
          <SlidersHorizontal size={18} />
        </div>
        <div className="settings-grid four-col">
          <label>
            <span>Context</span>
            <input
              type="number"
              min={256}
              max={MAX_CONTEXT_LENGTH}
              value={draft.runtime.context_length}
              onChange={(event) =>
                setDraft({
                  ...draft,
                  runtime: {
                    ...draft.runtime,
                    context_length: clampContextLength(Number(event.target.value)),
                  },
                })
              }
            />
          </label>
          <label>
            <span>Max tokens</span>
            <input
              type="number"
              value={draft.runtime.n_predict}
              onChange={(event) =>
                setDraft({ ...draft, runtime: { ...draft.runtime, n_predict: Number(event.target.value) } })
              }
            />
          </label>
          <label>
            <span>Temperature</span>
            <input
              type="number"
              step="0.1"
              value={draft.runtime.temperature}
              onChange={(event) =>
                setDraft({ ...draft, runtime: { ...draft.runtime, temperature: Number(event.target.value) } })
              }
            />
          </label>
          <label>
            <span>Top-k</span>
            <input
              type="number"
              value={draft.runtime.top_k}
              onChange={(event) => setDraft({ ...draft, runtime: { ...draft.runtime, top_k: Number(event.target.value) } })}
            />
          </label>
          <label>
            <span>Top-p</span>
            <input
              type="number"
              step="0.1"
              value={draft.runtime.top_p}
              onChange={(event) => setDraft({ ...draft, runtime: { ...draft.runtime, top_p: Number(event.target.value) } })}
            />
          </label>
          <label>
            <span>GPU layers</span>
            <input
              type="number"
              value={draft.runtime.gpu_layers}
              onChange={(event) =>
                setDraft({ ...draft, runtime: { ...draft.runtime, gpu_layers: Number(event.target.value) } })
              }
            />
          </label>
          <label>
            <span>Threads</span>
            <input
              type="number"
              value={draft.runtime.thread_count}
              onChange={(event) =>
                setDraft({ ...draft, runtime: { ...draft.runtime, thread_count: Number(event.target.value) } })
              }
            />
          </label>
          <label>
            <span>Batch size</span>
            <input
              type="number"
              value={draft.runtime.batch_size}
              onChange={(event) =>
                setDraft({ ...draft, runtime: { ...draft.runtime, batch_size: Number(event.target.value) } })
              }
            />
          </label>
        </div>
      </section>

      <section className="settings-card">
        <div className="settings-card-header">
          <div>
            <h3>Quick Action Presets</h3>
            <p>Apply grouped parameter changes, then fine-tune manually.</p>
          </div>
        </div>
        <div className="preset-row">
          <button type="button" onClick={() => setDraft(applyPreset(draft, 'faster'))}>Faster</button>
          <button type="button" onClick={() => setDraft(applyPreset(draft, 'balanced'))}>Balanced</button>
          <button type="button" onClick={() => setDraft(applyPreset(draft, 'accurate'))}>More Accurate</button>
          <button type="button" onClick={() => setDraft(applyPreset(draft, 'vision'))}>Vision Optimized</button>
          <button type="button" onClick={() => setDraft(applyPreset(draft, 'long_context'))}>Long Context</button>
        </div>
      </section>

      <section className="settings-card">
        <div className="settings-card-header">
          <div>
            <h3>System Prompt And Limits</h3>
            <p>Control the visible assistant behavior and local attachment limits.</p>
          </div>
        </div>
        <div className="settings-grid two-col">
          <label className="full-span">
            <span>System prompt</span>
            <textarea
              rows={5}
              value={draft.prompt.system_prompt}
              onChange={(event) =>
                setDraft({ ...draft, prompt: { ...draft.prompt, system_prompt: event.target.value } })
              }
            />
          </label>
          <label>
            <span>Attachment size limit (MB)</span>
            <input
              type="number"
              value={draft.attachments.max_file_size_mb}
              onChange={(event) =>
                setDraft({
                  ...draft,
                  attachments: { ...draft.attachments, max_file_size_mb: Number(event.target.value) },
                })
              }
            />
          </label>
          <label>
            <span>Audio size limit (MB)</span>
            <input
              type="number"
              value={draft.attachments.max_audio_size_mb}
              onChange={(event) =>
                setDraft({
                  ...draft,
                  attachments: { ...draft.attachments, max_audio_size_mb: Number(event.target.value) },
                })
              }
            />
          </label>
          <label className="settings-toggle-card full-span">
            <span>Keyboard behavior</span>
            <button
              className={`settings-toggle ${draft.ui.enter_sends_message ? 'active' : ''}`}
              onClick={() =>
                setDraft({
                  ...draft,
                  ui: { ...draft.ui, enter_sends_message: !draft.ui.enter_sends_message },
                })
              }
              type="button"
            >
              <span className="settings-toggle-copy">
                <strong>Enter sends message</strong>
                <small>{draft.ui.enter_sends_message ? 'Shift+Enter inserts a new line' : 'Enter inserts a new line'}</small>
              </span>
              <span className="settings-toggle-track">
                <span className="settings-toggle-thumb" />
              </span>
            </button>
          </label>
        </div>
      </section>

      <div className="settings-actions">
        <button className="settings-action-button primary" disabled={isSaving} onClick={() => void handleSave()} type="button">
          {isSaving ? 'Saving...' : 'Save Changes'}
        </button>
        {saveFeedback ? <p className="settings-save-feedback">{saveFeedback}</p> : null}
        <button className="settings-action-button" onClick={() => void onReset()} type="button">
          <RotateCcw size={16} />
          <span>Reset To Defaults</span>
        </button>
      </div>
    </div>
  );
}
