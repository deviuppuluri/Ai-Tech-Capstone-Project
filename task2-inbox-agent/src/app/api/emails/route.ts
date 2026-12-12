// Task 2: Inbox Agent - API Routes for Emails
import { NextRequest, NextResponse } from 'next/server';
import { emailProcessor } from '@/email/processor';
import { z } from 'zod';

const CreateEmailSchema = z.object({
  messageId: z.string(),
  fromEmail: z.string().email(),
  fromName: z.string().nullable().optional(),
  toEmail: z.string().email(),
  subject: z.string(),
  bodyText: z.string(),
  bodyHtml: z.string().nullable().optional(),
  threadId: z.string().optional(),
  inReplyTo: z.string().optional(),
  references: z.string().optional(),
});

export async function POST(request: NextRequest) {
  try {
    const body = await request.json();
    const data = CreateEmailSchema.parse(body);

    const result = await emailProcessor.processEmail({
      ...data,
      fromName: data.fromName ?? null,
      bodyHtml: data.bodyHtml ?? null,
    });

    return NextResponse.json(result, { status: 201 });
  } catch (error) {
    if (error instanceof z.ZodError) {
      return NextResponse.json({ error: 'Invalid input', details: error.errors }, { status: 400 });
    }
    console.error('Error processing email:', error);
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 });
  }
}

export async function GET(request: NextRequest) {
  try {
    const { searchParams } = new URL(request.url);
    const limit = parseInt(searchParams.get('limit') || '50');

    const drafts = await emailProcessor.getPendingDrafts(limit);

    return NextResponse.json(drafts);
  } catch (error) {
    console.error('Error fetching drafts:', error);
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 });
  }
}
