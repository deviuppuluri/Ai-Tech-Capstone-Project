// Task 2: Inbox Agent - Main Dashboard Page
'use client';

import { useState, useEffect } from 'react';
import { Mail, AlertTriangle, CheckCircle, XCircle, Loader2, Brain, Zap } from 'lucide-react';

interface Draft {
  id: string;
  summary: string;
  suggestedReply: string;
  evidence: Array<{ title: string; url: string; relevance: number }>;
  riskLevel: string;
  requiresApproval: boolean;
  confidence: number;
  status: string;
  generatedAt: string;
  email: {
    id: string;
    fromEmail: string;
    fromName: string | null;
    subject: string;
    bodyText: string;
    receivedAt: string;
    category: string;
    riskLevel: string;
  };
}

interface AutonomyStatus {
  category: string;
  consecutiveApprovals: number;
  isAutonomous: boolean;
  enabledAt: string | null;
  disabledAt: string | null;
  disableReason: string | null;
}

export default function Dashboard() {
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [autonomy, setAutonomy] = useState<AutonomyStatus[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedDraft, setSelectedDraft] = useState<Draft | null>(null);
  const [editMode, setEditMode] = useState(false);
  const [editedReply, setEditedReply] = useState('');

  useEffect(() => {
    fetchData();
  }, []);

  const fetchData = async () => {
    try {
      const [draftsRes, autonomyRes] = await Promise.all([
        fetch('/api/emails?status=pending'),
        fetch('/api/autonomy'),
      ]);
      const draftsData = await draftsRes.json();
      const autonomyData = await autonomyRes.json();
      setDrafts(draftsData);
      setAutonomy(autonomyData);
    } catch (error) {
      console.error('Failed to fetch data:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleApprove = async (draftId: string, finalReply?: string) => {
    try {
      await fetch(`/api/drafts/${draftId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action: 'approve',
          reviewerId: 'reviewer-1',
          finalReply,
        }),
      });
      fetchData();
      setSelectedDraft(null);
      setEditMode(false);
    } catch (error) {
      console.error('Failed to approve:', error);
    }
  };

  const handleReject = async (draftId: string) => {
    try {
      await fetch(`/api/drafts/${draftId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action: 'reject',
          reviewerId: 'reviewer-1',
          notes: 'Rejected by reviewer',
        }),
      });
      fetchData();
      setSelectedDraft(null);
    } catch (error) {
      console.error('Failed to reject:', error);
    }
  };

  const handleExpert = async (draftId: string) => {
    try {
      await fetch(`/api/drafts/${draftId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          action: 'expert',
          reviewerId: 'reviewer-1',
          notes: 'Escalated to expert',
        }),
      });
      fetchData();
      setSelectedDraft(null);
    } catch (error) {
      console.error('Failed to escalate:', error);
    }
  };

  const getCategoryBadge = (category: string) => {
    const badges: Record<string, string> = {
      HOW_TO: 'badge-blue',
      TROUBLESHOOTING: 'badge-yellow',
      PROJECT_REQUEST: 'badge-green',
      REFUND_CANCELLATION: 'badge-red',
      COMPLAINT: 'badge-red',
      QUOTE_REQUEST: 'badge-yellow',
      FOLLOW_UP: 'badge-gray',
      OTHER: 'badge-gray',
    };
    return badges[category] || 'badge-gray';
  };

  const getRiskBadge = (risk: string) => {
    const badges: Record<string, string> = {
      LOW: 'badge-green',
      MEDIUM: 'badge-yellow',
      HIGH: 'badge-red',
      CRITICAL: 'badge-red',
    };
    return badges[risk] || 'badge-gray';
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-screen">
        <Loader2 className="h-8 w-8 animate-spin text-blue-600" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-white border-b border-gray-200 sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="flex items-center justify-between h-16">
            <div className="flex items-center gap-3">
              <Brain className="h-8 w-8 text-blue-600" />
              <h1 className="text-xl font-bold text-gray-900">Inbox Agent</h1>
              <span className="badge-blue">AI Tech Consultant</span>
            </div>
            <div className="flex items-center gap-4">
              <div className="flex items-center gap-2 text-sm text-gray-600">
                <Zap className="h-4 w-4" />
                <span>{autonomy.filter(a => a.isAutonomous).length} categories autonomous</span>
              </div>
            </div>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-6">
        {/* Stats Row */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-6">
          <div className="card">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-blue-100 rounded-lg">
                <Mail className="h-6 w-6 text-blue-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Pending Review</p>
                <p className="text-2xl font-bold text-gray-900">{drafts.length}</p>
              </div>
            </div>
          </div>
          <div className="card">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-green-100 rounded-lg">
                <CheckCircle className="h-6 w-6 text-green-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Ready to Send</p>
                <p className="text-2xl font-bold text-gray-900">
                  {drafts.filter(d => !d.requiresApproval && d.confidence > 0.9).length}
                </p>
              </div>
            </div>
          </div>
          <div className="card">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-yellow-100 rounded-lg">
                <AlertTriangle className="h-6 w-6 text-yellow-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">High Risk</p>
                <p className="text-2xl font-bold text-gray-900">
                  {drafts.filter(d => ['HIGH', 'CRITICAL'].includes(d.riskLevel)).length}
                </p>
              </div>
            </div>
          </div>
          <div className="card">
            <div className="flex items-center gap-4">
              <div className="p-3 bg-purple-100 rounded-lg">
                <Zap className="h-6 w-6 text-purple-600" />
              </div>
              <div>
                <p className="text-sm text-gray-600">Autonomous Categories</p>
                <p className="text-2xl font-bold text-gray-900">
                  {autonomy.filter(a => a.isAutonomous).length}
                </p>
              </div>
            </div>
          </div>
        </div>

        {/* Drafts List & Detail */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Drafts List */}
          <div className="lg:col-span-1">
            <div className="card">
              <h2 className="text-lg font-semibold text-gray-900 mb-4">Pending Drafts</h2>
              {drafts.length === 0 ? (
                <div className="text-center py-8 text-gray-500">
                  <Mail className="h-12 w-12 mx-auto mb-2 opacity-50" />
                  <p>No pending drafts</p>
                </div>
              ) : (
                <div className="space-y-2 max-h-[600px] overflow-y-auto">
                  {drafts.map(draft => (
                    <button
                      key={draft.id}
                      onClick={() => {
                        setSelectedDraft(draft);
                        setEditedReply(draft.suggestedReply);
                        setEditMode(false);
                      }}
                      className={`w-full text-left p-4 rounded-lg border transition-colors ${
                        selectedDraft?.id === draft.id
                          ? 'bg-blue-50 border-blue-200'
                          : 'bg-white border-gray-200 hover:bg-gray-50'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-2 mb-1">
                            <span className={getCategoryBadge(draft.email.category)}>
                              {draft.email.category.replace('_', ' ')}
                            </span>
                            <span className={getRiskBadge(draft.riskLevel)}>
                              {draft.riskLevel}
                            </span>
                          </div>
                          <p className="font-medium text-gray-900 truncate">
                            {draft.email.subject}
                          </p>
                          <p className="text-sm text-gray-500 truncate">
                            {draft.email.fromName || draft.email.fromEmail}
                          </p>
                          <p className="text-xs text-gray-400 mt-1">
                            {new Date(draft.email.receivedAt).toLocaleString()}
                          </p>
                        </div>
                        <div className="flex items-center gap-1" title={draft.requiresApproval ? "Requires approval" : "Auto-send eligible"}>
                          {draft.requiresApproval ? (
                            <AlertTriangle className="h-4 w-4 text-yellow-500" />
                          ) : (
                            <CheckCircle className="h-4 w-4 text-green-500" />
                          )}
                          <span className="text-xs text-gray-500">
                            {(draft.confidence * 100).toFixed(0)}%
                          </span>
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          {/* Draft Detail */}
          <div className="lg:col-span-2">
            {selectedDraft ? (
              <div className="card space-y-6">
                {/* Email Context */}
                <div className="border-b border-gray-200 pb-6">
                  <div className="flex items-start justify-between gap-4 mb-4">
                    <div>
                      <h3 className="text-lg font-semibold text-gray-900">
                        {selectedDraft.email.subject}
                      </h3>
                      <p className="text-sm text-gray-500">
                        From: {selectedDraft.email.fromName || selectedDraft.email.fromEmail}
                        <span className="mx-2">•</span>
                        {new Date(selectedDraft.email.receivedAt).toLocaleString()}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={getCategoryBadge(selectedDraft.email.category)}>
                        {selectedDraft.email.category.replace('_', ' ')}
                      </span>
                      <span className={getRiskBadge(selectedDraft.riskLevel)}>
                        {selectedDraft.riskLevel}
                      </span>
                    </div>
                  </div>
                  <div className="bg-gray-50 rounded-lg p-4 max-h-64 overflow-y-auto">
                    <p className="text-gray-700 whitespace-pre-wrap text-sm">
                      {selectedDraft.email.bodyText}
                    </p>
                  </div>
                </div>

                {/* Knowledge Brain Evidence */}
                {selectedDraft.evidence.length > 0 && (
                  <div className="border-b border-gray-200 pb-6">
                    <h4 className="font-medium text-gray-900 mb-3 flex items-center gap-2">
                      <Brain className="h-5 w-5 text-blue-600" />
                      Knowledge Base Evidence ({selectedDraft.evidence.length} sources)
                    </h4>
                    <div className="space-y-2">
                      {selectedDraft.evidence.map((source, i) => (
                        <div key={i} className="bg-gray-50 rounded-lg p-3">
                          <div className="flex items-start justify-between gap-2">
                            <div className="flex-1">
                              <p className="font-medium text-gray-900 text-sm">{source.title}</p>
                              <p className="text-xs text-gray-500 truncate">{source.url}</p>
                            </div>
                            <span className="badge-blue">
                              {(source.relevance * 100).toFixed(0)}%
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Draft Reply */}
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <h4 className="font-medium text-gray-900 flex items-center gap-2">
                      <Mail className="h-5 w-5" />
                      Suggested Reply
                      {(selectedDraft.confidence * 100).toFixed(0)}% confidence
                    </h4>
                    {selectedDraft.requiresApproval && (
                      <span className="badge-yellow">Requires Approval</span>
                    )}
                  </div>

                  {editMode ? (
                    <div className="space-y-3">
                      <textarea
                        value={editedReply}
                        onChange={e => setEditedReply(e.target.value)}
                        className="input min-h-[200px] font-mono text-sm"
                        placeholder="Edit the reply before sending..."
                      />
                      <div className="flex items-center justify-end gap-3">
                        <button
                          onClick={() => {
                            setEditedReply(selectedDraft.suggestedReply);
                            setEditMode(false);
                          }}
                          className="btn-secondary"
                        >
                          Cancel
                        </button>
                        <button
                          onClick={() => handleApprove(selectedDraft.id, editedReply)}
                          className="btn-primary"
                        >
                          Send Edited Reply
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="bg-gray-50 rounded-lg p-4 font-mono text-sm whitespace-pre-wrap border border-gray-200">
                      {selectedDraft.suggestedReply}
                    </div>
                  )}

                  <div className="flex items-center justify-end gap-3 mt-4">
                    {!editMode && (
                      <button
                        onClick={() => setEditMode(true)}
                        className="btn-secondary"
                      >
                        Edit Reply
                      </button>
                    )}
                    {selectedDraft.requiresApproval ? (
                      <>
                        <button
                          onClick={() => handleReject(selectedDraft.id)}
                          className="btn-danger"
                        >
                          Reject
                        </button>
                        <button
                          onClick={() => handleExpert(selectedDraft.id)}
                          className="btn-secondary"
                        >
                          <AlertTriangle className="h-4 w-4 mr-1" />
                          Expert Needed
                        </button>
                        <button
                          onClick={() => handleApprove(selectedDraft.id)}
                          className="btn-primary"
                        >
                          <CheckCircle className="h-4 w-4 mr-1" />
                          Approve & Send
                        </button>
                      </>
                    ) : (
                      <button
                        onClick={() => handleApprove(selectedDraft.id)}
                        className="btn-success"
                      >
                        <Zap className="h-4 w-4 mr-1" />
                        Auto-Send
                      </button>
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <div className="card text-center py-12">
                <Mail className="h-16 w-16 mx-auto text-gray-300 mb-4" />
                <h3 className="text-lg font-medium text-gray-900 mb-2">Select a draft to review</h3>
                <p className="text-gray-500">Click on a draft from the list to view details and take action</p>
              </div>
            )}
          </div>
        </div>

        {/* Autonomy Status */}
        <div className="mt-8">
          <div className="card">
            <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
              <Zap className="h-5 w-5 text-purple-600" />
              Category Autonomy Status
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-gray-500 border-b border-gray-200">
                    <th className="pb-2 font-medium">Category</th>
                    <th className="pb-2 font-medium">Consecutive Approvals</th>
                    <th className="pb-2 font-medium">Autonomous</th>
                    <th className="pb-2 font-medium">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {autonomy.map(item => (
                    <tr key={item.category} className="border-b border-gray-100">
                      <td className="py-3 font-medium">{item.category.replace('_', ' ')}</td>
                      <td className="py-3">{item.consecutiveApprovals}/20</td>
                      <td className="py-3">
                        {item.isAutonomous ? (
                          <span className="badge-green">Enabled</span>
                        ) : (
                          <span className="badge-gray">Disabled</span>
                        )}
                      </td>
                      <td className="py-3 text-gray-500">
                        {item.isAutonomous
                          ? `Enabled ${item.enabledAt ? new Date(item.enabledAt).toLocaleDateString() : ''}`
                          : item.disableReason || 'Not eligible'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
