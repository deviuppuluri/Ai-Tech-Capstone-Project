// Task 2: Inbox Agent - Root Layout
import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'Inbox Agent - AI Tech Consultant',
  description: 'AI-powered email support assistant',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="bg-gray-50 min-h-screen">{children}</body>
    </html>
  );
}