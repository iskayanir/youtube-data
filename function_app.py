import azure.functions as func
import datetime
import json
import logging
from main_yt import mainn
from smarticket_xml_data import import_data_xml
import os

app = func.FunctionApp()


import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

def send_error(html_body):
    SENDER = os.environ["SENDER"]
    DEVELOPER = os.environ["DEVELOPER"]
    SUPERVISOR = os.environ["SUPERVISOR"]
    PASSWORD_BAC = os.environ["PASSWORD_BAC"]
    # כתובות נמענים
    receivers = [DEVELOPER, SUPERVISOR]
    # receivers = [DEVELOPER, SENDER]

    # יצירת ההודעה
    msg = MIMEMultipart("alternative")

    msg["Subject"] = f"ALERT: forcast Auto"
    msg["From"] = SENDER
    msg["To"] = ", ".join(receivers)
    
    # html_body = f"""
    # <html>
    #     <body dir="rtl" style="font-family: Arial; direction: rtl;">
    #     <p><br><br>
    #     התראה: שגיאה בתהליך הכנת הדוח
    #     <br><br>
    #     <br>
        
    #     </p>
    #     </body>
    # </html>
    # """

    msg.attach(MIMEText(html_body, "html"))

    # שליחת המייל דרך Gmail
    server = smtplib.SMTP("smtp.gmail.com", 587)
    server.starttls()
    server.login(SENDER, PASSWORD_BAC)
    server.sendmail(SENDER, receivers, msg.as_string())
    server.quit()
    logging.info("Email sent - error in report .")

def send_email_notification(
    html_body: str,
    subject: str,
    log_message: str,
    is_error: bool = False,
) -> None:
  """שולחת מייל התראה:
  - אם יש שגיאה (is_error=True): למפתח ולמפקח.
  - אם הכל תקין (is_error=False): למפתח ולשולח.
  """
  sender = os.environ.get("SENDER")
  developer = os.environ.get("DEVELOPER")
  supervisor = os.environ.get("SUPERVISOR")
  password_bac = os.environ.get("PASSWORD_BAC")

  if not sender or not password_bac:
    logging.error(
        "משתני הסביבה SENDER או PASSWORD_BAC חסרים; דילוג על שליחת המייל."
    )
    return

  if is_error:
    raw_receivers = [developer, supervisor]
  else:
    raw_receivers = [developer, sender]

  # מסיר כפילויות וערכים ריקים/חסרים תוך שמירה על סדר
  receivers = list(dict.fromkeys(addr.strip() for addr in raw_receivers if addr and addr.strip()))
  if not receivers:
    logging.error("לא נמצאו נמענים תקינים לשליחת המייל; דילוג על שליחה.")
    return

  msg = MIMEMultipart("alternative")
  msg["Subject"] = subject
  msg["From"] = sender
  msg["To"] = ", ".join(receivers)
  msg.attach(MIMEText(html_body, "html", "utf-8"))

  with smtplib.SMTP("smtp.gmail.com", 587) as server:
    server.starttls()
    server.login(sender, password_bac)
    server.sendmail(sender, receivers, msg.as_string())

  if is_error:
    logging.error(log_message)
  else:
    logging.info(log_message)

@app.timer_trigger(
        schedule="0 0 0 * * *",
        # schedule="0 */120  * * * *", 
        # schedule="0 0 */2 * * *",
                   arg_name="myTimer", run_on_startup=False,
              use_monitor=False) 
def insert_data_yt_to_forcast(myTimer: func.TimerRequest) -> None:
    try:
        mainn()
        # כשהכל תקין -> שולח ל-DEVELOPER ו-SENDER
        success_html = """
        <html>
            <body dir="ltr" style="font-family: Arial, sans-serif; direction: ltr;">
                <p>Forecast automation - youtube update has completed successfully.</p>
            </body>
        </html>
        """
        send_email_notification(
            html_body=success_html,
            subject="SUCCESS: forcast Auto",
            log_message="Email sent - report updated successfully.",
            is_error=False,
        )
        logging.info('Python timer trigger function executed successfully.')
    except Exception as e:
        logging.exception(f"mainn failed with error: {e}")
        html_body = f"""
            <html>
                <body dir="rtl" style="font-family: Arial; direction: rtl;">
                <p><br><br>
                    alert: error in forcast automation - youtube
                    error:
                     {e}
                <br><br>
                <br>
                
                </p>
                </body>
            </html>
            """
        # send_error(html_body)
        # כשיש שגיאה -> שולח ל-DEVELOPER ו-SUPERVISOR
        error_html = f"""
              <html>
                  <body dir="ltr" style="font-family: Arial, sans-serif; direction: ltr;">
                      <p>Alert: Forecast automation - youtube update failed.</p>
                      <pre>{e}</pre>
                  </body>
              </html>
              """
        send_email_notification(
            html_body=error_html,
            subject="ALERT: forcast Auto",
            log_message="Email sent - error in report .",
            is_error=True,
        )
        raise  # זורק את השגיאה הלאה כדי ש-Azure יסמן את ה-Invocation כנכשל
    if myTimer.past_due:
        logging.info('The timer is past due!')
    logging.info('Python timer trigger function executed.')




@app.timer_trigger(
        schedule="0 0 */2 * * *", # כל שעתיים
        # schedule="0 */5  * * * *", 
        arg_name="myTimer", 
        run_on_startup=False,
              use_monitor=False) 
def insert_smarticket_xml(myTimer: func.TimerRequest) -> None:
    try:
        import_data_xml()
        # כשהכל תקין -> שולח ל-DEVELOPER ו-SENDER
        success_html = """
        <html>
            <body dir="ltr" style="font-family: Arial, sans-serif; direction: ltr;">
                <p>Forecast automation - tickets update has completed successfully.</p>
            </body>
        </html>
        """
        send_email_notification(
            html_body=success_html,
            subject="SUCCESS: forcast Auto",
            log_message="Email sent - report updated successfully.",
            is_error=False,
        )
        logging.info('Python timer trigger function executed successfully.')
    except Exception as e:
        logging.exception(f"import_data_xml failed with error: {e}")
        html_body = f"""
            <html>
                <body dir="rtl" style="font-family: Arial; direction: rtl;">
                <p><br><br>
                    alert: error in forcast automation - tickets
                    error:
                        {e}
                <br><br>
                <br>
                
                </p>
                </body>
            </html>
            """
        # send_error(html_body)
        error_html = f"""
        <html>
            <body dir="ltr" style="font-family: Arial, sans-serif; direction: ltr;">
                <p>Alert: Forecast automation - tickets update failed.</p>
                <pre>{e}</pre>
            </body>
        </html>
        """
        send_email_notification(
            html_body=error_html,
            subject="ALERT: forcast Auto",
            log_message="Email sent - error in report .",
            is_error=True,
        )
        raise  # זורק את השגיאה הלאה כדי ש-Azure יסמן את ה-Invocation כנכשל
    if myTimer.past_due:
        logging.info('The timer is past due!')
    logging.info('Python timer trigger function executed.')