// Task 2: Inbox Agent - API Routes for Autonomy Management
import { NextRequest, NextResponse } from 'next/server';
import { feedbackService } from '@/feedback/feedback';
import { z } from 'zod';

const SetAutonomySchema = z.object({
  category: z.enum([
    'HOW_TO',
    'TROUBLESHOOTING',
    'PROJECT_REQUEST',
    'REFUND_CANCELLATION',
    'COMPLAINT',
    'QUOTE_REQUEST',
    'FOLLOW_UP',
    'OTHER',
  ]),
  enabled: z.boolean(),
  reason: z.string().optional(),
});

export async function GET() {
  try {
    const status = await feedbackService.getAutonomyStatus();
    return NextResponse.json(status);
  } catch (error) {
    console.error('Error fetching autonomy status:', error);
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 });
  }
}

export async function PATCH(request: NextRequest) {
  try {
    const body = await request.json();
    const data = SetAutonomySchema.parse(body);

    await feedbackService.setAutonomy(data.category, data.enabled, data.reason);

    return NextResponse.json({ success: true });
  } catch (error) {
    if (error instanceof z.ZodError) {
      return NextResponse.json({ error: 'Invalid input', details: error.errors }, { status: 400 });
    }
    console.error('Error updating autonomy:', error);
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 });
  }
}