-- ==============================================================================
-- 🏛️ OMNICROP AI - ESQUEMA DO BANCO DE DADOS (SUPABASE POSTGRESQL + POSTGIS)
-- ARQUITETURA MULTI-TENANT ROBUSTA COM ROW LEVEL SECURITY (RLS) E GEOMETRIA
-- ==============================================================================

-- Habilita a extensão geoespacial PostGIS
CREATE EXTENSION IF NOT EXISTS postgis;

-- 1. TABELA PRINCIPAL: FAZENDAS (Multi-Tenant com Row Level Security & PostGIS)
CREATE TABLE IF NOT EXISTS public.fazendas (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    farm_name VARCHAR(255) NOT NULL,
    city VARCHAR(255) NOT NULL,
    lat FLOAT NOT NULL,
    lon FLOAT NOT NULL,
    geom GEOMETRY(Polygon, 4326),
    boundary_geojson JSONB,
    variedade VARCHAR(100) DEFAULT 'RB867515',
    area_ha FLOAT DEFAULT 100.0,
    alert_amarelo FLOAT DEFAULT 0.60,
    alert_vermelho FLOAT DEFAULT 0.40,
    chuva_critica FLOAT DEFAULT 30.0,
    gda_critico FLOAT DEFAULT 150.0,
    tipo_cultura VARCHAR(100) DEFAULT 'Cana-de-Açúcar',
    crop_id VARCHAR(50) DEFAULT 'sugarcane',
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Migração idempotente para ambientes já existentes:
ALTER TABLE public.fazendas ADD COLUMN IF NOT EXISTS crop_id VARCHAR(50) DEFAULT 'sugarcane';
ALTER TABLE public.fazendas ADD COLUMN IF NOT EXISTS receber_alertas BOOLEAN DEFAULT true;
ALTER TABLE public.fazendas ADD COLUMN IF NOT EXISTS webhook_url TEXT DEFAULT '';

-- Habilita Row Level Security na tabela fazendas
ALTER TABLE public.fazendas ENABLE ROW LEVEL SECURITY;

-- Remove políticas anteriores caso existam
DROP POLICY IF EXISTS "Usuários acessam apenas suas próprias fazendas" ON public.fazendas;
DROP POLICY IF EXISTS "Service role tem acesso total a fazendas" ON public.fazendas;

-- Política RLS Estrita para fazendas:
-- Garante que um usuário autenticado só possa consultar, inserir, atualizar e excluir fazendas de seu próprio user_id
CREATE POLICY "Usuários acessam apenas suas próprias fazendas"
ON public.fazendas
FOR ALL
TO authenticated
USING (auth.uid() = user_id)
WITH CHECK (auth.uid() = user_id);

-- Política para service_role (operações administrativas/background)
CREATE POLICY "Service role tem acesso total a fazendas"
ON public.fazendas
FOR ALL
TO service_role
USING (true)
WITH CHECK (true);


-- 2. TABELA DE CACHE: KPIS_GOLD (Medallion Data Lake -> Supabase Postgres)
-- Guarda os resumos executivos mastigados pelo pipeline da nuvem para acesso ultrarrápido
CREATE TABLE IF NOT EXISTS public.kpis_gold (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    farm_id UUID NOT NULL REFERENCES public.fazendas(id) ON DELETE CASCADE,
    periodo_inicio DATE NOT NULL,
    periodo_fim DATE NOT NULL,
    dias_monitorados INT NOT NULL,
    chuva_total_mm FLOAT NOT NULL,
    et0_total_mm FLOAT NOT NULL,
    balanco_hidrico_mm FLOAT NOT NULL,
    dias_sem_chuva INT NOT NULL,
    gda_total_acumulado FLOAT NOT NULL,
    temp_max_media_c FLOAT NOT NULL,
    temp_min_media_c FLOAT NOT NULL,
    amplitude_termica_media_c FLOAT NOT NULL,
    risco_estresse_hidrico VARCHAR(50) NOT NULL,
    recomendacao_manejo TEXT NOT NULL,
    latitude FLOAT NOT NULL,
    longitude FLOAT NOT NULL,
    processed_at TIMESTAMPTZ DEFAULT now()
);

-- Habilita Row Level Security na tabela kpis_gold
ALTER TABLE public.kpis_gold ENABLE ROW LEVEL SECURITY;

-- Remove políticas permissivas antigas
DROP POLICY IF EXISTS "Leitura autenticada de KPIs Gold" ON public.kpis_gold;
DROP POLICY IF EXISTS "Inserção permitida para serviço ou autenticado" ON public.kpis_gold;
DROP POLICY IF EXISTS "Usuários acessam apenas KPIs de suas próprias fazendas" ON public.kpis_gold;
DROP POLICY IF EXISTS "Service role tem acesso total a kpis_gold" ON public.kpis_gold;

-- POLÍTICA RLS MULTI-TENANT ESTRITA PARA KPIS_GOLD:
-- A Fazenda A NUNCA verá dados da Fazenda B.
-- O usuário autenticado só pode consultar, inserir ou modificar KPIs das fazendas cujo user_id corresponda ao seu auth.uid().
CREATE POLICY "Usuários acessam apenas KPIs de suas próprias fazendas"
ON public.kpis_gold
FOR ALL
TO authenticated
USING (
    farm_id IN (
        SELECT f.id FROM public.fazendas f WHERE f.user_id = auth.uid()
    )
)
WITH CHECK (
    farm_id IN (
        SELECT f.id FROM public.fazendas f WHERE f.user_id = auth.uid()
    )
);

-- Política para service_role (pipelines de ingestão automatizados via Azure / scripts batch)
CREATE POLICY "Service role tem acesso total a kpis_gold"
ON public.kpis_gold
FOR ALL
TO service_role
USING (true)
WITH CHECK (true);

-- Índices de Performance, Espaciais (PostGIS GIST) e Isolamento Multi-Tenant
CREATE INDEX IF NOT EXISTS idx_fazendas_user_id ON public.fazendas(user_id);
CREATE INDEX IF NOT EXISTS idx_fazendas_geom ON public.fazendas USING GIST(geom);
CREATE INDEX IF NOT EXISTS idx_kpis_gold_farm_id ON public.kpis_gold(farm_id);
CREATE INDEX IF NOT EXISTS idx_kpis_gold_processed_at ON public.kpis_gold(processed_at DESC);


-- ==============================================================================
-- 3. TABELA DE AUDITORIA LGPD E GOVERNANÇA: AUDIT_LOGS
-- Rastreabilidade imutável de alterações críticas, exportações e acessos
-- ==============================================================================
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    farm_id UUID REFERENCES public.fazendas(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(50) NOT NULL,
    entity_id VARCHAR(255),
    details JSONB DEFAULT '{}'::jsonb,
    ip_address VARCHAR(45),
    trace_id VARCHAR(64),
    created_at TIMESTAMPTZ DEFAULT now()
);

-- Habilita Row Level Security na tabela audit_logs
ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

-- Remove políticas anteriores caso existam
DROP POLICY IF EXISTS "Usuários consultam apenas seus próprios logs de auditoria" ON public.audit_logs;
DROP POLICY IF EXISTS "Inserção permitida para autenticados e service_role" ON public.audit_logs;
DROP POLICY IF EXISTS "Usuários inserem apenas seus próprios logs de auditoria" ON public.audit_logs;
DROP POLICY IF EXISTS "Service role tem acesso total a audit_logs" ON public.audit_logs;

-- Políticas de RLS estritas para auditoria (impede falsificação de user_id cruzado)
-- 3.1 Operações administrativas e pipelines em background via service_role:
CREATE POLICY "Service role tem acesso total a audit_logs"
ON public.audit_logs
FOR ALL
TO service_role
USING (true)
WITH CHECK (true);

-- 3.2 Leitura isolada por proprietário autenticado (LGPD):
CREATE POLICY "Usuários consultam apenas seus próprios logs de auditoria"
ON public.audit_logs
FOR SELECT
TO authenticated
USING (user_id = auth.uid());

-- 3.3 Inserção restrita ao próprio usuário autenticado (anti-spoofing):
CREATE POLICY "Usuários inserem apenas seus próprios logs de auditoria"
ON public.audit_logs
FOR INSERT
TO authenticated
WITH CHECK (user_id = auth.uid());

-- Índices para consultas de auditoria
CREATE INDEX IF NOT EXISTS idx_audit_logs_user_id ON public.audit_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_farm_id ON public.audit_logs(farm_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON public.audit_logs(action);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created_at ON public.audit_logs(created_at DESC);


-- ==============================================================================
-- 4. TELEMETRIA DE ACESSOS (PAINEL ADMINISTRATIVO) - SITE_VISITS & ADMIN_USERS
-- IP armazenado apenas como hash salgado (LGPD). Leitura restrita a administradores.
-- ==============================================================================
CREATE TABLE IF NOT EXISTS public.admin_users (
    email TEXT PRIMARY KEY
);
ALTER TABLE public.admin_users ENABLE ROW LEVEL SECURITY;
-- Sem políticas para anon/authenticated: tabela gerenciada apenas pelo SQL Editor / service_role.
-- Cadastre o administrador com: INSERT INTO public.admin_users (email) VALUES ('seu@email.com');

CREATE TABLE IF NOT EXISTS public.site_visits (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id VARCHAR(64) NOT NULL,
    event_type VARCHAR(20) NOT NULL CHECK (event_type IN ('visit', 'demo_start', 'login', 'register')),
    user_id UUID,
    user_email VARCHAR(255),
    ip_hash VARCHAR(64),
    user_agent VARCHAR(200),
    referrer VARCHAR(200),
    created_at TIMESTAMPTZ DEFAULT now()
);

ALTER TABLE public.site_visits ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Qualquer visitante registra evento de acesso" ON public.site_visits;
DROP POLICY IF EXISTS "Administradores leem metricas de acesso" ON public.site_visits;
DROP POLICY IF EXISTS "Service role tem acesso total a site_visits" ON public.site_visits;

-- Visitantes (anon) e usuários logados podem apenas INSERIR eventos
CREATE POLICY "Qualquer visitante registra evento de acesso"
ON public.site_visits
FOR INSERT
TO anon, authenticated
WITH CHECK (user_id IS NULL OR user_id = auth.uid());

-- Somente administradores cadastrados em admin_users podem LER
CREATE POLICY "Administradores leem metricas de acesso"
ON public.site_visits
FOR SELECT
TO authenticated
USING (
    EXISTS (
        SELECT 1 FROM public.admin_users a WHERE a.email = (auth.jwt() ->> 'email')
    )
);

CREATE POLICY "Service role tem acesso total a site_visits"
ON public.site_visits
FOR ALL
TO service_role
USING (true)
WITH CHECK (true);

CREATE INDEX IF NOT EXISTS idx_site_visits_created_at ON public.site_visits(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_site_visits_session_id ON public.site_visits(session_id);
