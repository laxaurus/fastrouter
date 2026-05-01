import React, { useEffect, useState } from 'react';
import Card from '../components/Card';
import ChatTest from '../components/ChatTest';
import api from '../services/api';
import toast from 'react-hot-toast';

const Dashboard = () => {
  const [stats, setStats] = useState({
    totalKeys: 0,
    activeKeys: 0,
    totalRequests: 0,
    estimatedCost: 0,
  });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchDashboardData();
  }, []);

  const fetchDashboardData = async () => {
    try {
      const [keysRes, usageRes] = await Promise.all([
        api.get('/api-keys'),
        api.get('/usage?days=30'),
      ]);

      const keys = keysRes.data;
      const usage = usageRes.data;

      setStats({
        totalKeys: keys.length,
        activeKeys: keys.filter(k => k.is_active).length,
        totalRequests: usage.total_requests,
        estimatedCost: usage.estimated_cost_usd,
      });
    } catch (error) {
      console.error('Failed to fetch dashboard data:', error);
      toast.error('Failed to load dashboard data');
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-blue-600"></div>
      </div>
    );
  }

  return (
    <div>
      <h1 className="text-3xl font-bold text-gray-800 mb-8">Dashboard</h1>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        <Card>
          <div className="flex items-center">
            <div className="p-3 rounded-full bg-blue-100 text-blue-600">
              <span className="text-2xl">🔑</span>
            </div>
            <div className="ml-4">
              <p className="text-sm font-medium text-gray-600">Total API Keys</p>
              <p className="text-2xl font-bold text-gray-800">{stats.totalKeys}</p>
            </div>
          </div>
        </Card>

        <Card>
          <div className="flex items-center">
            <div className="p-3 rounded-full bg-green-100 text-green-600">
              <span className="text-2xl">✅</span>
            </div>
            <div className="ml-4">
              <p className="text-sm font-medium text-gray-600">Active Keys</p>
              <p className="text-2xl font-bold text-gray-800">{stats.activeKeys}</p>
            </div>
          </div>
        </Card>

        <Card>
          <div className="flex items-center">
            <div className="p-3 rounded-full bg-purple-100 text-purple-600">
              <span className="text-2xl">📊</span>
            </div>
            <div className="ml-4">
              <p className="text-sm font-medium text-gray-600">Requests (30 days)</p>
              <p className="text-2xl font-bold text-gray-800">{stats.totalRequests.toLocaleString()}</p>
            </div>
          </div>
        </Card>

        <Card>
          <div className="flex items-center">
            <div className="p-3 rounded-full bg-yellow-100 text-yellow-600">
              <span className="text-2xl">💰</span>
            </div>
            <div className="ml-4">
              <p className="text-sm font-medium text-gray-600">Est. Cost (30 days)</p>
              <p className="text-2xl font-bold text-gray-800">${stats.estimatedCost.toFixed(2)}</p>
            </div>
          </div>
        </Card>
      </div>

      <div className="mt-8 grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChatTest />

        <Card>
          <h2 className="text-xl font-semibold text-gray-800 mb-4">Quick Start</h2>
          <div className="space-y-4">
            <div className="bg-gray-50 p-4 rounded-lg">
              <p className="text-sm font-medium text-gray-700 mb-2">1. Create an API Key</p>
              <p className="text-sm text-gray-600">Go to the API Keys page to generate a new key for your applications.</p>
            </div>
            <div className="bg-gray-50 p-4 rounded-lg">
              <p className="text-sm font-medium text-gray-700 mb-2">2. Configure Your Application</p>
              <p className="text-sm text-gray-600">Point your OpenAI-compatible client to:</p>
              <code className="block mt-2 p-2 bg-gray-800 text-green-400 rounded text-sm">
                {process.env.REACT_APP_API_URL || 'http://localhost:8000'}/v1
              </code>
            </div>
            <div className="bg-gray-50 p-4 rounded-lg">
              <p className="text-sm font-medium text-gray-700 mb-2">3. Start Making Requests</p>
              <p className="text-sm text-gray-600">Use your API key to send requests to any supported model.</p>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
};

export default Dashboard;
