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

SELECT
  id,
  name,
  status,
  content_id,
  whatsapp_template_id,
  failure_reason
FROM campaigns
WHERE name ILIKE '%rhinoplasty%';
