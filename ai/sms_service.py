# ============================================================
# SMS Service for OTP sending
# Uses Twilio for SMS delivery. Falls back to console print
# if credentials are not configured (for demo/testing).
# ============================================================
import random
import os
from datetime import datetime, timedelta


class SMSService:
    def __init__(self):
        self.twilio_client = None
        self.twilio_number = None
        self._init_twilio()

    def _init_twilio(self):
        """Initialize Twilio client if credentials are available."""
        try:
            from twilio.rest import Client
            account_sid = os.environ.get("TWILIO_ACCOUNT_SID")
            auth_token = os.environ.get("TWILIO_AUTH_TOKEN")
            twilio_number = os.environ.get("TWILIO_PHONE_NUMBER")
            
            if account_sid and auth_token and twilio_number:
                self.twilio_client = Client(account_sid, auth_token)
                self.twilio_number = twilio_number
                print("[SMS] Twilio client initialized successfully")
            else:
                print("[SMS] Twilio credentials not found. Using console fallback.")
        except ImportError:
            print("[SMS] Twilio library not installed. Using console fallback.")
        except Exception as e:
            print(f"[SMS] Twilio initialization failed: {e}. Using console fallback.")

    def generate_otp(self, length=6):
        """Generate a random OTP code."""
        return ''.join([str(random.randint(0, 9)) for _ in range(length)])

    def send_otp(self, phone_number, otp_code, user_type="student"):
        """
        Send OTP via SMS or print to console for demo.
        Returns (success, message, otp_id)
        """
        message = f"Your {user_type} password reset OTP is: {otp_code}. Valid for 10 minutes."
        
        if self.twilio_client:
            try:
                # Format phone number (add + if missing)
                if not phone_number.startswith('+'):
                    phone_number = '+' + phone_number
                
                self.twilio_client.messages.create(
                    body=message,
                    from_=self.twilio_number,
                    to=phone_number
                )
                print(f"[SMS] OTP sent to {phone_number}")
                return True, "OTP sent successfully via SMS", None
            except Exception as e:
                print(f"[SMS] Failed to send SMS: {e}")
                return False, f"Failed to send SMS: {str(e)}", None
        else:
            # Console fallback for demo/testing
            print(f"\n{'='*60}")
            print(f"[SMS DEMO MODE] OTP for {phone_number}: {otp_code}")
            print(f"[SMS DEMO MODE] Message: {message}")
            print(f"{'='*60}\n")
            return True, "OTP sent (demo mode -check console)", otp_code

    def is_available(self):
        """Check if SMS service is properly configured."""
        return self.twilio_client is not None


# Global instance
sms_service = SMSService()
