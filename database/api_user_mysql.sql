-- Restricted MySQL user for the web API: can READ everything and change ONLY an anomaly's review fields.
-- 1) Change the password below (letters and numbers only)  2) run this as root in MySQL Workbench.
CREATE USER IF NOT EXISTS 'ugi_api'@'localhost' IDENTIFIED BY 'ChangeThisPassword123';
GRANT SELECT ON urban_green.* TO 'ugi_api'@'localhost';
GRANT UPDATE (status, reviewer_notes) ON urban_green.anomalies TO 'ugi_api'@'localhost';
