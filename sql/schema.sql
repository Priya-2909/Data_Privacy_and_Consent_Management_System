CREATE DATABASE Data_Privacy_and_Consent_Management_System;
GO

USE Data_Privacy_and_Consent_Management_System;
GO


-- 1. Data Principal

CREATE TABLE data_principal (
    principal_id INT IDENTITY(1,1) PRIMARY KEY,
    full_name NVARCHAR(100),
    email NVARCHAR(255),
    registered_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    erased_at DATETIME2,

    CHECK (
        (erased_at IS NULL AND full_name IS NOT NULL AND email IS NOT NULL)
        OR
        (erased_at IS NOT NULL AND full_name IS NULL AND email IS NULL)
    ),

    CHECK (erased_at IS NULL OR erased_at >= registered_at)
);


-- 2. Processing Purpose

CREATE TABLE processing_purpose (
    purpose_id INT IDENTITY(1,1) PRIMARY KEY,
    purpose_name NVARCHAR(100) NOT NULL UNIQUE,
    description NVARCHAR(500) NOT NULL
);


-- 3. Data Category

CREATE TABLE data_category (
    category_id INT IDENTITY(1,1) PRIMARY KEY,
    category_name NVARCHAR(100) NOT NULL UNIQUE,
    description NVARCHAR(500) NOT NULL
);


-- 4. Purpose Data Category (Junction Table)

CREATE TABLE purpose_data_category (
    purpose_id INT NOT NULL,
    category_id INT NOT NULL,

    PRIMARY KEY (purpose_id, category_id),

    FOREIGN KEY (purpose_id)
        REFERENCES processing_purpose(purpose_id),

    FOREIGN KEY (category_id)
        REFERENCES data_category(category_id)
);


-- 5. Consent Record

CREATE TABLE consent_record (
    consent_id INT IDENTITY(1,1) PRIMARY KEY,
    principal_id INT NOT NULL,
    purpose_id INT NOT NULL,
    consent_status VARCHAR(20) NOT NULL DEFAULT 'Active',
    granted_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    expires_at DATETIME2 NOT NULL,
    withdrawn_at DATETIME2,

    FOREIGN KEY (principal_id)
        REFERENCES data_principal(principal_id),

    FOREIGN KEY (purpose_id)
        REFERENCES processing_purpose(purpose_id),

    CHECK (consent_status IN ('Active', 'Withdrawn', 'Expired')),

    CHECK (expires_at > granted_at),

    CHECK (
        (consent_status = 'Withdrawn' AND withdrawn_at IS NOT NULL)
        OR
        (consent_status IN ('Active', 'Expired') AND withdrawn_at IS NULL)
    ),

    CHECK (withdrawn_at IS NULL OR withdrawn_at >= granted_at)
);


-- 6. Rights Request

CREATE TABLE rights_request (
    request_id INT IDENTITY(1,1) PRIMARY KEY,
    principal_id INT NOT NULL,
    request_type VARCHAR(20) NOT NULL,
    request_status VARCHAR(20) NOT NULL DEFAULT 'Received',
    requested_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    due_at AS DATEADD(DAY, 30, requested_at) PERSISTED,
    completed_at DATETIME2,
    rejected_at DATETIME2,
    escalated_at DATETIME2,
    rejection_reason NVARCHAR(500),

    FOREIGN KEY (principal_id)
        REFERENCES data_principal(principal_id),

    CHECK (request_type IN ('Access', 'Erasure')),

    CHECK (request_status IN (
        'Received',
        'InProgress',
        'Completed',
        'Rejected',
        'Escalated'
    )),

    CHECK (
        (request_status = 'Completed'
         AND completed_at IS NOT NULL
         AND rejected_at IS NULL
         AND rejection_reason IS NULL)
        OR
        (request_status = 'Rejected'
         AND rejected_at IS NOT NULL
         AND rejection_reason IS NOT NULL
         AND LEN(LTRIM(RTRIM(rejection_reason))) > 0
         AND completed_at IS NULL)
        OR
        (request_status IN ('Received', 'InProgress', 'Escalated')
         AND completed_at IS NULL
         AND rejected_at IS NULL
         AND rejection_reason IS NULL)
    ),

    CHECK (completed_at IS NULL OR completed_at >= requested_at),

    CHECK (rejected_at IS NULL OR rejected_at >= requested_at),

    CHECK (escalated_at IS NULL OR escalated_at > due_at),

    CHECK (request_status <> 'Escalated' OR escalated_at IS NOT NULL)
);


-- 7. Retention Policy

CREATE TABLE retention_policy (
    policy_id INT IDENTITY(1,1) PRIMARY KEY,
    purpose_id INT NOT NULL UNIQUE,
    retention_days INT NOT NULL,
    is_legal_retention BIT NOT NULL DEFAULT 0,
    legal_reason NVARCHAR(500),

    FOREIGN KEY (purpose_id)
        REFERENCES processing_purpose(purpose_id),

    CHECK (retention_days > 0),

    CHECK (
        is_legal_retention = 0
        OR
        (legal_reason IS NOT NULL
         AND LEN(LTRIM(RTRIM(legal_reason))) > 0)
    )
);


-- 8. Personal Data Record

CREATE TABLE personal_data_record (
    record_id INT IDENTITY(1,1) PRIMARY KEY,
    principal_id INT NOT NULL,
    purpose_id INT NOT NULL,
    category_id INT NOT NULL,
    data_value NVARCHAR(500),
    collected_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    erased_at DATETIME2,

    FOREIGN KEY (principal_id)
        REFERENCES data_principal(principal_id),

    FOREIGN KEY (purpose_id, category_id)
        REFERENCES purpose_data_category(purpose_id, category_id),

    FOREIGN KEY (purpose_id)
        REFERENCES retention_policy(purpose_id),

    CHECK (
        (erased_at IS NULL AND data_value IS NOT NULL)
        OR
        (erased_at IS NOT NULL AND data_value IS NULL)
    ),

    CHECK (erased_at IS NULL OR erased_at >= collected_at)
);


-- Unique email for non-erased customers

CREATE UNIQUE INDEX UX_data_principal_email
ON data_principal(email)
WHERE email IS NOT NULL;


-- Prevent multiple active consents for the same customer and purpose

CREATE UNIQUE INDEX UX_active_consent
ON consent_record(principal_id, purpose_id)
WHERE consent_status = 'Active';