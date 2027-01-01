import type { AxiosInstance } from 'axios';

export interface RagDocumentItem {
  id: string;
  project_id: string;
  title: string;
  sop_code?: string | null;
  file_name: string;
  mime_type: string;
  file_size: number;
  chunk_count: number;
  total_tokens_estimate: number;
  embedding_model: string;
  status: string;
  created_at: string;
}

export interface RagCitation {
  document_id: string;
  document_title: string;
  sop_code?: string | null;
  section_title?: string | null;
  page_number?: number | null;
  relevance_score: number;
  excerpt: string;
}

export interface RagMetrics {
  total_project_documents: number;
  total_project_chunks: number;
  retrieved_chunks: number;
  full_corpus_tokens_estimate: number;
  retrieved_tokens_estimate: number;
  token_savings_pct: number;
}

export interface RagSuggestedCapa {
  title: string;
  type: 'Corrective' | 'Preventive' | string;
  verification_method?: string;
}

export interface RagAdviceResponse {
  event_id: string;
  event_number: string;
  grounded: boolean;
  used_ai: boolean;
  summary: string;
  probable_root_causes: string[];
  fishbone_category: string;
  recommended_five_whys: string[];
  corrective_actions: RagSuggestedCapa[];
  preventive_solutions: string[];
  policy_gap_notes: string;
  citations: RagCitation[];
  rag_metrics: RagMetrics;
}

export const ragApi = (apiClient: AxiosInstance) => ({
  listDocuments: async (projectId: string): Promise<RagDocumentItem[]> => {
    const response = await apiClient.get(`/projects/${projectId}/rag/documents`);
    return Array.isArray(response.data) ? response.data : [];
  },

  uploadDocument: async (
    file: File,
    title: string | undefined,
    sopCode: string | undefined,
    projectId: string
  ): Promise<RagDocumentItem> => {
    const formData = new FormData();
    formData.append('file', file);
    if (title?.trim()) formData.append('title', title.trim());
    if (sopCode?.trim()) formData.append('sop_code', sopCode.trim());
    const response = await apiClient.post(`/projects/${projectId}/rag/documents`, formData);
    return response.data;
  },

  deleteDocument: async (documentId: string, projectId: string): Promise<void> => {
    await apiClient.delete(`/projects/${projectId}/rag/documents/${documentId}`);
  },

  adviseForEvent: async (
    eventId: string,
    customQuestion: string | undefined,
    projectId: string
  ): Promise<RagAdviceResponse> => {
    const response = await apiClient.post(`/projects/${projectId}/rag/advise`, {
      event_id: eventId,
      custom_question: customQuestion?.trim() || undefined,
    });
    return response.data;
  },
});
