import React, { useEffect, useState } from 'react';
import Card from '../components/Card';
import api from '../services/api';
import toast from 'react-hot-toast';

const Models = () => {
  const [models, setModels] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchModels();
  }, []);

  const fetchModels = async () => {
    try {
      const response = await api.get('/billing/models');
      setModels(response.data);
    } catch (error) {
      toast.error('Failed to fetch models');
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
      <h1 className="text-3xl font-bold text-gray-800 mb-8">Available Models</h1>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {models.map((model) => (
          <Card key={model.id} className="hover:shadow-lg transition-shadow">
            <div className="flex justify-between items-start mb-4">
              <div>
                <h3 className="text-lg font-semibold text-gray-800">{model.name}</h3>
                <p className="text-sm text-gray-500">{model.description}</p>
              </div>
              <span
                className={`px-3 py-1 rounded-full text-xs font-medium ${
                  model.provider === 'ollama'
                    ? 'bg-green-100 text-green-800'
                    : 'bg-blue-100 text-blue-800'
                }`}
              >
                {model.provider}
              </span>
            </div>

            <div className="bg-gray-50 rounded-lg p-4">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <p className="text-xs text-gray-500 uppercase">Input Price</p>
                  <p className="text-lg font-semibold text-gray-800">
                    {model.input_price_per_1k === 0
                      ? 'Free'
                      : `$${model.input_price_per_1k.toFixed(4)}`}
                    <span className="text-sm font-normal text-gray-500">/1K tokens</span>
                  </p>
                </div>
                <div>
                  <p className="text-xs text-gray-500 uppercase">Output Price</p>
                  <p className="text-lg font-semibold text-gray-800">
                    {model.output_price_per_1k === 0
                      ? 'Free'
                      : `$${model.output_price_per_1k.toFixed(4)}`}
                    <span className="text-sm font-normal text-gray-500">/1K tokens</span>
                  </p>
                </div>
              </div>
            </div>

            <div className="mt-4">
              <code className="block bg-gray-800 text-green-400 px-3 py-2 rounded text-sm">
                model: "{model.id}"
              </code>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
};

export default Models;
