import React, { useEffect, useState } from 'react';
import Card from '../components/Card';
import api from '../services/api';
import toast from 'react-hot-toast';
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  Title,
  Tooltip,
  Legend,
} from 'chart.js';
import { Bar } from 'react-chartjs-2';

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend);

const Usage = () => {
  const [usage, setUsage] = useState(null);
  const [loading, setLoading] = useState(true);
  const [days, setDays] = useState(30);

  useEffect(() => {
    fetchUsage();
  }, [days]);

  const fetchUsage = async () => {
    try {
      const response = await api.get(`/usage?days=${days}`);
      setUsage(response.data);
    } catch (error) {
      toast.error('Failed to fetch usage data');
    } finally {
      setLoading(false);
    }
  };

  const chartData = {
    labels: usage?.daily_usage?.map(d => d.date) || [],
    datasets: [
      {
        label: 'Requests',
        data: usage?.daily_usage?.map(d => d.requests) || [],
        backgroundColor: 'rgba(59, 130, 246, 0.5)',
        borderColor: 'rgb(59, 130, 246)',
        borderWidth: 1,
      },
    ],
  };

  const chartOptions = {
    responsive: true,
    plugins: {
      legend: {
        position: 'top',
      },
      title: {
        display: true,
        text: 'Daily Usage',
      },
    },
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
      <div className="flex justify-between items-center mb-8">
        <h1 className="text-3xl font-bold text-gray-800">Usage</h1>
        <select
          value={days}
          onChange={(e) => setDays(parseInt(e.target.value))}
          className="px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
        >
          <option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option>
          <option value={90}>Last 90 days</option>
        </select>
      </div>

      {usage && (
        <>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
            <Card>
              <p className="text-sm font-medium text-gray-600">Total Requests</p>
              <p className="text-3xl font-bold text-gray-800">{usage.total_requests.toLocaleString()}</p>
            </Card>

            <Card>
              <p className="text-sm font-medium text-gray-600">Total Tokens</p>
              <p className="text-3xl font-bold text-gray-800">{usage.total_tokens.toLocaleString()}</p>
            </Card>

            <Card>
              <p className="text-sm font-medium text-gray-600">Estimated Cost</p>
              <p className="text-3xl font-bold text-gray-800">${usage.estimated_cost_usd.toFixed(2)}</p>
            </Card>
          </div>

          {usage.daily_usage?.length > 0 && (
            <Card className="mb-8">
              <Bar data={chartData} options={chartOptions} />
            </Card>
          )}

          {Object.keys(usage.requests_by_model || {}).length > 0 && (
            <Card>
              <h2 className="text-xl font-semibold text-gray-800 mb-4">Usage by Model</h2>
              <div className="space-y-3">
                {Object.entries(usage.requests_by_model).map(([model, count]) => (
                  <div key={model} className="flex items-center justify-between">
                    <span className="text-gray-700">{model}</span>
                    <div className="flex items-center gap-4">
                      <div className="w-48 bg-gray-200 rounded-full h-2">
                        <div
                          className="bg-blue-600 h-2 rounded-full"
                          style={{
                            width: `${(count / usage.total_requests) * 100}%`,
                          }}
                        />
                      </div>
                      <span className="text-gray-600 w-16 text-right">{count}</span>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          )}
        </>
      )}
    </div>
  );
};

export default Usage;
