/** Composer controls for chat input, attachments, model choice, and send actions. */

import { Check, ChevronDown, Globe2, Paperclip, Send, Square, Zap } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import type { AttachmentReference, DiscoveredModel, ThinkingMode } from '../lib/api';

/** Props passed to the composer dock component. */
interface ComposerProps {
  attachments: AttachmentReference[];
  models: DiscoveredModel[];
  selectedModelPath: string;
  defaultThinkingMode: ThinkingMode;
  defaultWebEnabled: boolean;
  enterSendsMessage: boolean;
  isStreaming: boolean;
  onUploadFiles: (files: FileList) => void;
  onRemoveAttachment: (attachmentId: string) => void;
  onSend: (payload: { content: string; thinkingMode: ThinkingMode; modelPath: string; webEnabled: boolean }) => Promise<void>;
}

/** Shorten verbose GGUF filenames for the model selection pill. */
function shortenModelName(modelName: string): string {
  const withoutSuffix = modelName.replace(/\.gguf$/i, '');
  const compact = withoutSuffix
    .replace(/-Q\d+.*$/i, '')
    .replace(/-HauhauCS-Aggressive/gi, '')
    .replace(/-Uncensored/gi, '')
    .replace(/-{2,}/g, '-')
    .trim();

  if (compact.length <= 26) {
    return compact;
  }

  return `${compact.slice(0, 23).trim()}...`;
}

/** Render the message composer and related chat controls. */
export function Composer({
  attachments,
  models,
  selectedModelPath,
  defaultThinkingMode,
  defaultWebEnabled,
  enterSendsMessage,
  isStreaming,
  onUploadFiles,
  onRemoveAttachment,
  onSend,
}: ComposerProps) {
  const [input, setInput] = useState('');
  const [thinkingMode, setThinkingMode] = useState<ThinkingMode>(defaultThinkingMode);
  const [webEnabled, setWebEnabled] = useState(defaultWebEnabled);
  const [modelPath, setModelPath] = useState(selectedModelPath);
  const [modelMenuOpen, setModelMenuOpen] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const modelMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setThinkingMode(defaultThinkingMode);
  }, [defaultThinkingMode]);

  useEffect(() => {
    setWebEnabled(defaultWebEnabled);
  }, [defaultWebEnabled]);

  useEffect(() => {
    setModelPath(selectedModelPath);
  }, [selectedModelPath]);

  useEffect(() => {
    if (!modelMenuOpen) {
      return;
    }

    function handlePointerDown(event: MouseEvent) {
      if (!modelMenuRef.current?.contains(event.target as Node)) {
        setModelMenuOpen(false);
      }
    }

    function handleEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setModelMenuOpen(false);
      }
    }

    window.addEventListener('mousedown', handlePointerDown);
    window.addEventListener('keydown', handleEscape);

    return () => {
      window.removeEventListener('mousedown', handlePointerDown);
      window.removeEventListener('keydown', handleEscape);
    };
  }, [modelMenuOpen]);

  const selectedModel = useMemo(
    () => models.find((model) => model.model_path === modelPath) ?? models[0],
    [modelPath, models],
  );

  const modelDisplayName = selectedModel ? shortenModelName(selectedModel.model_name) : 'Selected Model';

  /** Send the current draft message and restore it if the request fails. */
  async function handleSend() {
    if (!input.trim() && attachments.length === 0) {
      return;
    }

    const pendingInput = input;
    setInput('');

    try {
      await onSend({ content: pendingInput, thinkingMode, modelPath, webEnabled });
    } catch {
      setInput(pendingInput);
    }
  }

  return (
    <div className="composer-shell">
      {attachments.length > 0 ? (
        <div className="composer-attachments">
          {attachments.map((attachment) => (
            <button key={attachment.attachment_id} className="attachment-chip removable" onClick={() => onRemoveAttachment(attachment.attachment_id)} type="button">
              <span>{attachment.filename}</span>
            </button>
          ))}
        </div>
      ) : null}

      <textarea
        className="composer-input"
        placeholder="Send a message"
        value={input}
        onChange={(event) => setInput(event.target.value)}
        onKeyDown={(event) => {
          if (enterSendsMessage && event.key === 'Enter' && !event.shiftKey) {
            event.preventDefault();
            void handleSend();
          }
        }}
      />

      <div className="composer-controls">
        <div className="composer-control-group">
          <label className="composer-pill">
            <Zap size={16} />
            <select value={thinkingMode} onChange={(event) => setThinkingMode(event.target.value as ThinkingMode)}>
              <option value="thinking">Thinking</option>
              <option value="no_thinking">No Thinking</option>
            </select>
          </label>

          <button className="icon-pill" onClick={() => fileInputRef.current?.click()} type="button">
            <Paperclip size={16} />
          </button>
          <input
            ref={fileInputRef}
            className="hidden-input"
            type="file"
            multiple
            onChange={(event) => {
              if (event.target.files) {
                onUploadFiles(event.target.files);
                event.target.value = '';
              }
            }}
          />

          <button className={`icon-pill ${webEnabled ? 'enabled' : ''}`} onClick={() => setWebEnabled((value) => !value)} type="button">
            <Globe2 size={16} />
          </button>
        </div>

        <div className="composer-control-group right">
          <div className="model-dropdown" ref={modelMenuRef}>
            <button
              className="composer-pill model-pill model-pill-button"
              onClick={() => setModelMenuOpen((value) => !value)}
              type="button"
            >
              <span className="model-pill-label">{modelDisplayName}</span>
              <ChevronDown size={16} />
            </button>

            {modelMenuOpen ? (
              <div className="model-dropdown-menu" role="listbox" aria-label="Select model">
                {models.map((model) => (
                  <button
                    key={model.model_path}
                    className={`model-dropdown-option ${model.model_path === modelPath ? 'selected' : ''}`}
                    onClick={() => {
                      setModelPath(model.model_path);
                      setModelMenuOpen(false);
                    }}
                    type="button"
                  >
                    <span>{model.model_name}</span>
                    {model.model_path === modelPath ? <Check size={15} /> : null}
                  </button>
                ))}
              </div>
            ) : null}
          </div>

          <button className="send-button" disabled={isStreaming} onClick={() => void handleSend()} type="button">
            {isStreaming ? <Square size={18} /> : <Send size={18} />}
          </button>
        </div>
      </div>
    </div>
  );
}
