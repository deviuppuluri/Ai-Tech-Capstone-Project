// Task 2: Inbox Agent - Knowledge Brain API Client
import axios, { AxiosInstance, AxiosError } from 'axios';
import { z } from 'zod';

// Types matching Knowledge Brain API
export const SourceSchema = z.object({
  article_id: z.string().uuid(),
  url: z.string().url(),
  title: z.string(),
  relevance: z.number().min(0).max(1),
  heading: z.string().optional(),
  excerpt: z.string().optional(),
});

export const QueryResponseSchema = z.object({
  answer: z.string(),
  status: z.enum(['answered', 'insufficient_evidence', 'error']),
  sources: z.array(SourceSchema),
  confidence: z.number().min(0).max(1),
  needs_human: z.boolean(),
  escalation_id: z.string().uuid().optional(),
  latency_ms: z.number().int(),
});

export type Source = z.infer<typeof SourceSchema>;
export type QueryResponse = z.infer<typeof QueryResponseSchema>;

export const HealthResponseSchema = z.object({
  status: z.string(),
  version: z.string(),
  database: z.string(),
  timestamp: z.string(),
});

export type HealthResponse = z.infer<typeof HealthResponseSchema>;

export class KnowledgeBrainClient {
  private client: AxiosInstance;
  private baseUrl: string;

  constructor(baseUrl: string = process.env.KNOWLEDGE_BRAIN_URL || 'http://localhost:8000') {
    this.baseUrl = baseUrl;
    this.client = axios.create({
      baseURL: baseUrl,
      timeout: 30000,
      headers: {
        'Content-Type': 'application/json',
      },
    });

    // Response interceptor for error handling
    this.client.interceptors.response.use(
      (response) => response,
      (error: AxiosError) => {
        console.error(`Knowledge Brain API Error: ${error.message}`);
        if (error.response) {
          console.error(`Status: ${error.response.status}`, error.response.data);
        }
        return Promise.reject(error);
      }
    );
  }

  async healthCheck(): Promise<HealthResponse> {
    const response = await this.client.get('/health');
    return HealthResponseSchema.parse(response.data);
  }

  async query(question: string, options?: {
    top_k?: number;
    category?: string;
    folder?: string;
  }): Promise<QueryResponse> {
    const response = await this.client.post('/query', {
      question,
      top_k: options?.top_k,
      category: options?.category,
      folder: options?.folder,
    });
    return QueryResponseSchema.parse(response.data);
  }

  async createEscalation(question: string, context?: Record<string, unknown>): Promise<{ escalation_id: string; status: string }> {
    const response = await this.client.post('/escalations', {
      question,
      context,
    });
    return response.data;
  }

  async getEscalation(escalationId: string): Promise<any> {
    const response = await this.client.get(`/escalations/${escalationId}`);
    return response.data;
  }

  async listEscalations(status?: string, limit: number = 50): Promise<any[]> {
    const response = await this.client.get('/escalations', {
      params: { status, limit },
    });
    return response.data;
  }

  async getStats(): Promise<any> {
    const response = await this.client.get('/stats');
    return response.data;
  }
}

// Singleton instance
export const knowledgeBrain = new KnowledgeBrainClient();