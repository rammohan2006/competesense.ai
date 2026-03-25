-- ============================================================
-- CompeteSense.ai — COMPLETE DATABASE SCHEMA
-- Run this in Supabase SQL Editor:
-- https://supabase.com/dashboard/project/yifwabpwykhoboahhmue/sql/new
-- ============================================================

-- 0. Enable pgvector
CREATE EXTENSION IF NOT EXISTS vector;

-- Drop old tables (from previous session)
DROP TABLE IF EXISTS changes CASCADE;
DROP TABLE IF EXISTS snapshots CASCADE;

-- ============================================================
-- 1. companies (tracks competitors)
-- ============================================================
CREATE TABLE companies (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name TEXT UNIQUE,
  domain TEXT,
  created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================
-- 2. snapshots (time-series raw data with embeddings)
-- ============================================================
CREATE TABLE snapshots (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id UUID REFERENCES companies(id),
  source_type TEXT,
  content_type TEXT,
  content TEXT,
  metadata JSONB,
  embedding VECTOR(384),
  timestamp TIMESTAMP,
  created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================
-- 3. changes (semantic diff output)
-- ============================================================
CREATE TABLE changes (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id UUID REFERENCES companies(id),
  content_type TEXT,
  before TEXT,
  after TEXT,
  similarity FLOAT,
  change_type TEXT,
  keywords_added TEXT[],
  source JSONB,
  timestamp TIMESTAMP,
  created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================
-- 4. insights (LLM reasoning output)
-- ============================================================
CREATE TABLE insights (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id UUID REFERENCES companies(id),
  insight TEXT,
  type TEXT,
  evidence JSONB,
  created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================
-- 5. scored_insights (intelligence scoring)
-- ============================================================
CREATE TABLE scored_insights (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  insight_id UUID REFERENCES insights(id),
  score FLOAT,
  priority TEXT,
  novelty FLOAT,
  frequency FLOAT,
  impact FLOAT,
  source_weight FLOAT,
  created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================
-- 6. predictions (future trend analysis)
-- ============================================================
CREATE TABLE predictions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  prediction TEXT,
  confidence FLOAT,
  based_on JSONB,
  created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================
-- 7. recommendations (final output)
-- ============================================================
CREATE TABLE recommendations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  recommendation TEXT,
  reason TEXT,
  based_on JSONB,
  created_at TIMESTAMP DEFAULT NOW()
);

-- ============================================================
-- INDEXES (performance)
-- ============================================================
CREATE INDEX idx_snapshots_company ON snapshots(company_id, content_type, timestamp DESC);
CREATE INDEX idx_changes_company ON changes(company_id, timestamp DESC);
CREATE INDEX idx_changes_type ON changes(change_type);
CREATE INDEX idx_insights_company ON insights(company_id);
CREATE INDEX idx_scored_priority ON scored_insights(priority, score DESC);
