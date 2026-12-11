// Task 2: Inbox Agent - API Routes for Draft Actions
import { NextRequest, NextResponse } from 'next/server';
import { emailProcessor } from '@/email/processor';
import { z } from 'zod';

const ApproveSchema = z.object({
  reviewerId: z.string(),
  finalReply: z.string().optional(),
});

const RejectSchema = z.object({
  reviewerId: z.string(),
  notes: z.string().optional(),
});

const ExpertSchema = z.object({
  reviewerId: z.string(),
  notes: z.string().optional(),
});

export async function GET(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await params;
    const draft = await emailProcessor.getDraftForReview(id);

    if (!draft) {
      return NextResponse.json({ error: 'Draft not found' }, { status: 404 });
    }

    return NextResponse.json(draft);
  } catch (error) {
    console.error('Error fetching draft:', error);
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 });
  }
}

export async function PATCH(
  request: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  try {
    const { id } = await params;
    const body = await request.json();
    const action = body.action;

    switch (action) {
      case 'approve': {
        const data = ApproveSchema.parse(body);
        await emailProcessor.approveDraft(id, data.reviewerId, data.finalReply);
        return NextResponse.json({ success: true });
      }
      case 'reject': {
        const data = RejectSchema.parse(body);
        await emailProcessor.rejectDraft(id, data.reviewerId, data.notes);
        return NextResponse.json({ success: true });
      }
      case 'expert': {
        const data = ExpertSchema.parse(body);
        await emailProcessor.requestExpert(id, data.reviewerId, data.notes);
        return NextResponse.json({ success: true });
      }
      default:
        return NextResponse.json({ error: 'Invalid action' }, { status: 400 });
    }
  } catch (error) {
    if (error instanceof z.ZodError) {
      return NextResponse.json({ error: 'Invalid input', details: error.errors }, { status: 400 });
    }
    console.error('Error updating draft:', error);
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 });
  }
}