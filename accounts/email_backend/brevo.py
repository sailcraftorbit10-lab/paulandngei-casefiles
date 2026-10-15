import requests
from django.core.mail.backends.base import BaseEmailBackend
from django.conf import settings


class BrevoAPIBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        sent_count = 0
        api_key = settings.BREVO_API_KEY
        url = "https://api.brevo.com/v3/smtp/email"

        for message in email_messages:
            from_email = message.from_email or settings.DEFAULT_FROM_EMAIL
            payload = {
                "sender": {"email": self._extract_email(from_email), "name": self._extract_name(from_email)},
                "to": [{"email": addr} for addr in message.to],
                "subject": message.subject,
                "textContent": message.body,
            }
            headers = {
                "accept": "application/json",
                "api-key": api_key,
                "content-type": "application/json",
            }
            try:
                response = requests.post(url, json=payload, headers=headers, timeout=15)
                if response.status_code in (200, 201):
                    sent_count += 1
                elif not self.fail_silently:
                    raise Exception(f"Brevo API error: {response.status_code} {response.text}")
            except Exception:
                if not self.fail_silently:
                    raise

        return sent_count

    def _extract_email(self, from_email):
        if "<" in from_email and ">" in from_email:
            return from_email.split("<")[1].split(">")[0].strip()
        return from_email.strip()

    def _extract_name(self, from_email):
        if "<" in from_email:
            return from_email.split("<")[0].strip()
        return ""
