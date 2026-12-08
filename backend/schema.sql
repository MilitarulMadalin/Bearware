-- BearWare PostgreSQL Schema (Supabase)


-- Users table: registered accounts (standard users and moderators)
CREATE TABLE IF NOT EXISTS public.users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'user'
        CHECK (role IN ('user', 'moderator')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Sightings table: reported bear encounters and tracks
CREATE TABLE IF NOT EXISTS public.sightings (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
    type VARCHAR(10) NOT NULL
        CHECK (type IN ('bear', 'track')),
    latitude DOUBLE PRECISION NOT NULL
        CHECK (latitude BETWEEN -90 AND 90),
    longitude DOUBLE PRECISION NOT NULL
        CHECK (longitude BETWEEN -180 AND 180),
    observed_at TIMESTAMPTZ NOT NULL,
    description VARCHAR(500),
    photo_url VARCHAR(300),
    status VARCHAR(20) NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'rejected')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Validations table: moderator approval / rejection history
CREATE TABLE IF NOT EXISTS public.validations (
    id SERIAL PRIMARY KEY,
    sighting_id INTEGER NOT NULL REFERENCES public.sightings(id) ON DELETE CASCADE,
    moderator_id INTEGER NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
    decision VARCHAR(20) NOT NULL
        CHECK (decision IN ('approved', 'rejected')),
    comment VARCHAR(300),
    decided_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Helpful indexes for filtering approved sightings by type/date and moderation queues
CREATE INDEX IF NOT EXISTS idx_sightings_status_observed_at
    ON public.sightings (status, observed_at DESC);

CREATE INDEX IF NOT EXISTS idx_sightings_type
    ON public.sightings (type);

CREATE INDEX IF NOT EXISTS idx_sightings_user_id
    ON public.sightings (user_id);

CREATE INDEX IF NOT EXISTS idx_validations_sighting_id
    ON public.validations (sighting_id);

-- Enable RLS on all tables with no permissive public policies.
-- This blocks unauthorized access via Supabase's public anon API key while
-- allowing the Flask backend (connecting directly via Postgres / service_role)
-- to manage all data through the REST API.
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.sightings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.validations ENABLE ROW LEVEL SECURITY;
