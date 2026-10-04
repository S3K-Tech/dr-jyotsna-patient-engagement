import os
import psycopg2

db_url = os.environ.get("DATABASE_URL")
if not db_url:
    print("No DATABASE_URL found.")
    exit(1)

conn = psycopg2.connect(db_url)
cursor = conn.cursor()

print("--- Campaign Recipients ---")
cursor.execute("""
SELECT
  cr.patient_id,
  cr.status,
  cr.error_message,
  cr.failed_at,
  p.name,
  p.phone_number,
  p.whatsapp_opt_in,
  p.status as p_status
FROM campaign_recipients cr
JOIN patients p ON p.id = cr.patient_id
WHERE cr.campaign_id = (SELECT id FROM campaigns WHERE name ILIKE '%rhinoplasty%' LIMIT 1);
""")
for row in cursor.fetchall():
    print(row)

print("--- Campaign Details ---")
cursor.execute("""
SELECT
  id,
  name,
  status,
  content_id,
  whatsapp_template_id,
  failure_reason
FROM campaigns
WHERE name ILIKE '%rhinoplasty%';
""")
for row in cursor.fetchall():
    print(row)

cursor.close()
conn.close()
