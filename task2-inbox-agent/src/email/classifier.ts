// Task 2: Inbox Agent - Email Classification
import { z } from 'zod';
import OpenAI from 'openai';

// Changed from 'type' to 'enum' to allow z.nativeEnum usage
export enum EmailCategory {
  HOW_TO = 'HOW_TO',
  TROUBLESHOOTING = 'TROUBLESHOOTING',
  PROJECT_REQUEST = 'PROJECT_REQUEST',
  REFUND_CANCELLATION = 'REFUND_CANCELLATION',
  COMPLAINT = 'COMPLAINT',
  QUOTE_REQUEST = 'QUOTE_REQUEST',
  FOLLOW_UP = 'FOLLOW_UP',
  OTHER = 'OTHER',
}

export enum EmailRiskLevel {
  LOW = 'LOW',
  MEDIUM = 'MEDIUM',
  HIGH = 'HIGH',
  CRITICAL = 'CRITICAL',
}

export const ClassificationResultSchema = z.object({
  category: z.nativeEnum(EmailCategory),
  confidence: z.number().min(0).max(1),
  riskLevel: z.nativeEnum(EmailRiskLevel),
  reasoning: z.string(),
  keyEntities: z.array(z.string()),
  urgencyScore: z.number().min(0).max(1),
  requiresHumanReview: z.boolean(),
});

export type ClassificationResult = z.infer<typeof ClassificationResultSchema>;

const CLASSIFICATION_PROMPT = `You are an email classifier for a software company's customer support inbox.
Classify the incoming email into one of these categories:
1. HOW_TO - Customer asking how to do something, configuration questions, feature usage
2. TROUBLESHOOTING - Something is broken, not working, errors, bugs
3. PROJECT_REQUEST - Request for new features, custom development, integrations
4. REFUND_CANCELLATION - Request for refund, account cancellation, billing disputes
5. COMPLAINT - Unhappy customer, negative feedback, escalation
6. QUOTE_REQUEST - Asking for pricing, estimates, quotes for work
7. FOLLOW_UP - Following up on previous ticket, checking status
8. OTHER - Doesn't fit above categories

Return JSON only.`;

export class EmailClassifier {
  private openai: OpenAI;
  private model: string;

  constructor(apiKey: string = process.env.OPENAI_API_KEY || '', model: string = 'gpt-4o-mini') {
    this.openai = new OpenAI({ apiKey });
    this.model = model;
  }

  async classify(subject: string, body: string, fromEmail: string): Promise<ClassificationResult> {
    const prompt = `Subject: ${subject}\nFrom: ${fromEmail}\nBody: ${body}\n\nClassify this email.`;
    const response = await this.openai.chat.completions.create({
      model: this.model,
      messages: [
        { role: 'system', content: CLASSIFICATION_PROMPT },
        { role: 'user', content: prompt },
      ],
      temperature: 0.1,
      max_tokens: 500,
      response_format: { type: 'json_object' },
    });

    const content = response.choices[0].message.content;
    if (!content) throw new Error('Empty classification response');
    return ClassificationResultSchema.parse(JSON.parse(content));
  }
}
