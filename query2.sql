SELECT
  cr.patient_id,
  cr.status,
  cr.error_message,
  cr.failed_at,
  p.name,
  p.phone_number,
  p.status as p_status
FROM campaign_recipients cr
JOIN patients p ON p.id = cr.patient_id
WHERE cr.campaign_id = '1a369e38-e6ba-4c87-8ca0-50d91f463a1b';

SELECT
  id,
  name,
  status,
  content_id,
  whatsapp_template_id,
  failure_reason
FROM campaigns
WHERE id = '1a369e38-e6ba-4c87-8ca0-50d91f463a1b';
