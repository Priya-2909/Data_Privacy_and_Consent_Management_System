USE Data_Privacy_and_Consent_Management_System;
GO

SET XACT_ABORT ON;

DECLARE @now DATETIME2 = SYSUTCDATETIME();

BEGIN TRY
    BEGIN TRANSACTION;

    -- Prevent accidental duplicate sample data

    IF EXISTS (SELECT 1 FROM data_principal)
       OR EXISTS (SELECT 1 FROM processing_purpose)
       OR EXISTS (SELECT 1 FROM data_category)
       OR EXISTS (SELECT 1 FROM purpose_data_category)
       OR EXISTS (SELECT 1 FROM retention_policy)
       OR EXISTS (SELECT 1 FROM consent_record)
       OR EXISTS (SELECT 1 FROM personal_data_record)
       OR EXISTS (SELECT 1 FROM rights_request)
    BEGIN
        THROW 50001, 'Sample data requires empty tables.', 1;
    END;


    -- 1. Data Principals (5 records)

    SET IDENTITY_INSERT data_principal ON;

    INSERT INTO data_principal
        (principal_id, full_name, email, registered_at)
    VALUES
        (1, 'Asha', 'asha@example.com', DATEADD(DAY,-500,@now)),
        (2, 'Bala', 'bala@example.com', DATEADD(DAY,-500,@now)),
        (3, 'Charu', 'charu@example.com', DATEADD(DAY,-500,@now)),
        (4, 'Dev', 'dev@example.com', DATEADD(DAY,-500,@now)),
        (5, 'Esha', 'esha@example.com', DATEADD(DAY,-500,@now));

    SET IDENTITY_INSERT data_principal OFF;


    -- 2. Processing Purposes (5 records)

    SET IDENTITY_INSERT processing_purpose ON;

    INSERT INTO processing_purpose
        (purpose_id, purpose_name, description)
    VALUES
        (1, 'Marketing', 'Sending promotional communications'),
        (2, 'Billing', 'Managing payments and invoices'),
        (3, 'Customer Support', 'Resolving customer queries'),
        (4, 'Order Fulfilment', 'Processing and delivering orders'),
        (5, 'Account Management', 'Managing customer accounts');

    SET IDENTITY_INSERT processing_purpose OFF;


    -- 3. Data Categories (5 records)

    SET IDENTITY_INSERT data_category ON;

    INSERT INTO data_category
        (category_id, category_name, description)
    VALUES
        (1, 'Contact Information', 'Email and contact details'),
        (2, 'Identity Information', 'Customer identification details'),
        (3, 'Financial Information', 'Payment-related information'),
        (4, 'Address Information', 'Delivery and residential addresses'),
        (5, 'Transaction Information', 'Order and transaction details');

    SET IDENTITY_INSERT data_category OFF;


    -- 4. Purpose-Category Mapping (10 records)

    INSERT INTO purpose_data_category
        (purpose_id, category_id)
    VALUES
        (1,1),
        (2,3),
        (2,5),
        (3,1),
        (3,5),
        (4,4),
        (4,1),
        (4,5),
        (5,2),
        (5,1);


    -- 5. Retention Policies (5 records)

    INSERT INTO retention_policy
        (purpose_id, retention_days,
         is_legal_retention, legal_reason)
    VALUES
        (1, 90, 0, NULL),
        (2, 365, 1, 'Financial record retention for capstone demonstration'),
        (3, 180, 0, NULL),
        (4, 180, 0, NULL),
        (5, 365, 0, NULL);


    -- 6. Consent Records (15 records)

    INSERT INTO consent_record
        (principal_id, purpose_id, consent_status,
         granted_at, expires_at, withdrawn_at)
    VALUES
        (1,1,'Active',
         DATEADD(DAY,-30,@now), DATEADD(DAY,60,@now), NULL),

        (1,2,'Active',
         DATEADD(DAY,-50,@now), DATEADD(DAY,315,@now), NULL),

        (1,3,'Withdrawn',
         DATEADD(DAY,-90,@now), DATEADD(DAY,90,@now),
         DATEADD(DAY,-10,@now)),

        (2,1,'Withdrawn',
         DATEADD(DAY,-60,@now), DATEADD(DAY,30,@now),
         DATEADD(DAY,-5,@now)),

        (2,4,'Active',
         DATEADD(DAY,-20,@now), DATEADD(DAY,160,@now), NULL),

        (2,5,'Expired',
         DATEADD(DAY,-400,@now), DATEADD(DAY,-35,@now), NULL),

        (3,1,'Expired',
         DATEADD(DAY,-120,@now), DATEADD(DAY,-30,@now), NULL),

        (3,2,'Active',
         DATEADD(DAY,-400,@now), DATEADD(DAY,100,@now), NULL),

        (3,5,'Active',
         DATEADD(DAY,-20,@now), DATEADD(DAY,345,@now), NULL),

        (4,1,'Active',
         DATEADD(DAY,-120,@now), DATEADD(DAY,30,@now), NULL),

        (4,3,'Active',
         DATEADD(DAY,-40,@now), DATEADD(DAY,140,@now), NULL),

        (4,4,'Expired',
         DATEADD(DAY,-250,@now), DATEADD(DAY,-70,@now), NULL),

        (5,2,'Withdrawn',
         DATEADD(DAY,-60,@now), DATEADD(DAY,305,@now),
         DATEADD(DAY,-5,@now)),

        (5,3,'Active',
         DATEADD(DAY,-10,@now), DATEADD(DAY,170,@now), NULL),

        (5,5,'Active',
         DATEADD(DAY,-50,@now), DATEADD(DAY,315,@now), NULL);


    -- 7. Personal Data Records (15 records)

    INSERT INTO personal_data_record
        (principal_id, purpose_id, category_id,
         data_value, collected_at)
    VALUES
        (1,1,1,'asha@example.com', DATEADD(DAY,-25,@now)),
        (1,2,3,'DEMO-PAYMENT-001', DATEADD(DAY,-45,@now)),
        (1,3,5,'DEMO-SUPPORT-001', DATEADD(DAY,-80,@now)),

        (2,1,1,'bala@example.com', DATEADD(DAY,-55,@now)),
        (2,4,4,'Demo Address B', DATEADD(DAY,-15,@now)),
        (2,5,2,'DEMO-IDENTITY-002', DATEADD(DAY,-390,@now)),

        (3,1,1,'charu@example.com', DATEADD(DAY,-110,@now)),
        (3,2,3,'DEMO-PAYMENT-003', DATEADD(DAY,-390,@now)),
        (3,5,2,'DEMO-IDENTITY-003', DATEADD(DAY,-15,@now)),

        (4,1,1,'dev@example.com', DATEADD(DAY,-110,@now)),
        (4,3,5,'DEMO-SUPPORT-004', DATEADD(DAY,-35,@now)),
        (4,4,4,'Demo Address D', DATEADD(DAY,-240,@now)),

        (5,2,3,'DEMO-PAYMENT-005', DATEADD(DAY,-55,@now)),
        (5,3,1,'esha@example.com', DATEADD(DAY,-9,@now)),
        (5,5,2,'DEMO-IDENTITY-005', DATEADD(DAY,-45,@now));


    -- 8. Rights Requests (15 records)

    INSERT INTO rights_request
        (principal_id, request_type, request_status,
         requested_at, completed_at, rejected_at,
         escalated_at, rejection_reason)
    VALUES
        (1,'Access','Completed',
         DATEADD(DAY,-20,@now), DATEADD(DAY,-15,@now),
         NULL, NULL, NULL),

        (1,'Erasure','Rejected',
         DATEADD(DAY,-15,@now), NULL,
         DATEADD(DAY,-14,@now), NULL,
         'Active legal retention policy applies'),

        (1,'Access','InProgress',
         DATEADD(DAY,-3,@now), NULL, NULL, NULL, NULL),

        (2,'Access','Completed',
         DATEADD(DAY,-45,@now), DATEADD(DAY,-20,@now),
         NULL, NULL, NULL),

        (2,'Erasure','Received',
         DATEADD(DAY,-5,@now), NULL, NULL, NULL, NULL),

        (2,'Access','Escalated',
         DATEADD(DAY,-40,@now), NULL, NULL,
         DATEADD(DAY,-9,@now), NULL),

        (3,'Access','Completed',
         DATEADD(DAY,-60,@now), DATEADD(DAY,-20,@now),
         NULL, DATEADD(DAY,-29,@now), NULL),

        (3,'Erasure','InProgress',
         DATEADD(DAY,-4,@now), NULL, NULL, NULL, NULL),

        (3,'Access','Completed',
         DATEADD(DAY,-8,@now), DATEADD(DAY,-6,@now),
         NULL, NULL, NULL),

        (4,'Access','Completed',
         DATEADD(DAY,-20,@now), DATEADD(DAY,-18,@now),
         NULL, NULL, NULL),

        (4,'Erasure','Escalated',
         DATEADD(DAY,-45,@now), NULL, NULL,
         DATEADD(DAY,-14,@now), NULL),

        (4,'Access','Received',
         DATEADD(DAY,-2,@now), NULL, NULL, NULL, NULL),

        (5,'Access','Completed',
         DATEADD(DAY,-20,@now), DATEADD(DAY,-12,@now),
         NULL, NULL, NULL),

        (5,'Erasure','Rejected',
         DATEADD(DAY,-10,@now), NULL,
         DATEADD(DAY,-8,@now), NULL,
         'Financial data is subject to active legal retention'),

        (5,'Access','Received',
         DATEADD(DAY,-1,@now), NULL, NULL, NULL, NULL);


    COMMIT TRANSACTION;

    PRINT 'Sample data inserted successfully.';

END TRY
BEGIN CATCH

    IF @@TRANCOUNT > 0
        ROLLBACK TRANSACTION;

    THROW;

END CATCH;