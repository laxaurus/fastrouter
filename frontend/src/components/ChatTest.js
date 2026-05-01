import React, { useState, useEffect, useRef } from 'react';
import Card from './Card';
import api from '../services/api';
import toast from 'react-hot-toast';

const ChatTest = () => {
  const [models, setModels] = useState([]);
  const [selectedModel, setSelectedModel] = useState('');
  const [apiKeys, setApiKeys] = useState([]);
  const [selectedKey, setSelectedKey] = useState('');
  const [message, setMessage] = useState('');
  const [chatHistory, setChatHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [loadingModels, setLoadingModels] = useState(true);
  const chatEndRef = useRef(null);

  useEffect(() => {
    fetchModels();
    fetchApiKeys();
  }, []);

  useEffect(() => {
    // Scroll to bottom of chat
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatHistory]);

  const fetchModels = async () => {
    try {
      const response = await api.get('/billing/models');
      setModels(response.data);
      if (response.data.length > 0) {
        setSelectedModel(response.data[0].id);
      }
    } catch (error) {
      toast.error('Failed to fetch models');
    } finally {
      setLoadingModels(false);
    }
  };

  const fetchApiKeys = async () => {
    try {
      const response = await api.get('/api-keys');
      const activeKeys = response.data.filter(k => k.is_active);
      setApiKeys(activeKeys);
      if (activeKeys.length > 0) {
        setSelectedKey(activeKeys[0].id);
      }
    } catch (error) {
      toast.error('Failed to fetch API keys');
    }
  };

  const handleSendMessage = async () => {
    if (!message.trim()) return;
    if (!selectedKey) {
      toast.error('Please create an API key first');
      return;
    }

    const userMessage = message.trim();
    setMessage('');
    setChatHistory(prev => [...prev, { role: 'user', content: userMessage }]);
    setLoading(true);

    try {
      // Get the full API key
      const keyResponse = await api.get('/api-keys');
      const keyData = keyResponse.data.find(k => k.id === selectedKey);

      if (!keyData) {
        toast.error('API key not found');
        setLoading(false);
        return;
      }

      // For chat test, we need the actual key value which is only shown once
      // We'll use a stored key from localStorage if available
      const storedKey = localStorage.getItem(`api_key_${selectedKey}`);

      if (!storedKey) {
        // If key is not stored, we can't test it - instruct user
        toast.error('API key value not available. Please copy the key when creating it.');
        setChatHistory(prev => [...prev, {
          role: 'assistant',
          content: '⚠️ To use the chat test, you need to provide an API key.\n\nPlease either:\n1. Copy your API key when creating it (shown only once)\n2. Or use the "Test with cURL" option below',
          isError: true
        }]);
        setLoading(false);
        return;
      }

      const response = await fetch(`${process.env.REACT_APP_API_URL || 'http://localhost:8000'}/v1/chat/completions`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${storedKey}`
        },
        body: JSON.stringify({
          model: selectedModel,
          messages: [
            ...chatHistory.map(h => ({ role: h.role, content: h.content })),
            { role: 'user', content: userMessage }
          ],
          temperature: 0.7,
          max_tokens: 1000
        })
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || `HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      const assistantMessage = data.choices[0]?.message?.content || 'No response';

      setChatHistory(prev => [...prev, { role: 'assistant', content: assistantMessage }]);
    } catch (error) {
      console.error('Chat error:', error);
      toast.error(error.message || 'Failed to send message');
      setChatHistory(prev => [...prev, {
        role: 'assistant',
        content: `⚠️ Error: ${error.message || 'Failed to get response'}`,
        isError: true
      }]);
    } finally {
      setLoading(false);
    }
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const clearChat = () => {
    setChatHistory([]);
  };

  const getCurlCommand = () => {
    const apiUrl = process.env.REACT_APP_API_URL || 'http://localhost:8000';
    return `curl ${apiUrl}/v1/chat/completions \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer YOUR_API_KEY" \\
  -d '{
    "model": "${selectedModel}",
    "messages": [{"role": "user", "content": "${message || 'Hello!'}"}]
  }'`;
  };

  if (loadingModels) {
    return (
      <Card>
        <div className="flex items-center justify-center h-32">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-600"></div>
        </div>
      </Card>
    );
  }

  return (
    <Card className="h-full">
      <div className="flex justify-between items-center mb-4">
        <h2 className="text-xl font-semibold text-gray-800">🧪 Quick Chat Test</h2>
        <div className="flex gap-2">
          <button
            onClick={clearChat}
            className="px-3 py-1 text-sm text-gray-600 hover:text-gray-800 hover:bg-gray-100 rounded"
            disabled={chatHistory.length === 0}
          >
            Clear
          </button>
        </div>
      </div>

      {/* Model Selector */}
      <div className="mb-4">
        <label className="block text-sm font-medium text-gray-700 mb-2">
          Model
        </label>
        <select
          value={selectedModel}
          onChange={(e) => setSelectedModel(e.target.value)}
          className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500"
        >
          {models.map((model) => (
            <option key={model.id} value={model.id}>
              {model.name} ({model.provider})
            </option>
          ))}
        </select>
      </div>

      {/* Chat Display */}
      <div className="bg-gray-50 rounded-lg p-4 h-64 overflow-y-auto mb-4 space-y-3">
        {chatHistory.length === 0 ? (
          <div className="text-center text-gray-400 py-8">
            <p>Start a conversation to test the model</p>
            <p className="text-sm mt-2">Select a model and type your message below</p>
          </div>
        ) : (
          chatHistory.map((msg, idx) => (
            <div
              key={idx}
              className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-[80%] rounded-lg px-4 py-2 ${
                  msg.role === 'user'
                    ? 'bg-blue-600 text-white'
                    : msg.isError
                    ? 'bg-red-100 text-red-800'
                    : 'bg-white border border-gray-200 text-gray-800'
                }`}
              >
                <p className="text-xs opacity-75 mb-1">
                  {msg.role === 'user' ? 'You' : 'Assistant'}
                </p>
                <p className="text-sm whitespace-pre-wrap">{msg.content}</p>
              </div>
            </div>
          ))
        )}
        <div ref={chatEndRef} />
      </div>

      {/* Input Area */}
      <div className="flex gap-2">
        <textarea
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Type your message... (Press Enter to send, Shift+Enter for new line)"
          className="flex-1 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-blue-500 resize-none"
          rows={2}
          disabled={loading}
        />
        <button
          onClick={handleSendMessage}
          disabled={loading || !message.trim()}
          className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-gray-300 disabled:cursor-not-allowed flex items-center"
        >
          {loading ? (
            <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-white"></div>
          ) : (
            <span>Send</span>
          )}
        </button>
      </div>

      {/* API Key Notice */}
      {apiKeys.length === 0 && (
        <div className="mt-4 p-3 bg-yellow-50 border border-yellow-200 rounded-lg">
          <p className="text-sm text-yellow-800">
            ⚠️ You need to <a href="/api-keys" className="underline font-medium">create an API key</a> first to use the chat test.
          </p>
        </div>
      )}

      {/* cURL Example */}
      <div className="mt-4">
        <p className="text-sm font-medium text-gray-700 mb-2">Or test with cURL:</p>
        <div className="bg-gray-800 rounded-lg p-3 overflow-x-auto">
          <code className="text-xs text-green-400 whitespace-pre">
            {getCurlCommand()}
          </code>
        </div>
      </div>
    </Card>
  );
};

export default ChatTest;
