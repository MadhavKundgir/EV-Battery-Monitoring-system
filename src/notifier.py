import os
import smtplib
import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Dict, Any, Optional
from src.logger import setup_logger

class EmailNotifier:
    """
    Dispatches warning and critical safety email alerts.
    If no SMTP credentials are provided, saves styled HTML email logs locally.
    """
    def __init__(
        self,
        smtp_server: Optional[str] = None,
        smtp_port: Optional[int] = None,
        sender_email: Optional[str] = None,
        sender_password: Optional[str] = None,
        recipient_email: Optional[str] = None
    ):
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.sender_email = sender_email
        self.sender_password = sender_password
        self.recipient_email = recipient_email
        
        self.logger = setup_logger("EmailNotifier")
        
        # Ensure fallback emails folder exists
        self.fallback_dir = os.path.join("data", "sent_emails")
        os.makedirs(self.fallback_dir, exist_ok=True)

    def is_smtp_configured(self) -> bool:
        """
        Returns True if the SMTP fields are fully populated.
        """
        return all([self.smtp_server, self.smtp_port, self.sender_email, self.sender_password, self.recipient_email])

    def send_alert(self, alert: Dict[str, Any], battery_state: Dict[str, Any]) -> bool:
        """
        Sends an email alert. Falls back to writing an HTML file if SMTP isn't configured.
        """
        timestamp = alert.get("timestamp", datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
        severity = alert.get("severity", "Warning").upper()
        parameter = alert.get("parameter", "Unknown")
        message = alert.get("message", "")
        
        # Prepare HTML body
        subject = f"🔋 BMS ALERT [{severity}]: {parameter} Exception Detected!"
        
        html_content = f"""
        <html>
        <head>
            <style>
                body {{ font-family: Arial, sans-serif; background-color: #f4f5f7; color: #333; }}
                .container {{ max-width: 600px; margin: 20px auto; background-color: #ffffff; border-radius: 8px; border: 1px solid #ddd; overflow: hidden; box-shadow: 0 4px 10px rgba(0,0,0,0.05); }}
                .header {{ background-color: { "#ff3d00" if severity == "CRITICAL" else "#ff9100" }; color: white; padding: 20px; text-align: center; }}
                .header h2 {{ margin: 0; }}
                .content {{ padding: 24px; line-height: 1.6; }}
                .alert-desc {{ font-size: 1.1rem; font-weight: bold; color: { "#d32f2f" if severity == "CRITICAL" else "#ef6c00" }; margin-bottom: 20px; }}
                .metrics-table {{ width: 100%; border-collapse: collapse; margin-top: 15px; }}
                .metrics-table th, .metrics-table td {{ border: 1px solid #eee; padding: 10px; text-align: left; }}
                .metrics-table th {{ background-color: #f8f9fa; font-weight: 600; }}
                .footer {{ background-color: #f1f3f5; color: #666; font-size: 0.85rem; padding: 15px; text-align: center; border-top: 1px solid #eee; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h2>BMS Protection Alert</h2>
                </div>
                <div class="content">
                    <p class="alert-desc">{message}</p>
                    <p>The Battery Management System has triggered a safety violation flag. Below is the detailed telemetry report at the time of the event:</p>
                    
                    <table class="metrics-table">
                        <tr>
                            <th>Parameter</th>
                            <th>Value</th>
                        </tr>
                        <tr>
                            <td>Timestamp</td>
                            <td>{timestamp}</td>
                        </tr>
                        <tr>
                            <td>Severity Level</td>
                            <td><strong>{severity}</strong></td>
                        </tr>
                        <tr>
                            <td>Pack Voltage</td>
                            <td>{battery_state.get('voltage', 0.0):.1f} V</td>
                        </tr>
                        <tr>
                            <td>Pack Current</td>
                            <td>{battery_state.get('current', 0.0):.1f} A</td>
                        </tr>
                        <tr>
                            <td>Cell Temperature</td>
                            <td>{battery_state.get('temperature', 0.0):.1f} °C</td>
                        </tr>
                        <tr>
                            <td>State of Charge (SOC)</td>
                            <td>{battery_state.get('soc', 0.0):.1f}%</td>
                        </tr>
                        <tr>
                            <td>State of Health (SOH)</td>
                            <td>{battery_state.get('soh', 0.0):.1f}%</td>
                        </tr>
                        <tr>
                            <td>Estimated Range</td>
                            <td>{battery_state.get('range_km', 0.0):.1f} km</td>
                        </tr>
                    </table>
                    
                    <p style="margin-top: 25px; font-weight: bold; color: red;">Recommended Action: Please inspect the vehicle thermal controls and current loads immediately.</p>
                </div>
                <div class="footer">
                    This is an automated message sent by the EV Battery Management System.<br>
                    © 2026 Advanced EV Systems Lab.
                </div>
            </div>
        </body>
        </html>
        """
        
        # Fallback logging (Mock Mode)
        # Clean file path names
        clean_ts = timestamp.replace(":", "-").replace(" ", "_")
        filename = f"email_{severity}_{parameter}_{clean_ts}.html"
        filepath = os.path.join(self.fallback_dir, filename)
        
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(html_content)
            self.logger.info(f"Mock email alert saved locally at: {filepath}")
        except Exception as e:
            self.logger.error(f"Failed to log mock email output: {e}")

        # Send Real Email if SMTP config is present
        if self.is_smtp_configured():
            try:
                msg = MIMEMultipart('alternative')
                msg['Subject'] = subject
                msg['From'] = self.sender_email
                msg['To'] = self.recipient_email
                
                part_html = MIMEText(html_content, 'html')
                msg.attach(part_html)
                
                with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                    server.starttls()
                    server.login(self.sender_email, self.sender_password)
                    server.sendmail(self.sender_email, self.recipient_email, msg.as_string())
                    
                self.logger.info(f"Email alert successfully dispatched to {self.recipient_email} via SMTP.")
                return True
            except Exception as e:
                self.logger.error(f"Failed to dispatch real SMTP email: {e}")
                return False
                
        return True
