import requests
import xmltodict
import pandas as pd
# from google.colab import userdata
import os

TOKEN_XML = os.environ["TOKEN_XML"]

# 1. הגדרת טווח התאריכים המבוקש (YYYY-MM-DD)
date_from = "2026-11-10"
date_to   = "2026-11-15"

# 2. שליחה עם Bearer Token ב-Headers
headers = {
    "Authorization": f"Bearer {TOKEN_XML}",
    "Accept": "application/xml, text/xml, */*"
}

INTEGRATION_URL = (
    f"https://bac.smarticket.co.il:8443/api/custom/bac/website_integration"
    f"?format=xml&from={date_from}&to={date_to}"
)

response = requests.get(INTEGRATION_URL, headers=headers)
response.encoding = 'utf-8'

if response.status_code == 200:
    raw_dict = xmltodict.parse(response.text)
    root_key = list(raw_dict.keys())[0]
    content = raw_dict[root_key].get('result', raw_dict[root_key])
    
    events = content.get('event', content.get('item', []))
    if isinstance(events, dict):
        events = [events]
        
    df_tickets = pd.DataFrame(events)
    
    # 3. המרת תאריכים ל-datetime
    df_tickets['start_dt'] = pd.to_datetime(
        df_tickets['start'], 
        format='%d/%m/%Y %H:%M', 
        errors='coerce'
    )
    
    # 4. סינון כפול:
    # א. רק אירועים שמתחילים בתוך הטווח המבוקש
    # ב. ניפוי אירועים שמסתיימים בשנת 9999 (קטלוגים ומוצרים מתמשכים)
    mask_start = (df_tickets['start_dt'] >= date_from) & (df_tickets['start_dt'] <= f"{date_to} 23:59:59")
    
    # בדיקת שדה end (מוודא שאינו מכיל את השנה 9999)
    if 'end' in df_tickets.columns:
        mask_not_catalog = ~df_tickets['end'].astype(str).str.contains('9999', na=False)
    elif 'website_availability_end' in df_tickets.columns:
        mask_not_catalog = ~df_tickets['website_availability_end'].astype(str).str.contains('9999', na=False)
    else:
        mask_not_catalog = True
        
    df_clean = df_tickets[mask_start & mask_not_catalog].sort_values(by='start_dt').copy()
    
    print(f"סה\"כ אירועים מדויקים בטווח (ללא קטלוגים): {len(df_clean)}")
    
    # עמודות להצגה
    desired_cols = [
        'id', 'name', 'start', 'system_available_tickets_counter', 
        'active_tickets_count', 'reserved_tickets_count', 
        'system_left_tickets_count', 'entered_tickets_count'
    ]
    cols_to_show = [c for c in desired_cols if c in df_clean.columns]
    
    # display(df_clean[cols_to_show])

else:
    print(f"שגיאה {response.status_code}: {response.text[:200]}")
