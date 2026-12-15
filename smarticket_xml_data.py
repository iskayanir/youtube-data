import os
import pandas as pd
import requests
import xmltodict

from google.oauth2 import service_account

from datetime import datetime, timedelta

import logging
import json
import gspread

import numpy as np


def filter_df_by_date_range(df, start_date, end_date):
    """
    מסנן את הדאטהפריים לפי טווח תאריכים.

    פרמטרים:
    - df: DataFrame עם עמודת 'תאריך האירוע /השידור' בפורמט dd/mm/yyyy
    - start_date: מחרוזת בפורמט yyyy-mm-dd
    - end_date: מחרוזת בפורמט yyyy-mm-dd

    מחזיר:
    - DataFrame מסונן עם שורות בטווח התאריכים
    """
    df_copy = df.copy()
    df_copy['תאריך האירוע /השידור'] = pd.to_datetime(df_copy['תאריך האירוע /השידור'], format='mixed', dayfirst=True)

    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")

    filtered_df = df_copy[
        (df_copy['תאריך האירוע /השידור'] >= start_dt) &
        (df_copy['תאריך האירוע /השידור'] <= end_dt)
    ]

    return filtered_df


def get_authorized_gspread(service_account_info, scopes, user_to_impersonate):
    """חיבור gspread באמצעות מילון הרשאות והתחזות"""
    base_creds = service_account.Credentials.from_service_account_info(
        service_account_info,
        scopes=scopes
    )
    creds = base_creds.with_subject(user_to_impersonate)
    return gspread.authorize(creds)


def read_forcast_2027(SERVICE_ACCOUNT_INFO, SCOPES, USER_TO_IMPERSONATE, FILE_ID_FORCAST_2027):
    # 1. חיבור באמצעות התחזות וסקופ Sheets בלבד
    gc = get_authorized_gspread(SERVICE_ACCOUNT_INFO, SCOPES, USER_TO_IMPERSONATE)
    sh = gc.open_by_key(FILE_ID_FORCAST_2027)
    worksheet = sh.get_worksheet(0)

    # 2. שליפת הנתונים ישירות דרך Sheets API (ללא צורך ב-Drive API)
    all_values = worksheet.get_all_values()
    if not all_values or len(all_values) < 2:
        return pd.DataFrame()

    headers = [str(h).strip().replace('\n', ' ') for h in all_values[1]]
    data_rows = all_values[2:]
    
    df = pd.DataFrame(data_rows, columns=headers)

    columns_to_keep = [
        "תאריך האירוע /השידור",
        "שעת האירוע",
        "שעת סיום האירוע",
        "שם האירוע/פרוייקט",
        "תת קטגוריה",
        "שידור",
        "שמות המשתתפים באירוע",
        "סוג פעילות",
        "יום",
        # עמודות הנתונים המקוריות מהגיליון:
        "קוד אירוע לאתר",
        "מכסת כרטיסים", 
        "כרטיסים שניקנו",
        "כרטיסים שמורים",
        "כרטיסים שתוקפו"
    ]

    # שמירה על עמודות שקיימות בגיליון מתוך הרשימה
    existing_cols = [c for c in columns_to_keep if c in df.columns]
    df = df[existing_cols]

    if 'שידור' in df.columns:
        df['שידור'] = df['שידור'].astype(str).str.strip()
    if 'סוג פעילות' in df.columns:
        df['סוג פעילות'] = df['סוג פעילות'].astype(str).str.strip()

    # # סינון הנתונים
    # target_types = [
    # "אירוע בבית אבי חי",
    # "אירוע/פעילות מחוץ לבית אבי חי",
    # ]
    # filtered_df = df[df["סוג פעילות"].isin(target_types)].copy()

    # סינון לפי קוד אירוע לאתר: רק שורות עם ערך ממשי (לא ריק ולא NaN)
    event_code_col = "קוד אירוע לאתר"
    if event_code_col in df.columns:
        event_codes = df[event_code_col].fillna("").astype(str).str.strip()
        df[event_code_col] = event_codes
        filtered_df = df[event_codes.ne("") & event_codes.str.lower().ne("nan")].copy()
    else:
        filtered_df = df.copy()

    if 'תאריך האירוע /השידור' in filtered_df.columns:
        filtered_df['תאריך האירוע /השידור'] = filtered_df['תאריך האירוע /השידור'].astype('object')
    ticket_cols = [
        "מכסת כרטיסים",
        "כרטיסים שניקנו",
        "כרטיסים שמורים",
        "כרטיסים שתוקפו",
    ]
    for col in ticket_cols:
        if col in filtered_df.columns:
            # מנקים פסיקים/רווחים אם יש וממירים ל-Int64 תומך ערכים חסרים
            cleaned = (
                filtered_df[col]
                .astype(str)
                .str.replace(",", "", regex=False)
                .str.strip()
            )
            numeric_vals = pd.to_numeric(cleaned, errors="coerce")
            filtered_df[col] = numeric_vals.round().astype("Int64")


    return filtered_df



def get_tickets_df_xml(date_from, date_to, token: str | None = None) -> pd.DataFrame:
  """מושכת נתוני כרטיסים ואירועים מהיום ועד חודשיים קדימה ומחזירה DataFrame מסונן."""
  if token is None:
    token = os.environ.get("TOKEN_XML")

  headers = {
      "Authorization": f"Bearer {token}",
      "Accept": "application/xml, text/xml, */*",
  }

  integration_url = (
      "https://bac.smarticket.co.il:8443/api/custom/bac/website_integration"
      f"?format=xml&from={date_from}&to={date_to}"
  )

  response = requests.get(integration_url, headers=headers)
  response.encoding = "utf-8"

  if response.status_code != 200:
    print(f"error {response.status_code}: {response.text[:200]}")
    return pd.DataFrame()

  raw_dict = xmltodict.parse(response.text)
  root_key = list(raw_dict.keys())[0]
  content = raw_dict[root_key].get("result", raw_dict[root_key])

  events = content.get("event", content.get("item", []))
  if not events:
    print(f"No events found between {date_from} and {date_to}.")
    return pd.DataFrame()
  if isinstance(events, dict):
    events = [events]

  df_tickets = pd.DataFrame(events)
  if df_tickets.empty or "start" not in df_tickets.columns:
    return pd.DataFrame()

  df_tickets["start_dt"] = pd.to_datetime(
      df_tickets["start"], format="%d/%m/%Y %H:%M", errors="coerce"
  )

  # mask_start = (df_tickets["start_dt"] >= date_from) & (
  #     df_tickets["start_dt"] <= f"{date_to} 23:59:59"
  # )
  start_bound = pd.to_datetime(date_from)
  end_bound = pd.to_datetime(f"{date_to} 23:59:59")
  mask_start = (df_tickets["start_dt"] >= start_bound) & (
      df_tickets["start_dt"] <= end_bound
  )

  if "end" in df_tickets.columns:
    mask_not_catalog = ~df_tickets["end"].astype(str).str.contains(
        "9999", na=False
    )
  elif "website_availability_end" in df_tickets.columns:
    mask_not_catalog = ~df_tickets["website_availability_end"].astype(
        str
    ).str.contains("9999", na=False)
  else:
    mask_not_catalog = True

  df_clean = (
      df_tickets[mask_start & mask_not_catalog]
      .sort_values(by="start_dt")
      .reset_index(drop=True)
  )

  print(
    f"Total exact events in range ({date_from} to {date_to}, excluding"
    f" catalogs): {len(df_clean)}"
)
  return df_clean


def update_ticket_stats(
    forcast: pd.DataFrame,
    xml_df: pd.DataFrame,
    return_not_found: bool = False,
) -> pd.DataFrame | tuple[pd.DataFrame, pd.DataFrame]:
  """מעדכנת את נתוני הכרטיסים בטבלת forcast מתוך xml_df לפי התאמת קוד אירוע ל-id.

  חישובים ועדכונים לכל אירוע תואם:
  - 'מכסת כרטיסים' <- system_available_tickets_counter
  - 'כרטיסים שמורים' <- reserved_tickets_count
  - 'כרטיסים שניקנו' <- active_tickets_count - reserved_tickets_count
  - 'כרטיסים שתוקפו' <- entered_tickets_count
  """
  updated_forcast = forcast.copy()
  empty_not_found = pd.DataFrame(columns=updated_forcast.columns)

  target_ticket_cols = [
      "מכסת כרטיסים",
      "כרטיסים שמורים",
      "כרטיסים שניקנו",
      "כרטיסים שתוקפו",
  ]
  for col in target_ticket_cols:
    if col in updated_forcast.columns:
      cleaned = (
          updated_forcast[col]
          .astype(str)
          .str.replace(",", "", regex=False)
          .str.strip()
      )
      updated_forcast[col] = (
          pd.to_numeric(cleaned, errors="coerce").round().astype("Int64")
      )

  if updated_forcast.empty or xml_df is None or xml_df.empty:
    logging.warning(
        "One of the DataFrames is empty; returning forecast copy unchanged."
    )
    print(
        "Update summary: 0 rows updated | Not found in XML: 0 rows | Skipped"
        " (missing event ID): 0 rows"
    )
    return (
        (updated_forcast, empty_not_found)
        if return_not_found
        else updated_forcast
    )

  if "קוד אירוע לאתר" not in updated_forcast.columns:
    logging.warning("Column 'קוד אירוע לאתר' is missing from forcast.")
    print("Update summary: Column 'code eirua laatar' is missing from forcast.")
    return (
        (updated_forcast, empty_not_found)
        if return_not_found
        else updated_forcast
    )

  xml_lookup = xml_df.copy()
  xml_lookup["_id_key"] = xml_lookup["id"].astype(str).str.strip()
  xml_lookup = xml_lookup.drop_duplicates(
      subset=["_id_key"], keep="first"
  ).set_index("_id_key")

  updated_count = 0
  not_found_count = 0
  missing_code_count = 0
  not_found_rows = []

  for index, row in updated_forcast.iterrows():
    event_code_raw = row.get("קוד אירוע לאתר")
    code_str = "" if pd.isna(event_code_raw) else str(event_code_raw).strip()

    if pd.isna(event_code_raw) or code_str.upper() in ("", "NAN", "NONE", "X"):
      missing_code_count += 1
      continue

    event_key = code_str

    # if event_key in xml_lookup.index:
      
    #   xml_row = xml_lookup.loc[event_key]

    #   quota = pd.to_numeric(
    #       xml_row.get("system_available_tickets_counter"), errors="coerce"
    #   )
    #   active = pd.to_numeric(
    #       xml_row.get("active_tickets_count"), errors="coerce"
    #   )
    #   reserved = pd.to_numeric(
    #       xml_row.get("reserved_tickets_count"), errors="coerce"
    #   )
    #   entered = pd.to_numeric(
    #       xml_row.get("entered_tickets_count"), errors="coerce"
    #   )

    #   if pd.notna(quota):
    #     updated_forcast.at[index, "מכסת כרטיסים"] = quota

    #   if pd.notna(reserved):
    #     updated_forcast.at[index, "כרטיסים שמורים"] = reserved

    #   if pd.notna(active) and pd.notna(reserved):
    #     updated_forcast.at[index, "כרטיסים שניקנו"] = active - reserved
    #   elif pd.notna(active):
    #     updated_forcast.at[index, "כרטיסים שניקנו"] = active

    #   if pd.notna(entered):
    #     updated_forcast.at[index, "כרטיסים שתוקפו"] = entered

    #   updated_count += 1
    #   logging.info(f"Updated row {index} (event id: {event_key})")
    if event_key in xml_lookup.index:
      xml_row = xml_lookup.loc[event_key]

      quota = pd.to_numeric(
          xml_row.get("system_available_tickets_counter"), errors="coerce"
      )
      active = pd.to_numeric(
          xml_row.get("active_tickets_count"), errors="coerce"
      )
      reserved = pd.to_numeric(
          xml_row.get("reserved_tickets_count"), errors="coerce"
      )
      entered = pd.to_numeric(
          xml_row.get("entered_tickets_count"), errors="coerce"
      )

      if pd.notna(quota):
        updated_forcast.at[index, "מכסת כרטיסים"] = int(round(quota))

      if pd.notna(reserved):
        updated_forcast.at[index, "כרטיסים שמורים"] = int(round(reserved))

      if pd.notna(active) and pd.notna(reserved):
        updated_forcast.at[index, "כרטיסים שניקנו"] = int(
            round(active - reserved)
        )
      elif pd.notna(active):
        updated_forcast.at[index, "כרטיסים שניקנו"] = int(round(active))

      if pd.notna(entered):
        updated_forcast.at[index, "כרטיסים שתוקפו"] = int(round(entered))

      updated_count += 1
      logging.info(f"Updated row {index} (event id: {event_key})")
    else:
      not_found_count += 1
      not_found_rows.append(row)
      sheet_row = index + 3
      logging.info(
          f"Row {sheet_row}: Event id '{event_key}' not found in xml_df"
      )

  print(
      f"Update summary: {updated_count} rows updated | "
      f"Not found in XML: {not_found_count} rows | "
      f"Skipped (missing event ID): {missing_code_count} rows"
  )

  not_found_df = (
      pd.DataFrame(not_found_rows).reset_index(drop=True)
      if not_found_rows
      else empty_not_found
  )

  if not not_found_df.empty:
    cols_to_print = [
        c
        for c in [
            "קוד אירוע לאתר",
            "שם האירוע/פרוייקט",
            "תאריך האירוע /השידור",
        ]
        if c in not_found_df.columns
    ]
    print()
    print("Rows not found in XML:")
    print(
        not_found_df[cols_to_print].to_string(index=False)
        if cols_to_print
        else not_found_df.to_string(index=False)
    )

  return (
      (updated_forcast, not_found_df) if return_not_found else updated_forcast
  )


def _to_json_safe(val):
  """ממיר ערכים מספריים של NumPy/pandas ל-int או float רגילים של Python."""
  if isinstance(val, (np.integer, int)):
    return int(val)
  if isinstance(val, (np.floating, float)):
    return int(val) if float(val).is_integer() else float(val)
  return val


def update_forecast_in_google_sheets(
    forcast_df: pd.DataFrame,
    FILE_ID_FORCAST_2027_new: str,
    SERVICE_ACCOUNT_INFO: dict,
    SCOPES: list[str],
    USER_TO_IMPERSONATE: str,
) -> None:
  """מעדכנת בגוגל שיטס את עמודות הכרטיסים לפי ה-DataFrame המעודכן (forcast_df)

  ובהתאמה לפי עמודת 'קוד אירוע לאתר'.
  """
  if forcast_df is None or forcast_df.empty:
    msg = "forcast_df is empty. Nothing to update in Google Sheets."
    logging.warning(msg)
    print(msg)
    return

  if "קוד אירוע לאתר" not in forcast_df.columns:
    msg = "Error: 'code eirua laatar' column not found in forcast_df."
    logging.error(msg)
    print(msg)
    return

  # 1. חיבור באמצעות התחזות
  gc = get_authorized_gspread(
      SERVICE_ACCOUNT_INFO, SCOPES, USER_TO_IMPERSONATE
  )
  sh = gc.open_by_key(FILE_ID_FORCAST_2027_new)
  worksheet = sh.get_worksheet(0)

  data = worksheet.get_all_values()
  if not data or len(data) < 3:
    msg = (
        "Error: No data rows found in sheet (expected header on row 2 and data"
        " from row 3)."
    )
    logging.info(msg)
    print(msg)
    return

  # שליפת הכותרות (שורה שנייה בקובץ, אינדקס 1)
  raw_headers = [str(h).strip().replace("\n", " ") for h in data[1]]
  headers = [" ".join(h.split()) for h in raw_headers]

  # זיהוי עמודת מפתח בגוגל שיטס
  show_code_col_idx = next(
      (i for i, h in enumerate(headers) if "קוד אירוע לאתר" in h), None
  )

  if show_code_col_idx is None:
    msg = "Error: 'code eirua laatar' column not found in the header row!"
    logging.info(msg)
    print(msg)
    return

  # רשימת העמודות לעדכון בגוגל שיטס
  target_columns = [
      "כרטיסים שתוקפו",
      "כרטיסים שמורים",
      "כרטיסים שניקנו",
      "מכסת כרטיסים",
  ]

  # מיפוי האינדקסים (1-based עבור gspread) של העמודות לעדכון בגוגל שיטס
  col_indices = {}
  for target_col in target_columns:
    matched_idx = next(
        (i for i, h in enumerate(headers) if h == target_col or target_col in h),
        None,
    )
    if matched_idx is not None:
      col_indices[target_col] = matched_idx + 1
    else:
      msg = f"Target column '{target_col}' not found in Google Sheet headers."
      logging.warning(msg)
      print(msg)

  if not col_indices:
    msg = "None of the target ticket columns were found in Google Sheet."
    logging.warning(msg)
    print(msg)
    return

  # בניית מילון ערכים מתוך forcast_df לפי קוד אירוע
  df_updates_by_code = {}
  for _, row in forcast_df.iterrows():
    code_raw = row.get("קוד אירוע לאתר")
    code_str = "" if pd.isna(code_raw) else str(code_raw).strip()
    if not code_str or code_str.upper() in ("NAN", "NONE", "X"):
      continue

    row_values = {}
    for col_name in col_indices:
      if col_name in row and pd.notna(row[col_name]):
        row_values[col_name] = _to_json_safe(row[col_name])

    if row_values:
      df_updates_by_code[code_str] = row_values

  # הכנת עדכונים מרוכזים (batch_update) לשורות התואמות בגוגל שיטס (החל משורה 3)
  batch_payload = []
  updates_count = 0

  for r_idx, sheet_row in enumerate(data[2:], start=3):
    sheet_code = (
        str(sheet_row[show_code_col_idx]).strip()
        if len(sheet_row) > show_code_col_idx
        else ""
    )

    if sheet_code and sheet_code in df_updates_by_code:
      row_vals = df_updates_by_code[sheet_code]
      row_had_update = False

      for col_name, c_idx in col_indices.items():
        if col_name in row_vals:
          cell_a1 = gspread.utils.rowcol_to_a1(r_idx, c_idx)
          batch_payload.append({
              "range": f"{worksheet.title}!{cell_a1}",
              "values": [[_to_json_safe(row_vals[col_name])]],
          })
          row_had_update = True

      if row_had_update:
        updates_count += 1
        msg = f"Prepared update for row {r_idx} (event code: {sheet_code})"
        logging.info(msg)
        print(msg)

  if batch_payload:
    worksheet.spreadsheet.values_batch_update({
        "valueInputOption": "USER_ENTERED",
        "data": batch_payload,
    })

  summary_msg = (
      f"Update complete! Updated {updates_count} rows ({len(batch_payload)}"
      " cells) in Google Sheets."
  )
  logging.info(summary_msg)
  print(summary_msg)


def import_data_xml():
    now = datetime.now()
    date_from = (now - timedelta(days=1)).strftime("%Y-%m-%d")
    date_to = (pd.Timestamp(now) + pd.DateOffset(months=3)).strftime("%Y-%m-%d")
    print("date_from:", date_from)
    print("date_to:", date_to)

    xml_clean = get_tickets_df_xml(date_from, date_to)

    desired_cols = [
        "id",
        "name",
        "start",
        "system_available_tickets_counter",
        "active_tickets_count",
        "reserved_tickets_count",
        "system_left_tickets_count",
        "entered_tickets_count",
    ]
    cols_to_show = [c for c in desired_cols if c in xml_clean.columns]
    print("xml_clean")
    # display(xml_clean[cols_to_show])




    # FILE_ID_FORCAST_2027_new = userdata.get('FILE_ID_FORCAST_2027_new')
    # USER_TO_IMPERSONATE = userdata.get("USER_TO_IMPERSONATE")
    FILE_ID_FORCAST_2027_new = os.environ["FILE_ID_FORCAST_2027_new"]
    USER_TO_IMPERSONATE = os.environ["USER_TO_IMPERSONATE"]

    # הגדרת סקופ יחיד שמאושר באדמין
    SCOPES = ['https://www.googleapis.com/auth/spreadsheets']
    # SERVICE_ACCOUNT_FILE = 'creds-auto.json'
    # בראש הקובץ main_yt.py:
    # BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    # SERVICE_ACCOUNT_FILE = os.path.join(BASE_DIR, 'creds-auto.json')
    # טעינת תוכן ה-JSON מתוך משתנה הסביבה והמרתו למילון
    service_account_info = json.loads(os.environ["CREDS_AUTO"])
    # service_account_info = json.loads(userdata.get("CREDS_AUTO"))

    forcast_2027 = read_forcast_2027(service_account_info, SCOPES, USER_TO_IMPERSONATE, FILE_ID_FORCAST_2027_new)


    today_forcast = filter_df_by_date_range(forcast_2027, date_from, date_to)
    print("today_forcast")
    # display(today_forcast)
    df_filled = update_ticket_stats(today_forcast, xml_clean)
    update_forecast_in_google_sheets(
        df_filled,
        FILE_ID_FORCAST_2027_new,
        service_account_info,
        SCOPES,
        USER_TO_IMPERSONATE,
    )