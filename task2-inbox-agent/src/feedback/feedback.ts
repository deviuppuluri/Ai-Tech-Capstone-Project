// Task 2: Inbox Agent - Feedback & Learning System
import { PrismaClient, EmailCategory, ApprovalOutcome, DraftStatus, CategoryAutonomy } from '@prisma/client';
import { z } from 'zod';

const prisma = new PrismaClient();

export const FeedbackInputSchema = z.object({
  emailId: z.string(),
  draftId: z.string().optional(),
  originalDraft: z.string(),
  finalReply: z.string(),
  wasEdited: z.boolean(),
  outcome: z.nativeEnum(ApprovalOutcome),
  reviewerNotes: z.string().optional(),
  category: z.nativeEnum(EmailCategory),
  reviewerId: z.string(),
});

export type FeedbackInput = z.infer<typeof FeedbackInputSchema>;

export class FeedbackService {
  /**
   * Record feedback from human review
   */
  async recordFeedback(input: FeedbackInput) {
    // Calculate edit distance (simple similarity)
    const editDistance = this.calculateSimilarity(input.originalDraft, input.finalReply);

    const feedback = await prisma.feedback.create({
      data: {
        emailId: input.emailId,
        draftId: input.draftId,
        originalDraft: input.originalDraft,
        finalReply: input.finalReply,
        wasEdited: input.wasEdited,
        editDistance,
        outcome: input.outcome,
        reviewerNotes: input.reviewerNotes,
        category: input.category,
        reviewerId: input.reviewerId,
      },
    });

    // Update draft status
    if (input.draftId) {
      const statusMap: Record<ApprovalOutcome, DraftStatus> = {
        APPROVED: 'APPROVED',
        EDITED: 'EDITED',
        REJECTED: 'REJECTED',
        EXPERT_NEEDED: 'GENERATED', // Regenerate
      };
      await prisma.draft.update({
        where: { id: input.draftId },
        data: {
          status: statusMap[input.outcome],
          reviewedAt: new Date(),
        },
      });
    }

    // Update autonomy tracking
    await this.updateAutonomyCounter(input.category, input.outcome, editDistance);

    return feedback;
  }

  /**
   * Calculate similarity between two strings (0-1)
   * Using simple word overlap for now; could use Levenshtein or embeddings
   */
  private calculateSimilarity(str1: string, str2: string): number {
    const words1 = new Set(str1.toLowerCase().split(/\s+/).filter(w => w.length > 2));
    const words2 = new Set(str2.toLowerCase().split(/\s+/).filter(w => w.length > 2));

    if (words1.size === 0 && words2.size === 0) return 1;
    if (words1.size === 0 || words2.size === 0) return 0;

    const intersection = new Set([...words1].filter(w => words2.has(w)));
    const union = new Set([...words1, ...words2]);

    return intersection.size / union.size;
  }

  /**
   * Update consecutive approval counter for category autonomy
   * 20 consecutive unedited approvals = autonomous eligibility
   */
  private async updateAutonomyCounter(
    category: EmailCategory,
    outcome: ApprovalOutcome,
    editDistance: number
  ) {
    const autonomy = await prisma.categoryAutonomy.upsert({
      where: { category },
      create: { category },
      update: {},
    });

    const isUnchangedApproval = outcome === 'APPROVED' && editDistance > 0.95;

    if (isUnchangedApproval) {
      // Increment consecutive approvals
      await prisma.categoryAutonomy.update({
        where: { category },
        data: {
          consecutiveApprovals: { increment: 1 },
          // Check if eligible for autonomy
          isAutonomous: {
            set: autonomy.consecutiveApprovals + 1 >= 20,
          },
          enabledAt: autonomy.consecutiveApprovals + 1 >= 20 && !autonomy.isAutonomous
            ? new Date()
            : autonomy.enabledAt,
        },
      });
    } else if (outcome === 'EDITED' || outcome === 'REJECTED') {
      // Reset counter on any edit or rejection
      await prisma.categoryAutonomy.update({
        where: { category },
        data: {
          consecutiveApprovals: 0,
          isAutonomous: false,
          disabledAt: new Date(),
          disableReason: outcome === 'EDITED' ? 'Human edited draft' : 'Human rejected draft',
        },
      });
    }
  }

  /**
   * Check if category is eligible for autonomous sending
   */
  async isAutonomous(category: EmailCategory): Promise<boolean> {
    const autonomy = await prisma.categoryAutonomy.findUnique({
      where: { category },
    });
    return autonomy?.isAutonomous ?? false;
  }

  /**
   * Get autonomy status for all categories
   */
  async getAutonomyStatus() {
    return prisma.categoryAutonomy.findMany({
      orderBy: { category: 'asc' },
    });
  }

  /**
   * Manually enable/disable autonomy for a category
   */
  async setAutonomy(category: EmailCategory, enabled: boolean, reason?: string) {
    return prisma.categoryAutonomy.update({
      where: { category },
      data: {
        isAutonomous: enabled,
        consecutiveApprovals: enabled ? 20 : 0,
        enabledAt: enabled ? new Date() : null,
        disabledAt: !enabled ? new Date() : null,
        disableReason: reason || (!enabled ? 'Manually disabled' : null),
      },
    });
  }

  /**
   * Get feedback analytics for a category
   */
  async getCategoryAnalytics(category: EmailCategory, days: number = 30) {
    const since = new Date();
    since.setDate(since.getDate() - days);

    const feedback = await prisma.feedback.findMany({
      where: {
        category,
        createdAt: { gte: since },
      },
      orderBy: { createdAt: 'desc' },
    });

    const total = feedback.length;
    const approved = feedback.filter(f => f.outcome === 'APPROVED').length;
    const edited = feedback.filter(f => f.outcome === 'EDITED').length;
    const rejected = feedback.filter(f => f.outcome === 'REJECTED').length;
    const expertNeeded = feedback.filter(f => f.outcome === 'EXPERT_NEEDED').length;

    const avgEditDistance = feedback.length > 0
      ? feedback.reduce((sum, f) => sum + f.editDistance, 0) / feedback.length
      : 0;

    return {
      category,
      periodDays: days,
      total,
      approvalRate: total > 0 ? approved / total : 0,
      editRate: total > 0 ? edited / total : 0,
      rejectionRate: total > 0 ? rejected / total : 0,
      expertNeededRate: total > 0 ? expertNeeded / total : 0,
      avgSimilarity: avgEditDistance,
      autonomy: await this.isAutonomous(category),
    };
  }

  /**
   * Get recent feedback for review
   */
  async getRecentFeedback(limit: number = 50) {
    return prisma.feedback.findMany({
      take: limit,
      orderBy: { createdAt: 'desc' },
      include: {
        email: {
          select: { subject: true, fromEmail: true, receivedAt: true },
        },
      },
    });
  }

  /**
   * Detect patterns in feedback for prompt improvement
   * Returns common edits that could inform prompt updates
   */
  async detectFeedbackPatterns(category: EmailCategory, minOccurrences: number = 3) {
    const feedback = await prisma.feedback.findMany({
      where: {
        category,
        wasEdited: true,
        outcome: 'EDITED',
      },
      orderBy: { createdAt: 'desc' },
      take: 100,
    });

    // Simple pattern detection: find commonly removed/added phrases
    // In production, use more sophisticated diff analysis
    const patterns: Record<string, { count: number; examples: string[] }> = {};

    for (const fb of feedback) {
      const diff = this.simpleDiff(fb.originalDraft, fb.finalReply);
      for (const change of diff) {
        const key = change.type + ':' + change.text.substring(0, 50);
        if (!patterns[key]) patterns[key] = { count: 0, examples: [] };
        patterns[key].count++;
        if (patterns[key].examples.length < 3) {
          patterns[key].examples.push(change.text);
        }
      }
    }

    // Filter by minimum occurrences
    return Object.entries(patterns)
      .filter(([, v]) => v.count >= minOccurrences)
      .sort(([, a], [, b]) => b.count - a.count)
      .map(([pattern, data]) => ({ pattern, ...data }));
  }

  private simpleDiff(original: string, edited: string): Array<{ type: 'added' | 'removed'; text: string }> {
    const origWords = original.split(/\s+/);
    const editWords = edited.split(/\s+/);
    const changes: Array<{ type: 'added' | 'removed'; text: string }> = [];

    // Very simple diff - find words in edited but not original (added)
    // and words in original but not edited (removed)
    const origSet = new Set(origWords.map(w => w.toLowerCase()));
    const editSet = new Set(editWords.map(w => w.toLowerCase()));

    for (const word of editSet) {
      if (!origSet.has(word) && word.length > 3) {
        changes.push({ type: 'added', text: word });
      }
    }
    for (const word of origSet) {
      if (!editSet.has(word) && word.length > 3) {
        changes.push({ type: 'removed', text: word });
      }
    }

    return changes;
  }
}

export const feedbackService = new FeedbackService();