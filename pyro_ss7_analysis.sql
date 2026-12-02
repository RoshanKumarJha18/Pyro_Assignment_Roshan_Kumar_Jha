-- Pyro Internship Assignment: SS7 / Telecom Signalling
-- Questions 8-12: MySQL 8.0
-- Input sample data is also provided in ota_report_sample.csv.
-- TIMSI is stored as VARCHAR so leading zeroes are preserved.

CREATE DATABASE IF NOT EXISTS pyro_ss7_assignment;
USE pyro_ss7_assignment;

DROP TABLE IF EXISTS OTA_REPORT;

CREATE TABLE OTA_REPORT (
    TIMSI       VARCHAR(20) NOT NULL,
    MSG_SEQ     INT NOT NULL,
    CDT         DATETIME NOT NULL,
    MDT         DATETIME NULL,
    DLR_STATUS  ENUM('DELIVERED', 'FAILED') NOT NULL,
    PRIMARY KEY (TIMSI, MSG_SEQ)
);

INSERT INTO OTA_REPORT (TIMSI, MSG_SEQ, CDT, MDT, DLR_STATUS) VALUES
('001010000000001', 1, '2026-11-01 10:00:00', '2026-11-01 10:00:40', 'DELIVERED'),
('001010000000001', 2, '2026-11-01 10:00:05', '2026-11-01 10:01:30', 'DELIVERED'),
('001010000000002', 1, '2026-11-01 10:02:00', '2026-11-01 10:04:10', 'DELIVERED'),
('001010000000002', 2, '2026-11-01 10:02:10', '2026-11-01 10:06:20', 'DELIVERED'),
('001010000000003', 1, '2026-11-01 10:05:00', '2026-11-01 10:07:00', 'DELIVERED'),
('001010000000003', 2, '2026-11-01 10:05:30', '2026-11-01 10:12:45', 'DELIVERED'),
('001010000000004', 1, '2026-11-01 10:10:00', '2026-11-01 10:22:10', 'DELIVERED'),
('001010000000005', 1, '2026-11-01 10:15:00', '2026-11-01 10:20:00', 'DELIVERED'),
('001010000000005', 2, '2026-11-01 10:15:20', '2026-11-01 10:48:30', 'DELIVERED'),
('001010000000006', 1, '2026-11-01 10:20:00', '2026-11-01 12:05:00', 'DELIVERED'),
('001010000000007', 1, '2026-11-01 10:30:00', '2026-11-01 10:33:00', 'DELIVERED'),
('001010000000008', 1, '2026-11-01 10:40:00', NULL, 'FAILED');

-- Q9. For each TIMSI, calculate time from first CDT to last non-NULL MDT.
-- A TIMSI with no MDT has NULL delivery time.
SELECT
    TIMSI,
    MIN(CDT) AS first_cdt,
    MAX(MDT) AS last_mdt,
    TIMESTAMPDIFF(SECOND, MIN(CDT), MAX(MDT)) AS delivery_seconds,
    ROUND(TIMESTAMPDIFF(SECOND, MIN(CDT), MAX(MDT)) / 60.0, 2) AS delivery_minutes
FROM OTA_REPORT
GROUP BY TIMSI
ORDER BY TIMSI;

-- Q10. Slot table. Boundaries are [0,5), [5,10), [10,15), [15,60), [60,+inf).
-- Only TIMSIs with at least one DELIVERED row and a known final MDT are included.
WITH per_timsi AS (
    SELECT
        TIMSI,
        MIN(CDT) AS first_cdt,
        MAX(MDT) AS last_mdt,
        MAX(CASE WHEN DLR_STATUS = 'DELIVERED' THEN 1 ELSE 0 END) AS has_delivery
    FROM OTA_REPORT
    GROUP BY TIMSI
),
delivered AS (
    SELECT
        TIMSI,
        TIMESTAMPDIFF(SECOND, first_cdt, last_mdt) AS delivery_seconds
    FROM per_timsi
    WHERE has_delivery = 1 AND last_mdt IS NOT NULL
),
bucketed AS (
    SELECT
        CASE
            WHEN delivery_seconds < 300 THEN '0-5 min'
            WHEN delivery_seconds < 600 THEN '5-10 min'
            WHEN delivery_seconds < 900 THEN '10-15 min'
            WHEN delivery_seconds < 3600 THEN '15-60 min'
            ELSE 'over 60 min'
        END AS slot,
        CASE
            WHEN delivery_seconds < 300 THEN 1
            WHEN delivery_seconds < 600 THEN 2
            WHEN delivery_seconds < 900 THEN 3
            WHEN delivery_seconds < 3600 THEN 4
            ELSE 5
        END AS slot_order
    FROM delivered
),
slot_counts AS (
    SELECT slot, slot_order, COUNT(*) AS timsi_count
    FROM bucketed
    GROUP BY slot, slot_order
),
with_percent AS (
    SELECT
        slot,
        slot_order,
        timsi_count,
        ROUND(100.0 * timsi_count / SUM(timsi_count) OVER (), 2) AS percentage
    FROM slot_counts
)
SELECT
    slot,
    timsi_count,
    percentage,
    ROUND(
        100.0 * SUM(timsi_count) OVER (ORDER BY slot_order)
        / SUM(timsi_count) OVER (),
        2
    ) AS cumulative_percentage
FROM with_percent
ORDER BY slot_order;

-- Q11. TIMSIs that were never delivered (no row with DELIVERED status).
SELECT TIMSI
FROM OTA_REPORT
GROUP BY TIMSI
HAVING MAX(CASE WHEN DLR_STATUS = 'DELIVERED' THEN 1 ELSE 0 END) = 0
ORDER BY TIMSI;

-- Q12. TIMESTAMPDIFF(SECOND, ...) keeps sub-minute detail and avoids rounding down
-- whole minutes. We convert seconds to minutes only after calculating the exact
-- whole-second duration. NULL MDT values naturally produce NULL durations.
