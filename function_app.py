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



@app.timer_trigger(
        schedule="0 0 0 * * *",
        # schedule="0 */120  * * * *", 
        # schedule="0 0 */2 * * *",
                   arg_name="myTimer", run_on_startup=False,
              use_monitor=False) 
def insert_data_yt_to_forcast(myTimer: func.TimerRequest) -> None:
    try:
        mainn()
        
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
        send_error(html_body)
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
        send_error(html_body)
        raise  # זורק את השגיאה הלאה כדי ש-Azure יסמן את ה-Invocation כנכשל
    if myTimer.past_due:
        logging.info('The timer is past due!')
    logging.info('Python timer trigger function executed.')