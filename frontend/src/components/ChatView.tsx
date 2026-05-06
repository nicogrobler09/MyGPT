/** Chat transcript rendering, markdown formatting, and live-stream UI helpers. */

import { ArrowDown, Bot, Check, ChevronDown, ChevronUp, Copy, Globe2, Sparkles, User } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Components } from 'react-markdown';
import { useEffect, useRef, useState } from 'react';
import { createHtmlPreview } from '../lib/api';
import type { ConversationDetail } from '../lib/api';

/** Props for the main chat transcript view. */
interface ChatViewProps {
  conversation: ConversationDetail | null;
  isStreaming: boolean;
  streamingAssistantText: string;
  streamingReasoningSummary: string;
  webEnabled: boolean;
}

/** Props for a rendered markdown code block with copy/preview controls. */
interface CodeBlockProps {
  code: string;
  language?: string;
  className?: string;
}

/** Render a code block with copy support and HTML preview actions when relevant. */
function CodeBlock({ code, language, className }: CodeBlockProps) {
  const [copied, setCopied] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const resetTimerRef = useRef<number | null>(null);
  const isHtml = (language ?? '').toLowerCase() === 'html';

  useEffect(() => {
    return () => {
      if (resetTimerRef.current) {
        window.clearTimeout(resetTimerRef.current);
      }
    };
  }, []);

  /** Copy the current code block content to the clipboard. */
  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);

      if (resetTimerRef.current) {
        window.clearTimeout(resetTimerRef.current);
      }

      resetTimerRef.current = window.setTimeout(() => {
        resetTimerRef.current = null;
        setCopied(false);
      }, 1800);
    } catch {
      setCopied(false);
    }
  }

  /** Open the generated HTML preview in a new browser window. */
  async function handlePreview() {
    if (!isHtml) {
      return;
    }

    try {
      setPreviewing(true);
      const preview = await createHtmlPreview(code);
      window.open(preview.preview_url, '_blank', 'noopener,noreferrer');
    } finally {
      setPreviewing(false);
    }
  }

  return (
    <div className="code-block-shell">
      <div className="code-block-header">
        <span className="code-block-label">{language ?? 'code'}</span>
        <div className="code-block-actions">
          {isHtml ? (
            <button
              aria-label="Preview HTML"
              className="code-preview-button"
              disabled={previewing}
              onClick={() => void handlePreview()}
              type="button"
            >
              <span>{previewing ? 'Opening...' : 'Preview'}</span>
            </button>
          ) : null}
          <button
            aria-label="Copy code block"
            className={`code-copy-button ${copied ? 'copied' : ''}`}
            onClick={() => void handleCopy()}
            type="button"
          >
            {copied ? <Check size={15} /> : <Copy size={15} />}
            <span>{copied ? 'Copied' : 'Copy code'}</span>
          </button>
        </div>
      </div>
      <pre className="code-block-pre">
        <code className={className}>{code}</code>
      </pre>
    </div>
  );
}

/** Render one assistant message body as markdown with custom code block handling. */
function MarkdownMessage({ content }: { content: string }) {
  const components: Components = {
    pre({ children }) {
      return <>{children}</>;
    },

    code({ children, className, ...props }) {
      const value = String(children).replace(/\n$/, '');
      const languageMatch = /language-([\w-]+)/.exec(className ?? '');
      const language = languageMatch?.[1];
      const isBlock = Boolean(language) || value.includes('\n');

      if (!isBlock) {
        return (
          <code className={className} {...props}>
            {children}
          </code>
        );
      }

      return <CodeBlock className={className} code={value} language={language} />;
    },
  };

  return (
    <div className="message-markdown">
      <ReactMarkdown components={components} remarkPlugins={[remarkGfm]}>
        {content}
      </ReactMarkdown>
    </div>
  );
}

/** Render saved or streaming reasoning markdown content. */
function ReasoningMarkdown({ content, live = false }: { content: string; live?: boolean }) {
  return (
    <div className={`reasoning-summary ${live ? 'live' : ''}`}>
      <div className="reasoning-body">
        <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
      </div>
    </div>
  );
}

/** Props for the collapsible reasoning panel shown above assistant answers. */
interface ThinkingPanelProps {
  content: string;
  collapsed: boolean;
  onToggle: () => void;
  isStreaming?: boolean;
  hasAnswer?: boolean;
  live?: boolean;
}

/** Show live or persisted reasoning content with a collapsible header. */
function ThinkingPanel({
  content,
  collapsed,
  onToggle,
  isStreaming = false,
  hasAnswer = false,
  live = false,
}: ThinkingPanelProps) {
  const title = isStreaming ? (collapsed && hasAnswer ? 'Thinking complete' : 'Thinking') : 'Reasoning';
  const meta = isStreaming ? 'Streaming live' : 'Saved with this reply';

  return (
    <div className={`thinking-panel ${live ? 'live' : 'stored'}`}>
      <button className="thinking-header-button" onClick={onToggle} type="button">
        <div className="thinking-header-copy">
          <div className="message-role thinking-role">
            <span>{title}</span>
            {isStreaming && !collapsed ? <span className="thinking-pulse" aria-hidden="true" /> : null}
          </div>
          {!collapsed ? <div className="thinking-meta">{meta}</div> : null}
        </div>
        {collapsed ? <ChevronDown size={16} /> : <ChevronUp size={16} />}
      </button>

      {!collapsed ? <ReasoningMarkdown content={content} live={live} /> : null}
    </div>
  );
}

/** Display the placeholder assistant row shown while generation is pending. */
function GeneratingPanel() {
  return (
    <article className="message-row assistant streaming pending-row">
      <div className="message-avatar">
        <Bot size={18} />
      </div>
      <div className="message-bubble pending-bubble">
        <div className="message-role">MyGPT</div>
        <div className="pending-response">
          <span className="thinking-pulse" aria-hidden="true" />
          <span>Generating response...</span>
        </div>
      </div>
    </article>
  );
}

/** Render the chat transcript, live streaming state, and transcript affordances. */
export function ChatView({
  conversation,
  isStreaming,
  streamingAssistantText,
  streamingReasoningSummary,
  webEnabled,
}: ChatViewProps) {
  const threadRef = useRef<HTMLDivElement | null>(null);
  const autoScrollTimerRef = useRef<number | null>(null);
  const lastConversationIdRef = useRef<string | null>(null);
  const copyResetTimerRef = useRef<number | null>(null);
  const [showScrollToComposer, setShowScrollToComposer] = useState(false);
  const [thinkingCollapsed, setThinkingCollapsed] = useState(false);
  const [collapsedReasoningByMessage, setCollapsedReasoningByMessage] = useState<Record<string, boolean>>({});
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);

  useEffect(() => {
    const workspaceContainer = threadRef.current?.closest('.workspace-content');
    const pageContainer = document.scrollingElement;

    const scrollTargets = [workspaceContainer, pageContainer].filter(
      (element): element is HTMLElement => element instanceof HTMLElement,
    );

    if (scrollTargets.length === 0) {
      return;
    }

    /** Measure how far a scroll container is from its bottom edge. */
    function getDistanceFromBottom(container: HTMLElement) {
      return container.scrollHeight - container.clientHeight - container.scrollTop;
    }

    /** Pick the most relevant scroll container when multiple are available. */
    function getPreferredContainer() {
      const scrollableTargets = scrollTargets.filter((container) => container.scrollHeight - container.clientHeight > 4);

      if (scrollableTargets.length === 0) {
        return null;
      }

      return scrollableTargets.reduce((currentBest, candidate) =>
        candidate.scrollTop > currentBest.scrollTop ? candidate : currentBest,
      );
    }

    /** Toggle the floating scroll button based on the current scroll position. */
    function updateScrollState(event?: Event) {
      const source = event?.currentTarget;
      const container = source instanceof HTMLElement ? source : getPreferredContainer();

      if (!container) {
        setShowScrollToComposer(false);
        return;
      }

      const distanceFromBottom = getDistanceFromBottom(container);
      setShowScrollToComposer(distanceFromBottom > 160);
    }

    updateScrollState();
    scrollTargets.forEach((target) => target.addEventListener('scroll', updateScrollState, { passive: true }));
    window.addEventListener('scroll', updateScrollState, { passive: true });
    window.addEventListener('resize', updateScrollState);

    return () => {
      scrollTargets.forEach((target) => target.removeEventListener('scroll', updateScrollState));
      window.removeEventListener('scroll', updateScrollState);
      window.removeEventListener('resize', updateScrollState);
    };
  }, [conversation, streamingAssistantText, streamingReasoningSummary]);

  useEffect(() => {
    const conversationId = conversation?.conversation_id ?? null;

    if (!conversationId || conversationId === lastConversationIdRef.current) {
      return;
    }

    lastConversationIdRef.current = conversationId;

    const workspaceContainer = threadRef.current?.closest('.workspace-content');
    const pageContainer = document.scrollingElement;
    const scrollTargets = [workspaceContainer, pageContainer].filter(
      (element): element is HTMLElement => element instanceof HTMLElement,
    );

    requestAnimationFrame(() => {
      scrollTargets.forEach((target) => {
        target.scrollTo({ top: target.scrollHeight, behavior: 'auto' });
      });
      setShowScrollToComposer(false);
      setCollapsedReasoningByMessage({});
    });
  }, [conversation?.conversation_id]);

  useEffect(() => {
    return () => {
      if (autoScrollTimerRef.current) {
        window.clearTimeout(autoScrollTimerRef.current);
      }

      if (copyResetTimerRef.current) {
        window.clearTimeout(copyResetTimerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (streamingReasoningSummary && !streamingAssistantText) {
      setThinkingCollapsed(false);
    }
  }, [streamingAssistantText, streamingReasoningSummary]);

  useEffect(() => {
    if (streamingAssistantText) {
      setThinkingCollapsed(true);
    }
  }, [streamingAssistantText]);

  useEffect(() => {
    if ((!streamingReasoningSummary && !streamingAssistantText) || showScrollToComposer) {
      return;
    }

    const workspaceContainer = threadRef.current?.closest('.workspace-content');
    const pageContainer = document.scrollingElement;
    const scrollTargets = [workspaceContainer, pageContainer].filter(
      (element): element is HTMLElement => element instanceof HTMLElement,
    );

    requestAnimationFrame(() => {
      scrollTargets.forEach((target) => {
        target.scrollTo({ top: target.scrollHeight, behavior: 'auto' });
      });
    });
  }, [showScrollToComposer, streamingAssistantText, streamingReasoningSummary]);

  /** Jump the active scroll container to the composer area. */
  function scrollToComposer() {
    const workspaceContainer = threadRef.current?.closest('.workspace-content');
    const pageContainer = document.scrollingElement;
    const scrollTargets = [workspaceContainer, pageContainer].filter(
      (element): element is HTMLElement => element instanceof HTMLElement,
    );

    if (scrollTargets.length === 0) {
      return;
    }

    setShowScrollToComposer(false);
    scrollTargets.forEach((target) => {
      target.scrollTo({ top: target.scrollHeight, behavior: 'smooth' });
    });

    if (autoScrollTimerRef.current) {
      window.clearTimeout(autoScrollTimerRef.current);
    }

    autoScrollTimerRef.current = window.setTimeout(() => {
      autoScrollTimerRef.current = null;
      window.dispatchEvent(new Event('scroll'));
    }, 500);
  }

  /** Copy a message body to the clipboard and show temporary UI feedback. */
  async function copyMessage(messageId: string, content: string) {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedMessageId(messageId);

      if (copyResetTimerRef.current) {
        window.clearTimeout(copyResetTimerRef.current);
      }

      copyResetTimerRef.current = window.setTimeout(() => {
        copyResetTimerRef.current = null;
        setCopiedMessageId((current) => (current === messageId ? null : current));
      }, 1800);
    } catch {
      setCopiedMessageId(null);
    }
  }

  if (!conversation || conversation.messages.length === 0) {
    return (
      <div className="chat-thread" ref={threadRef}>
        <div className="empty-state minimal">
          <div className="empty-state-note">
            <Sparkles size={16} />
            <span>Start a new chat to begin a local conversation.</span>
          </div>
          <div className="empty-state-note secondary">
            <Globe2 size={16} />
            <span>{webEnabled ? 'Internet access is enabled for the next message.' : 'Internet access is off by default.'}</span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="chat-thread" ref={threadRef}>
      {conversation.messages.map((message) => (
        <article key={message.message_id} className={`message-row ${message.role}`}>
          <div className="message-avatar">{message.role === 'assistant' ? <Bot size={18} /> : <User size={18} />}</div>
          <div className="message-bubble">
            <div className="message-role">{message.role === 'assistant' ? 'MyGPT' : 'You'}</div>
            {message.reasoning_summary ? (
              <ThinkingPanel
                content={message.reasoning_summary}
                collapsed={collapsedReasoningByMessage[message.message_id] ?? true}
                onToggle={() =>
                  setCollapsedReasoningByMessage((current) => ({
                    ...current,
                    [message.message_id]: !(current[message.message_id] ?? true),
                  }))
                }
              />
            ) : null}
            {message.role === 'assistant' ? (
              <MarkdownMessage content={message.content} />
            ) : (
              <div className="message-content">{message.content}</div>
            )}
            {message.role === 'assistant' && message.content ? (
              <button
                aria-label="Copy generated message"
                className={`message-copy-button ${copiedMessageId === message.message_id ? 'copied' : ''}`}
                onClick={() => void copyMessage(message.message_id, message.content)}
                type="button"
              >
                {copiedMessageId === message.message_id ? <Check size={16} /> : <Copy size={16} />}
              </button>
            ) : null}
            {message.attachments.length > 0 ? (
              <div className="attachment-row">
                {message.attachments.map((attachment) => (
                  <div className="attachment-chip" key={attachment.attachment_id}>
                    <span>{attachment.filename}</span>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        </article>
      ))}

      {streamingReasoningSummary ? (
        <article className="message-row assistant streaming thinking-row">
          <div className="message-avatar">
            <Bot size={18} />
          </div>
          <div className="message-bubble thinking-bubble">
            <ThinkingPanel
              content={streamingReasoningSummary}
              collapsed={thinkingCollapsed}
              onToggle={() => setThinkingCollapsed((value) => !value)}
              isStreaming={isStreaming}
              hasAnswer={Boolean(streamingAssistantText)}
              live
            />
          </div>
        </article>
      ) : null}

      {isStreaming && !streamingReasoningSummary && !streamingAssistantText ? <GeneratingPanel /> : null}

      {streamingAssistantText ? (
        <article className="message-row assistant streaming">
          <div className="message-avatar">
            <Bot size={18} />
          </div>
          <div className="message-bubble">
            <div className="message-role">MyGPT</div>
            {streamingAssistantText ? <MarkdownMessage content={streamingAssistantText} /> : null}
            {streamingAssistantText ? (
              <button
                aria-label="Copy generated message"
                className={`message-copy-button ${copiedMessageId === 'streaming-assistant' ? 'copied' : ''}`}
                onClick={() => void copyMessage('streaming-assistant', streamingAssistantText)}
                type="button"
              >
                {copiedMessageId === 'streaming-assistant' ? <Check size={16} /> : <Copy size={16} />}
              </button>
            ) : null}
          </div>
        </article>
      ) : null}

      {showScrollToComposer ? (
        <button className="scroll-to-composer-button" onClick={scrollToComposer} type="button" aria-label="Scroll to latest messages">
          <ArrowDown size={18} />
        </button>
      ) : null}
    </div>
  );
}
