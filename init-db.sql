-- Initialize databases for AI Tech Consultant

-- Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- Create additional databases
CREATE DATABASE inbox_agent;
CREATE DATABASE meeting_scope;

-- Grant permissions
GRANT ALL PRIVILEGES ON DATABASE knowledge_brain TO postgres;
GRANT ALL PRIVILEGES ON DATABASE inbox_agent TO postgres;
GRANT ALL PRIVILEGES ON DATABASE meeting_scope TO postgres;

-- Connect to inbox_agent and enable vector
\c inbox_agent;
CREATE EXTENSION IF NOT EXISTS vector;
GRANT ALL PRIVILEGES ON DATABASE inbox_agent TO postgres;

-- Connect to meeting_scope and enable vector
\c meeting_scope;
CREATE EXTENSION IF NOT EXISTS vector;
GRANT ALL PRIVILEGES ON DATABASE meeting_scope TO postgres;

-- Back to knowledge_brain
\c knowledge_brain;