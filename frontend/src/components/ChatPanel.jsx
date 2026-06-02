import { useEffect, useRef, useState } from 'react';
import { Input, Button } from 'antd';
import { SendOutlined, ReloadOutlined, RobotOutlined } from '@ant-design/icons';
import MessageBubble from './MessageBubble';
import { useChat } from '../hooks/useChat';

const { TextArea } = Input;

function TypingIndicator() {
  return (
    <div className="typing-indicator">
      <div className="typing-avatar">
        <RobotOutlined />
      </div>
      <div className="typing-bubble">
        <span className="typing-dot" />
        <span className="typing-dot" />
        <span className="typing-dot" />
      </div>
    </div>
  );
}

export default function ChatPanel() {
  const { messages, isLoading, sendMessage, reset } = useChat();
  const [inputValue, setInputValue] = useState('');
  const messagesEndRef = useRef(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSend = () => {
    const text = inputValue.trim();
    if (!text) return;
    sendMessage(text);
    setInputValue('');
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const capsules = [
    '查询套餐', '话费账单', '故障诊断',
    '携号转网', '缴费', '套餐推荐',
  ];

  const handleCapsuleClick = (text) => {
    sendMessage(text);
    setInputValue('');
  };

  return (
    <div className="chat-panel">
      <div className="chat-header">
        <div className="chat-header-left">
          <div className="chat-header-icon">
            <RobotOutlined />
          </div>
          <div>
            <div className="chat-header-title">电信CRM智能助手</div>
            <div className="chat-header-subtitle">在线 · 7×24小时服务</div>
          </div>
        </div>
        <Button
          icon={<ReloadOutlined />}
          onClick={reset}
          disabled={isLoading}
          size="small"
        >
          重置
        </Button>
      </div>

      <div className="message-list">
        {messages.length === 0 && (
          <div className="empty-hint">
            <div className="empty-hint-icon">
              <RobotOutlined />
            </div>
            <h3>有什么可以帮您？</h3>
            <p>我是电信CRM智能助手，可以查询套餐、话费、办理业务、诊断故障等。</p>
            <div className="empty-hint-capsules">
              {capsules.map((c) => (
                <span key={c} className="empty-hint-capsule" onClick={() => handleCapsuleClick(c)}>
                  {c}
                </span>
              ))}
            </div>
          </div>
        )}
        {messages.map((msg, i) => (
          <MessageBubble key={i} msg={msg} />
        ))}
        {isLoading && <TypingIndicator />}
        <div ref={messagesEndRef} />
      </div>

      <div className="input-area">
        <TextArea
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          placeholder="请输入您的问题，Enter 发送，Shift+Enter 换行..."
          autoSize={{ minRows: 1, maxRows: 4 }}
          onKeyDown={handleKeyDown}
          disabled={isLoading}
        />
        <Button
          type="primary"
          icon={<SendOutlined />}
          onClick={handleSend}
          loading={isLoading}
        >
          发送
        </Button>
      </div>
    </div>
  );
}
