-- 1. Utilizadores da Clínica (Staff / Médicos / Receção)
CREATE TABLE staff_users (
    id VARCHAR(100) PRIMARY KEY,
    auth_subject VARCHAR(255),
    display_name VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 2. Contactos / Clientes
CREATE TABLE contacts (
    id VARCHAR(100) PRIMARY KEY,
    display_name VARCHAR(255),
    phone VARCHAR(50),
    email VARCHAR(255),
    citizen_card VARCHAR(50),
    address TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    archived_at TIMESTAMP WITH TIME ZONE
);

-- 3. Serviços Disponíveis na Clínica
CREATE TABLE services (
    id VARCHAR(100) PRIMARY KEY,
    code VARCHAR(50) NOT NULL,
    label VARCHAR(255) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE
);

-- 4. Fases do Funil de Vendas / Pipeline
CREATE TABLE pipeline_stages (
    id VARCHAR(100) PRIMARY KEY,
    code VARCHAR(50) NOT NULL,
    label VARCHAR(255) NOT NULL,
    position INTEGER NOT NULL,
    is_terminal BOOLEAN DEFAULT FALSE
);

-- 5. Oportunidades / Leads de Venda
CREATE TABLE opportunities (
    id VARCHAR(100) PRIMARY KEY,
    source VARCHAR(100) NOT NULL,
    pipeline_stage_id VARCHAR(100) NOT NULL REFERENCES pipeline_stages(id) ON DELETE RESTRICT,
    service_id VARCHAR(100) REFERENCES services(id) ON DELETE SET NULL,
    staff_user_id VARCHAR(100) REFERENCES staff_users(id) ON DELETE SET NULL,
    contact_id VARCHAR(100) NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    version INTEGER DEFAULT 1,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- 6. Submissões do Formulário da Landing Page
CREATE TABLE lead_submissions (
    id VARCHAR(100) PRIMARY KEY,
    source VARCHAR(100) NOT NULL,
    source_form VARCHAR(100) NOT NULL,
    idempotency_key VARCHAR(100) UNIQUE NOT NULL,
    submitted_name VARCHAR(255),
    submitted_phone VARCHAR(50),
    submitted_email VARCHAR(255),
    state VARCHAR(50) NOT NULL,
    received_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    contact_id VARCHAR(100) REFERENCES contacts(id) ON DELETE SET NULL,
    opportunity_id VARCHAR(100) REFERENCES opportunities(id) ON DELETE SET NULL
);

-- 7. Calendários Sincronizados (Google Calendar)
CREATE TABLE calendars (
    id VARCHAR(100) PRIMARY KEY,
    google_calendar_id VARCHAR(255) NOT NULL,
    label VARCHAR(255) NOT NULL,
    time_zone VARCHAR(50) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE
);

-- 8. Consultas / Marcações
CREATE TABLE appointments (
    id VARCHAR(100) PRIMARY KEY,
    google_event_id VARCHAR(255),
    starts_at TIMESTAMP WITH TIME ZONE NOT NULL,
    ends_at TIMESTAMP WITH TIME ZONE NOT NULL,
    booking_state VARCHAR(50) NOT NULL,
    sync_state VARCHAR(50) NOT NULL,
    service_id VARCHAR(100) REFERENCES services(id) ON DELETE SET NULL,
    staff_user_id VARCHAR(100) REFERENCES staff_users(id) ON DELETE SET NULL,
    contact_id VARCHAR(100) NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
    calendar_id VARCHAR(100) REFERENCES calendars(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);