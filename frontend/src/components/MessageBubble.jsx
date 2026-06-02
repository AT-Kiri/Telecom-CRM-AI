import { useState, useCallback } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Button, Tooltip } from 'antd';
import { CopyOutlined, UserOutlined, RobotOutlined, CheckOutlined } from '@ant-design/icons';
import RouteBadge from './RouteBadge';

function CopyButton({ text }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = useCallback(() => {
    navigator.clipboard.writeText(text).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  }, [text]);

  return (
    <Tooltip title={copied ? '已复制' : '复制'}>
      <Button
        type="text"
        size="small"
        icon={copied ? <CheckOutlined style={{ color: '#52c41a' }} /> : <CopyOutlined />}
        onClick={handleCopy}
      />
    </Tooltip>
  );
}

function CodeBlock({ language, children }) {
  const codeText = String(children).replace(/\n$/, '');

  return (
    <pre data-language={language || ''}>
      <code>{codeText}</code>
      <div style={{ position: 'absolute', top: 8, right: 8 }}>
        <CopyButton text={codeText} />
      </div>
    </pre>
  );
}

export default function MessageBubble({ msg }) {
  const isUser = msg.role === 'user';

  return (
    <div className="message-row">
      <div className="message-avatar">
        {isUser ? <UserOutlined /> : <RobotOutlined />}
      </div>

      <div className="message-bubble-wrapper">
        {!isUser && <RouteBadge route={msg.route} />}
        <div className="message-bubble">
          {isUser ? (
            <div style={{ lineHeight: 1.6, whiteSpace: 'pre-wrap', fontSize: 14 }}>{msg.content}</div>
          ) : msg.content ? (
            <div className="markdown-content">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  a: ({ href, children }) => (
                    <a href={href} target="_blank" rel="noopener noreferrer">
                      {children}
                    </a>
                  ),
                  code({ node, className, children, ...props }) {
                    const match = /language-(\w+)/.exec(className || '');
                    const language = match ? match[1] : '';
                    const text = String(children).replace(/\n$/, '');
                    if (text.includes('\n') || language) {
                      return <CodeBlock language={language}>{text}</CodeBlock>;
                    }
                    return (
                      <code className={className} {...props}>
                        {children}
                      </code>
                    );
                  },
                  pre: ({ children }) => <>{children}</>,
                }}
              >
                {msg.content}
              </ReactMarkdown>
            </div>
          ) : null}
        </div>

        {!isUser && msg.content && (
          <div className="message-actions">
            <CopyButton text={msg.content} />
          </div>
        )}
      </div>
    </div>
  );
}
