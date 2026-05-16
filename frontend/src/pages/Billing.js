import React, { useEffect, useState } from 'react';
import Card from '../components/Card';
import api from '../services/api';
import toast from 'react-hot-toast';

const PROVIDERS = [
  { value: 'stripe', label: 'Stripe', icon: '💳' },
  { value: 'coinbase', label: 'Coinbase Commerce', icon: '₿' },
  { value: 'paypal', label: 'PayPal', icon: '🅿️' },
  { value: 'local', label: 'Manual / Bank Transfer', icon: '🏦' },
];

const Billing = () => {
  const [activeSubscription, setActiveSubscription] = useState(null);
  const [invoices, setInvoices] = useState([]);
  const [paymentMethods, setPaymentMethods] = useState([]);
  const [loading, setLoading] = useState(true);
  const [provider, setProvider] = useState('stripe');
  const [localInstructions, setLocalInstructions] = useState(null);

  useEffect(() => {
    fetchBillingData();
  }, []);

  const fetchBillingData = async () => {
    try {
      const [subRes, invRes, pmRes] = await Promise.all([
        api.get('/billing/subscriptions').catch(() => ({ data: null })),
        api.get('/billing/invoices').catch(() => ({ data: [] })),
        api.get('/billing/payment-methods').catch(() => ({ data: [] })),
      ]);
      setActiveSubscription(subRes.data);
      setInvoices(invRes.data || []);
      setPaymentMethods(pmRes.data || []);
    } catch (error) {
      toast.error('Failed to fetch billing data');
    } finally {
      setLoading(false);
    }
  };

  const handleCreateCheckout = async (priceId = 'default') => {
    try {
      const response = await api.post('/billing/create-checkout-session', {
        provider,
        price_id: priceId,
        success_url: `${window.location.origin}/#/billing?success=true`,
        cancel_url: `${window.location.origin}/#/billing?canceled=true`,
      });
      if (response.data.url) {
        window.location.href = response.data.url;
      } else if (response.data.instructions) {
        setLocalInstructions(response.data.instructions);
      }
    } catch (error) {
      toast.error(error.response?.data?.detail || 'Failed to create checkout session');
    }
  };

  const handleCancelSubscription = async (subId) => {
    if (!window.confirm('Are you sure you want to cancel this subscription?')) return;
    try {
      await api.post(`/billing/subscriptions/${subId}/cancel`);
      toast.success('Subscription cancelled');
      fetchBillingData();
    } catch (error) {
      toast.error('Failed to cancel subscription');
    }
  };

  const getStatusBadge = (status) => {
    const colors = {
      active: 'bg-green-100 text-green-800',
      trialing: 'bg-blue-100 text-blue-800',
      past_due: 'bg-yellow-100 text-yellow-800',
      canceled: 'bg-red-100 text-red-800',
      unpaid: 'bg-gray-100 text-gray-800',
      paid: 'bg-green-100 text-green-800',
      open: 'bg-yellow-100 text-yellow-800',
      succeeded: 'bg-green-100 text-green-800',
      pending: 'bg-blue-100 text-blue-800',
      failed: 'bg-red-100 text-red-800',
    };
    return (
      <span className={`px-2 py-1 rounded-full text-xs font-medium ${colors[status] || 'bg-gray-100 text-gray-800'}`}>
        {status}
      </span>
    );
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
      <h1 className="text-3xl font-bold text-gray-800 mb-8">Billing</h1>

      {/* Active Subscription */}
      <Card className="mb-6">
        <h2 className="text-xl font-semibold text-gray-800 mb-4">Subscription</h2>
        {activeSubscription ? (
          <div>
            <div className="flex items-center justify-between mb-4">
              <div>
                <p className="text-lg font-medium text-gray-800">
                  {activeSubscription.provider?.toUpperCase() || 'Unknown'} Plan
                </p>
                <p className="text-sm text-gray-500">
                  Started {new Date(activeSubscription.created_at).toLocaleDateString()}
                  {activeSubscription.current_period_end && (
                    <> &middot; Renews {new Date(activeSubscription.current_period_end).toLocaleDateString()}</>
                  )}
                </p>
              </div>
              {getStatusBadge(activeSubscription.status)}
            </div>
            <button
              onClick={() => handleCancelSubscription(activeSubscription.id)}
              className="text-sm text-red-600 hover:text-red-800"
            >
              Cancel subscription
            </button>
          </div>
        ) : (
          <div>
            <p className="text-gray-500 mb-4">No active subscription</p>
            <div className="flex items-center gap-4">
              <select
                value={provider}
                onChange={(e) => setProvider(e.target.value)}
                className="px-4 py-2 border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                {PROVIDERS.map((p) => (
                  <option key={p.value} value={p.value}>
                    {p.icon} {p.label}
                  </option>
                ))}
              </select>
              <button
                onClick={() => handleCreateCheckout()}
                className="px-6 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 transition-colors"
              >
                Subscribe
              </button>
            </div>
          </div>
        )}
      </Card>

      {/* Local Payment Instructions */}
      {localInstructions && (
        <Card className="mb-6 border-2 border-blue-200">
          <h2 className="text-xl font-semibold text-gray-800 mb-4">Payment Instructions</h2>
          <div className="bg-blue-50 p-4 rounded-lg">
            <p className="text-sm text-gray-700 whitespace-pre-line">{localInstructions}</p>
          </div>
          <p className="text-xs text-gray-500 mt-2">
            After making the transfer, please contact support with your transaction ID.
          </p>
        </Card>
      )}

      {/* Payment Methods */}
      <Card className="mb-6">
        <h2 className="text-xl font-semibold text-gray-800 mb-4">Payment Methods</h2>
        {paymentMethods.length > 0 ? (
          <div className="space-y-3">
            {paymentMethods.map((pm) => (
              <div key={pm.id} className="flex items-center justify-between p-3 border rounded-lg">
                <div>
                  <p className="font-medium text-gray-800">
                    {pm.provider?.toUpperCase()} - {pm.type || pm.provider}
                  </p>
                  <p className="text-sm text-gray-500">
                    {pm.last4 ? `**** ${pm.last4}` : ''}
                    {pm.expiry ? ` (Exp: ${pm.expiry})` : ''}
                  </p>
                </div>
                {getStatusBadge(pm.status || 'active')}
              </div>
            ))}
          </div>
        ) : (
          <p className="text-gray-500">No payment methods saved</p>
        )}
      </Card>

      {/* Invoice History */}
      <Card>
        <h2 className="text-xl font-semibold text-gray-800 mb-4">Invoice History</h2>
        {invoices.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-gray-500">
                  <th className="pb-3 pr-4">Month</th>
                  <th className="pb-3 pr-4">Amount</th>
                  <th className="pb-3 pr-4">Paid</th>
                  <th className="pb-3 pr-4">Status</th>
                  <th className="pb-3 pr-4">Due Date</th>
                </tr>
              </thead>
              <tbody>
                {invoices.map((inv) => (
                  <tr key={inv.id} className="border-b last:border-0">
                    <td className="py-3 pr-4 text-gray-800">{inv.month}</td>
                    <td className="py-3 pr-4 text-gray-800">${inv.amount_due?.toFixed(2)}</td>
                    <td className="py-3 pr-4 text-gray-800">${inv.amount_paid?.toFixed(2)}</td>
                    <td className="py-3 pr-4">{getStatusBadge(inv.status)}</td>
                    <td className="py-3 pr-4 text-gray-500">
                      {inv.due_date ? new Date(inv.due_date).toLocaleDateString() : '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-gray-500">No invoices yet</p>
        )}
      </Card>
    </div>
  );
};

export default Billing;
