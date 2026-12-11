// Task 2: Inbox Agent - Email Classification
import { z } from 'zod';
import OpenAI from 'openai';

export const EmailCategorySchema = z.enum([
  'HOW_TO',
  'TROUBLESHOOTING',
  'PROJECT_REQUEST',
  'REFUND_CANCELLATION',
  'COMPLAINT',
  'QUOTE_REQUEST',
  'FOLLOW_UP',
  'OTHER',
]);

export type EmailCategory = z.infer<typeof EmailCategorySchema>;

export const EmailRiskLevelSchema = z.enum(['LOW', 'MEDIUM', 'HIGH', 'CRITICAL']);
export type EmailRiskLevel = z.infer<typeof EmailRiskLevelSchema>;

export const ClassificationResultSchema = z.object({
  category: EmailCategorySchema,
  confidence: z.number().min(0).max(1),
  riskLevel: EmailRiskLevelSchema,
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

Also assess:
- Risk level: LOW (routine), MEDIUM (needs care), HIGH (financial/legal), CRITICAL (security/urgent)
- Urgency score 0-1
- Whether human review is required (refunds, complaints, legal, security always need review)
- Key entities mentioned (product names, features, account IDs, amounts)

Return JSON only.`;

export class EmailClassifier {
  private openai: OpenAI;
  private model: string;

  constructor(apiKey: string = process.env.OPENAI_API_KEY || '', model: string = 'gpt-4o-mini') {
    this.openai = new OpenAI({ apiKey });
    this.model = model;
  }

  async classify(subject: string, body: string, fromEmail: string): Promise<ClassificationResult> {
    const prompt = `Subject: ${subject}
From: ${fromEmail}
Body: ${body}

Classify this email.`;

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
    if (!content) {
      throw new Error('Empty classification response');
    }

    const parsed = JSON.parse(content);
    return ClassificationResultSchema.parse(parsed);
  }

  // Rule-based fallback for when API is unavailable
  classifyFallback(subject: string, body: string): ClassificationResult {
    const text = `${subject} ${body}`.toLowerCase();

    // Keyword-based classification
    const categories: { category: EmailCategory; keywords: string[] }[] = [
      { category: 'REFUND_CANCELLATION', keywords: ['refund', 'cancel', 'cancellation', 'money back', 'chargeback', 'billing dispute'] },
      { category: 'COMPLAINT', keywords: ['complaint', 'unhappy', 'disappointed', 'terrible', 'awful', 'worst', 'angry', 'frustrated'] },
      { category: 'QUOTE_REQUEST', keywords: ['quote', 'pricing', 'price', 'cost', 'estimate', 'budget', 'how much'] },
      { category: 'PROJECT_REQUEST', keywords: ['feature request', 'new feature', 'custom', 'integration', 'build', 'develop', 'add'] },
      { category: 'TROUBLESHOOTING', keywords: ['error', 'bug', 'broken', 'not working', 'issue', 'problem', 'fail', 'crash', 'stuck'] },
      { category: 'HOW_TO', keywords: ['how to', 'how do i', 'configure', 'setup', 'setting', 'enable', 'disable', 'change'] },
      { category: 'FOLLOW_UP', keywords: ['follow up', 'following up', 'update', 'status', 'any news', 'heard back'] },
    ];

    let category: EmailCategory = 'OTHER';
    let maxMatches = 0;

    for (const cat of categories) {
      const matches = cat.keywords.filter(kw => text.includes(kw)).length;
      if (matches > maxMatches) {
        maxMatches = matches;
        category = cat.category;
      }
    }

    // Risk assessment
    let riskLevel: EmailRiskLevel = 'LOW';
    if (category === 'REFUND_CANCELLATION' || category === 'COMPLAINT') riskLevel = 'HIGH';
    if (category === 'QUOTE_REQUEST' || category === 'PROJECT_REQUEST') riskLevel = 'MEDIUM';
    if (text.includes('security') || text.includes('breach') || text.includes('hack') || text.includes('urgent')) {
      riskLevel = 'CRITICAL';
    }

    const requiresHumanReview = ['REFUND_CANCELLATION', 'COMPLAINT', 'QUOTE_REQUEST'].includes(category);

    return {
      category,
      confidence: maxMatches > 0 ? Math.min(0.7 + maxMatches * 0.1, 0.9) : 0.3,
      riskLevel,
      reasoning: `Rule-based classification based on keywords. Matched ${maxMatches} keywords for ${category}.`,
      keyEntities: this.extractEntities(text),
      urgencyScore: riskLevel === 'CRITICAL' ? 1.0 : riskLevel === 'HIGH' ? 0.7 : riskLevel === 'MEDIUM' ? 0.4 : 0.2,
      requiresHumanReview,
    };
  }

  private extractEntities(text: string): string[] {
    const entities: string[] = [];
    // Simple entity extraction
    const patterns = [
      /\b\d{4,}\b/g, // Numbers (account IDs, amounts)
      /\$[\d,]+/g, // Dollar amounts
      /\b[A-Z]{2,}\b/g, // Acronyms
    ];
    for (const pattern of patterns) {
      const matches = text.match(pattern);
      if (matches) entities.push(...matches);
    }
    return [...new Set(entities)];
  }
}