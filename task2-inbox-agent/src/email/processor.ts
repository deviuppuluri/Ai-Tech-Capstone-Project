// Task 2: Inbox Agent - Email Processing Pipeline
import { prisma } from '@/lib/prisma-client';
import { EmailCategory, EmailRiskLevel, DraftStatus } from '@prisma/client';
import { EmailClassifier } from '../email/classifier';
import { EmailDrafter } from '../drafting/drafter';
import { feedbackService } from '../feedback/feedback';
import { knowledgeBrain } from '../knowledge-client/knowledge-client';

export interface ProcessedEmail {
  emailId: string;
  classification: {
    category: EmailCategory;
    riskLevel: EmailRiskLevel;
    confidence: number;
  };
  draft: {
    id: string;
    suggestedReply: string;
    requiresApproval: boolean;
    confidence: number;
  } | null;
  canAutoSend: boolean;
}

export class EmailProcessor {
  private classifier: EmailClassifier;
  private drafter: EmailDrafter;

  constructor() {
    this.classifier = new EmailClassifier();
    this.drafter = new EmailDrafter();
  }

  /**
   * Process a new incoming email end-to-end
   */
  async processEmail(emailData: {
    messageId: string;
    fromEmail: string;
    fromName: string | null;
    toEmail: string;
    subject: string;
    bodyText: string;
    bodyHtml: string | null;
    threadId?: string;
    inReplyTo?: string;
    references?: string;
    headers?: Record<string, string>;
  }): Promise<ProcessedEmail> {
    // 1. Store email
    const email = await prisma.email.create({
      data: {
        messageId: emailData.messageId,
        fromEmail: emailData.fromEmail,
        fromName: emailData.fromName,
        toEmail: emailData.toEmail,
        subject: emailData.subject,
        bodyText: emailData.bodyText,
        bodyHtml: emailData.bodyHtml,
        threadId: emailData.threadId,
        inReplyTo: emailData.inReplyTo,
        references: emailData.references,
        headers: emailData.headers,
        category: 'OTHER', // Temporary, will update after classification
        riskLevel: 'MEDIUM',
      },
    });

    try {
      // 2. Classify email
      const classification = await this.classifier.classify(
        emailData.subject,
        emailData.bodyText,
        emailData.fromEmail
      );

      // Update email with classification
      await prisma.email.update({
        where: { id: email.id },
        data: {
          category: classification.category,
          riskLevel: classification.riskLevel,
          processedAt: new Date(),
        },
      });

      // 3. Generate draft
      const draftData = await this.drafter.generateDraft(
        email.id,
        emailData.subject,
        emailData.bodyText,
        emailData.fromEmail,
        classification.category,
        classification.riskLevel
      );

      // Store draft
      const draft = await prisma.draft.create({
        data: {
          emailId: email.id,
          category: draftData.category,
          summary: draftData.summary,
          suggestedReply: draftData.suggestedReply,
          evidence: draftData.evidence,
          riskLevel: draftData.riskLevel,
          requiresApproval: draftData.requiresApproval,
          followUpDate: draftData.followUpDate ? new Date(draftData.followUpDate) : null,
          modelVersion: 'gpt-4o',
          promptVersion: '1.0',
          status: 'GENERATED',
        },
      });

      // 4. Check if autonomous sending is enabled for this category
      const canAutoSend = await this.checkAutoSendEligibility(classification.category, draftData);

      return {
        emailId: email.id,
        classification: {
          category: classification.category,
          riskLevel: classification.riskLevel,
          confidence: classification.confidence,
        },
        draft: {
          id: draft.id,
          suggestedReply: draftData.suggestedReply,
          requiresApproval: draftData.requiresApproval,
          confidence: draftData.confidence,
        },
        canAutoSend,
      };
    } catch (error) {
      console.error('Error processing email:', error);
      // Return minimal result on failure
      return {
        emailId: email.id,
        classification: {
          category: 'OTHER',
          riskLevel: 'MEDIUM',
          confidence: 0,
        },
        draft: null,
        canAutoSend: false,
      };
    }
  }

  /**
   * Check if email can be sent autonomously
   */
  private async checkAutoSendEligibility(
    category: EmailCategory,
    draftData: any
  ): Promise<boolean> {
    // Never auto-send high-risk categories
    if (['REFUND_CANCELLATION', 'COMPLAINT', 'QUOTE_REQUEST', 'PROJECT_REQUEST'].includes(category)) {
      return false;
    }

    // Check autonomy status
    const isAutonomous = await feedbackService.isAutonomous(category);
    if (!isAutonomous) return false;

    // Require high confidence
    if (draftData.confidence < 0.9) return false;

    // Require knowledge brain answered successfully
    if (draftData.evidence.length === 0) return false;

    return true;
  }

  /**
   * Approve and send a draft (human action)
   */
  async approveDraft(draftId: string, reviewerId: string, finalReply?: string): Promise<void> {
    const draft = await prisma.draft.findUnique({
      where: { id: draftId },
      include: { email: true },
    });

    if (!draft) throw new Error('Draft not found');

    const replyToSend = finalReply || draft.suggestedReply;
    const wasEdited = !!finalReply && finalReply !== draft.suggestedReply;

    // Record feedback
    await feedbackService.recordFeedback({
      emailId: draft.emailId,
      draftId: draft.id,
      originalDraft: draft.suggestedReply,
      finalReply: replyToSend,
      wasEdited,
      outcome: wasEdited ? 'EDITED' : 'APPROVED',
      category: draft.category,
      reviewerId,
    });

    // Update draft status
    await prisma.draft.update({
      where: { id: draftId },
      data: {
        status: wasEdited ? 'EDITED' : 'APPROVED',
        reviewedAt: new Date(),
      },
    });

    // TODO: Actually send email via email service
    // await emailService.send({ to: draft.email.fromEmail, subject: `Re: ${draft.email.subject}`, body: replyToSend });

    // Mark as sent
    await prisma.draft.update({
      where: { id: draftId },
      data: {
        status: 'SENT',
        sentAt: new Date(),
      },
    });
  }

  /**
   * Reject a draft (human action)
   */
  async rejectDraft(draftId: string, reviewerId: string, notes?: string): Promise<void> {
    const draft = await prisma.draft.findUnique({
      where: { id: draftId },
      include: { email: true },
    });

    if (!draft) throw new Error('Draft not found');

    await feedbackService.recordFeedback({
      emailId: draft.emailId,
      draftId: draft.id,
      originalDraft: draft.suggestedReply,
      finalReply: '',
      wasEdited: false,
      outcome: 'REJECTED',
      reviewerNotes: notes,
      category: draft.category,
      reviewerId,
    });

    await prisma.draft.update({
      where: { id: draftId },
      data: {
        status: 'REJECTED',
        reviewedAt: new Date(),
      },
    });
  }

  /**
   * Request expert review
   */
  async requestExpert(draftId: string, reviewerId: string, notes?: string): Promise<void> {
    const draft = await prisma.draft.findUnique({
      where: { id: draftId },
      include: { email: true },
    });

    if (!draft) throw new Error('Draft not found');

    await feedbackService.recordFeedback({
      emailId: draft.emailId,
      draftId: draft.id,
      originalDraft: draft.suggestedReply,
      finalReply: '',
      wasEdited: false,
      outcome: 'EXPERT_NEEDED',
      reviewerNotes: notes,
      category: draft.category,
      reviewerId,
    });

    // Create escalation in Knowledge Brain
    await knowledgeBrain.createEscalation(
      `Email from ${draft.email.fromEmail}: ${draft.email.subject}\n\n${draft.email.bodyText}`,
      {
        draftId: draft.id,
        category: draft.category,
        reviewerNotes: notes,
      }
    );
  }

  /**
   * Get pending drafts for review
   */
  async getPendingDrafts(limit: number = 50) {
    return prisma.draft.findMany({
      where: {
        status: { in: ['GENERATED', 'EDITED'] },
      },
      take: limit,
      orderBy: { generatedAt: 'asc' },
      include: {
        email: {
          select: {
            id: true,
            fromEmail: true,
            fromName: true,
            subject: true,
            bodyText: true,
            receivedAt: true,
            category: true,
            riskLevel: true,
          },
        },
      },
    });
  }

  /**
   * Get draft with full context for review UI
   */
  async getDraftForReview(draftId: string) {
    return prisma.draft.findUnique({
      where: { id: draftId },
      include: {
        email: true,
        feedback: true,
      },
    });
  }
}

export const emailProcessor = new EmailProcessor();