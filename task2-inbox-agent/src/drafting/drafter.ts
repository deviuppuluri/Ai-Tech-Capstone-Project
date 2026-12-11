// Task 2: Inbox Agent - Draft Generation
import { z } from 'zod';
import OpenAI from 'openai';
import { KnowledgeBrainClient, QueryResponse, Source } from '../knowledge-client/knowledge-client';
import { EmailCategory, EmailRiskLevel } from '../email/classifier';

export const DraftSchema = z.object({
  category: z.nativeEnum(EmailCategory),
  summary: z.string(),
  suggestedReply: z.string(),
  evidence: z.array(z.object({
    article_id: z.string(),
    url: z.string(),
    title: z.string(),
    relevance: z.number(),
  })),
  riskLevel: z.nativeEnum(EmailRiskLevel),
  requiresApproval: z.boolean(),
  followUpDate: z.string().datetime().optional(),
  confidence: z.number().min(0).max(1),
});

export type Draft = z.infer<typeof DraftSchema>;

const DRAFTING_PROMPT = `You are a professional customer support agent for a software company (Brilliant Directories).
Write a clear, helpful, and professional email reply based on the customer's question and the knowledge base evidence provided.

Guidelines:
1. Be concise but complete - answer the specific question asked
2. Use the company's friendly, professional tone
3. Cite specific steps, settings, and menu paths from the evidence
4. If evidence is insufficient, acknowledge this and offer next steps
5. Never promise refunds, discounts, or custom development without authorization
6. For complaints: acknowledge frustration, apologize, provide concrete next steps
7. For project requests: explain process, ask clarifying questions, don't quote prices
8. Include a clear call to action or next steps
9. Sign off professionally

Format the reply as plain text (no HTML).`;

export class EmailDrafter {
  private openai: OpenAI;
  private knowledgeBrain: KnowledgeBrainClient;
  private model: string;

  constructor(
    openaiApiKey: string = process.env.OPENAI_API_KEY || '',
    knowledgeBrainUrl: string = process.env.KNOWLEDGE_BRAIN_URL || 'http://localhost:8000',
    model: string = 'gpt-4o'
  ) {
    this.openai = new OpenAI({ apiKey: openaiApiKey });
    this.knowledgeBrain = new KnowledgeBrainClient(knowledgeBrainUrl);
    this.model = model;
  }

  async generateDraft(
    emailId: string,
    subject: string,
    body: string,
    fromEmail: string,
    category: EmailCategory,
    riskLevel: EmailRiskLevel
  ): Promise<Draft> {
    // 1. Query Knowledge Brain for relevant information
    const kbResponse = await this.queryKnowledgeBrain(subject, body, category);

    // 2. Generate draft using evidence
    const draft = await this.createDraft(
      subject,
      body,
      fromEmail,
      category,
      riskLevel,
      kbResponse
    );

    return draft;
  }

  private async queryKnowledgeBrain(
    subject: string,
    body: string,
    category: EmailCategory
  ): Promise<QueryResponse> {
    // Construct question from email
    const question = `${subject}\n\n${body}`;

    try {
      return await this.knowledgeBrain.query(question, { top_k: 8 });
    } catch (error) {
      console.error('Knowledge Brain query failed:', error);
      // Return empty response on failure
      return {
        answer: '',
        status: 'error',
        sources: [],
        confidence: 0,
        needs_human: true,
        latency_ms: 0,
      };
    }
  }

  private async createDraft(
    subject: string,
    body: string,
    fromEmail: string,
    category: EmailCategory,
    riskLevel: EmailRiskLevel,
    kbResponse: QueryResponse
  ): Promise<Draft> {
    const evidence = kbResponse.sources.map(s => ({
      article_id: s.article_id,
      url: s.url,
      title: s.title,
      relevance: s.relevance,
    }));

    const context = kbResponse.status === 'answered'
      ? `Knowledge Base Answer: ${kbResponse.answer}\n\nSources:\n${evidence.map((e, i) => `${i + 1}. ${e.title} (${e.url})`).join('\n')}`
      : 'No relevant knowledge base articles found. The question may require human expertise.';

    const categoryGuidance = this.getCategoryGuidance(category);

    const prompt = `Customer Email:
From: ${fromEmail}
Subject: ${subject}
Body: ${body}

Category: ${category}
Risk Level: ${riskLevel}

${context}

${categoryGuidance}

${DRAFTING_PROMPT}

Write the reply:`;

    const response = await this.openai.chat.completions.create({
      model: this.model,
      messages: [
        { role: 'system', content: DRAFTING_PROMPT },
        { role: 'user', content: prompt },
      ],
      temperature: 0.3,
      max_tokens: 1500,
    });

    const suggestedReply = response.choices[0].message.content || '';

    // Determine if approval required
    const requiresApproval = this.requiresApproval(category, riskLevel, kbResponse);

    // Calculate follow-up date for certain categories
    const followUpDate = this.calculateFollowUp(category);

    return {
      category,
      summary: this.generateSummary(subject, body, category),
      suggestedReply,
      evidence,
      riskLevel,
      requiresApproval,
      followUpDate,
      confidence: kbResponse.confidence,
    };
  }

  private getCategoryGuidance(category: EmailCategory): string {
    const guidance: Record<EmailCategory, string> = {
      HOW_TO: 'Provide clear step-by-step instructions. Reference specific menu paths and settings.',
      TROUBLESHOOTING: 'Acknowledge the issue, provide troubleshooting steps, ask for additional info if needed.',
      PROJECT_REQUEST: 'Explain the discovery process, ask clarifying questions, do not quote prices or timelines.',
      REFUND_CANCELLATION: 'Acknowledge request, explain policy, require human approval for any financial action.',
      COMPLAINT: 'Empathize, apologize sincerely, provide concrete next steps, escalate if needed.',
      QUOTE_REQUEST: 'Explain quoting process, gather requirements, do not provide estimates without review.',
      FOLLOW_UP: 'Reference previous conversation, provide status update, ask if anything else needed.',
      OTHER: 'Address the query professionally, ask clarifying questions if needed.',
    };
    return guidance[category] || guidance.OTHER;
  }

  private requiresApproval(
    category: EmailCategory,
    riskLevel: EmailRiskLevel,
    kbResponse: QueryResponse
  ): boolean {
    // Always require approval for high-risk categories
    if (['REFUND_CANCELLATION', 'COMPLAINT', 'QUOTE_REQUEST', 'PROJECT_REQUEST'].includes(category)) {
      return true;
    }
    // Require approval if knowledge base couldn't answer
    if (kbResponse.status !== 'answered' || kbResponse.confidence < 0.7) {
      return true;
    }
    // Require approval for high/critical risk
    if (['HIGH', 'CRITICAL'].includes(riskLevel)) {
      return true;
    }
    return false;
  }

  private calculateFollowUp(category: EmailCategory): string | undefined {
    const followUpDays: Record<EmailCategory, number | null> = {
      HOW_TO: 3,
      TROUBLESHOOTING: 2,
      PROJECT_REQUEST: 7,
      REFUND_CANCELLATION: 1,
      COMPLAINT: 1,
      QUOTE_REQUEST: 5,
      FOLLOW_UP: null,
      OTHER: 3,
    };
    const days = followUpDays[category];
    if (!days) return undefined;
    const date = new Date();
    date.setDate(date.getDate() + days);
    return date.toISOString();
  }

  private generateSummary(subject: string, body: string, category: EmailCategory): string {
    const maxLen = 150;
    const truncated = body.length > maxLen ? body.substring(0, maxLen) + '...' : body;
    return `[${category}] ${subject}: ${truncated}`;
  }
}