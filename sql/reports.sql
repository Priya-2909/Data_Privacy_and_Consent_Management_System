USE Data_Privacy_and_Consent_Management_System;
GO


-- R1: Consent Rate per Purpose

SELECT
    p.purpose_id,
    p.purpose_name,
    COUNT(DISTINCT dp.principal_id) AS valid_consent_count,
    t.total_principals,

    CAST(
        100.0 * COUNT(DISTINCT dp.principal_id)
        / NULLIF(t.total_principals, 0)
        AS DECIMAL(5,2)
    ) AS consent_rate_percentage

FROM processing_purpose p

LEFT JOIN consent_record cr
    ON p.purpose_id = cr.purpose_id
    AND cr.consent_status = 'Active'
    AND cr.granted_at <= SYSUTCDATETIME()
    AND cr.expires_at > SYSUTCDATETIME()

LEFT JOIN data_principal dp
    ON cr.principal_id = dp.principal_id
    AND dp.erased_at IS NULL

CROSS JOIN (
    SELECT COUNT(*) AS total_principals
    FROM data_principal
    WHERE erased_at IS NULL
) t

GROUP BY
    p.purpose_id,
    p.purpose_name,
    t.total_principals

ORDER BY p.purpose_id;
GO


-- R2: Rights Requests Completed Within Deadline

SELECT
    request_id,
    principal_id,
    request_type,
    requested_at,
    due_at,
    completed_at,
    request_status

FROM rights_request

WHERE request_status = 'Completed'
    AND completed_at <= due_at

ORDER BY request_id;
GO


-- SQL View: Records Past Their Retention Period

CREATE OR ALTER VIEW vw_past_retention_records
AS

SELECT
    dr.record_id,
    dr.principal_id,
    p.purpose_name,
    dc.category_name,
    dr.collected_at,
    rp.retention_days,

    DATEADD(
        DAY,
        rp.retention_days,
        dr.collected_at
    ) AS retention_end_at,

    rp.is_legal_retention

FROM personal_data_record dr

INNER JOIN processing_purpose p
    ON dr.purpose_id = p.purpose_id

INNER JOIN data_category dc
    ON dr.category_id = dc.category_id

INNER JOIN retention_policy rp
    ON dr.purpose_id = rp.purpose_id

WHERE dr.erased_at IS NULL
    AND DATEADD(
        DAY,
        rp.retention_days,
        dr.collected_at
    ) <= SYSUTCDATETIME();
GO


-- R3: Records Past Their Retention Period

SELECT *
FROM vw_past_retention_records
ORDER BY retention_end_at;
GO