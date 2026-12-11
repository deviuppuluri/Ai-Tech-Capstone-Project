#!/bin/bash
# AI Tech Consultant - One-command startup script

set -e

echo "🚀 Starting AI Tech Consultant..."
echo ""

# Check for required environment variables
if [ ! -f .env ]; then
    echo "⚠️  No .env file found. Copying from .env.example..."
    cp .env.example .env
    echo "📝 Please edit .env and add your API keys, then run again."
    exit 1
fi

# Check for API keys
if grep -q "your_key_here" .env; then
    echo "⚠️  Please add your API keys to .env file before starting."
    echo "   Required: ANTHROPIC_API_KEY, OPENAI_API_KEY"
    exit 1
fi

echo "📦 Building and starting services with Docker Compose..."
echo ""

# Start all services
docker-compose up --build -d

echo ""
echo "⏳ Waiting for services to be healthy..."
sleep 10

# Check service health
echo ""
echo "🔍 Checking service health..."

# Knowledge Brain
if curl -s http://localhost:8000/health > /dev/null; then
    echo "✅ Knowledge Brain API: http://localhost:8000"
else
    echo "❌ Knowledge Brain API: Not responding"
fi

# Inbox Agent
if curl -s http://localhost:3000 > /dev/null; then
    echo "✅ Inbox Agent UI: http://localhost:3000"
else
    echo "❌ Inbox Agent UI: Not responding"
fi

# Meeting to Scope
if curl -s http://localhost:8001/health > /dev/null; then
    echo "✅ Meeting-to-Scope API: http://localhost:8001"
else
    echo "❌ Meeting-to-Scope API: Not responding"
fi

echo ""
echo "🎉 AI Tech Consultant is running!"
echo ""
echo "📋 Service URLs:"
echo "   Knowledge Brain API:  http://localhost:8000"
echo "   Inbox Agent UI:       http://localhost:3000"
echo "   Meeting-to-Scope API: http://localhost:8001"
echo ""
echo "📚 API Documentation:"
echo "   Knowledge Brain:      http://localhost:8000/docs"
echo "   Meeting-to-Scope:     http://localhost:8001/docs"
echo ""
echo "🛑 To stop: docker-compose down"
echo "📝 To view logs: docker-compose logs -f"