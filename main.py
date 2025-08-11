import os
import mysql.connector
from agno.models import google
from agno.agent import Agent
from agno.tools import tool
from dotenv import load_dotenv
import traceback
from datetime import datetime
from speech_to_text import speech_to_text
import re
import time
import logging

# Set up logging
logging.basicConfig(
    filename='doctorbot.log',
    level=logging.DEBUG,
    format='%(asctime)s %(levelname)s: %(message)s'
)

load_dotenv()

@tool(name="getdoctors", description="Fetch doctors based on specialization or hospital.")
def getdoctors(sql_query):
    try:
        # Clean model-generated query to remove unnecessary backslashes
        sql_query = re.sub(r"\\(['\"])", r"\1", sql_query)
        logging.debug(f"Cleaned query: {sql_query}")
        # Only escape single quotes in LIKE clauses, not in COALESCE
        sql_query = re.sub(r"(LIKE\s*'%[^']*?)'([^']*?%')", r"\1''\2", sql_query)
        logging.debug(f"Escaped LIKE clauses: {sql_query}")
        # Fix specialization queries for 'general medicine'
        if "general medicine" in sql_query.lower():
            sql_query = sql_query.replace("general medicine", "general")
            logging.info("Corrected 'general medicine' to 'general' in SQL query")
        # Ensure required columns and join are present
        if "specialization" not in sql_query.lower() or "hospital_name" not in sql_query.lower():
            logging.warning(f"Fixing incomplete query: {sql_query}")
            sql_query = re.sub(
                r"SELECT\s+u\.first_name,\s*u\.last_name\s+FROM",
                r"SELECT u.first_name, u.last_name, COALESCE(d.specialization, 'Not Assigned') AS specialization, COALESCE(h.name, 'Not Assigned') AS hospital_name FROM",
                sql_query,
                flags=re.IGNORECASE
            )
            if "LEFT JOIN hospital_hospital" not in sql_query:
                sql_query = sql_query.replace(
                    "JOIN doctor_doctor d ON u.id = d.user_id",
                    "JOIN doctor_doctor d ON u.id = d.user_id LEFT JOIN hospital_hospital h ON d.hospital_connected_id = h.id"
                )
        logging.debug(f"Executing getdoctors query: {sql_query}")
        conn = mysql.connector.connect(
            host=os.getenv("MYSQL_HOST"),
            user=os.getenv("MYSQL_USER"),
            password=os.getenv("MYSQL_PASSWORD"),
            database=os.getenv("MYSQL_DATABASE")
        )
        cursor = conn.cursor()
        cursor.execute(sql_query)
        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        conn.close()
        if not results:
            return "No results found."
        output = ["| Name | Specialization | Hospital |"]
        output.append("|------|----------------|----------|")
        for row in results:
            row_dict = {columns[i]: row[i] for i in range(len(columns))}
            first_name = row_dict.get('first_name', 'N/A')
            last_name = row_dict.get('last_name', '')
            name = f"{first_name} {last_name}".strip() if last_name else first_name
            output.append(
                f"| {name} | {row_dict.get('specialization', 'Not Assigned')} | {row_dict.get('hospital_name', 'Not Assigned')} |"
            )
        return "\n".join(output)
    except mysql.connector.Error as e:
        logging.error(f"getdoctors error: {str(e)}")
        return f"Error executing query: {str(e)}"
    except Exception as e:
        logging.error(f"getdoctors unexpected error: {str(e)}")
        return f"Unexpected error: {str(e)}"

@tool(name="checkavailability", description="Check doctor availability based on date, specialization, or hospital.")
def checkavailability(sql_query):
    try:
        # Clean model-generated query to remove unnecessary backslashes
        sql_query = re.sub(r"\\(['\"])", r"\1", sql_query)
        logging.debug(f"Cleaned query: {sql_query}")
        # Only escape single quotes in LIKE clauses
        sql_query = re.sub(r"(LIKE\s*'%[^']*?)'([^']*?%')", r"\1''\2", sql_query)
        logging.debug(f"Escaped LIKE clauses: {sql_query}")
        # Fix specialization queries for 'general medicine'
        if "general medicine" in sql_query.lower():
            sql_query = sql_query.replace("general medicine", "general")
            logging.info("Corrected 'general medicine' to 'general' in SQL query")
        logging.debug(f"Executing checkavailability query: {sql_query}")
        conn = mysql.connector.connect(
            host=os.getenv("MYSQL_HOST"),
            user=os.getenv("MYSQL_USER"),
            password=os.getenv("MYSQL_PASSWORD"),
            database=os.getenv("MYSQL_DATABASE")
        )
        cursor = conn.cursor()
        cursor.execute(sql_query)
        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        conn.close()
        if not results:
            return "No available slots found."
        output = ["| Doctor | Specialization | Hospital | Date | Time | Slot ID |"]
        output.append("|--------|----------------|----------|------|------|---------|")
        for row in results:
            row_dict = {columns[i]: row[i] for i in range(len(columns))}
            first_name = row_dict.get('first_name', 'N/A')
            last_name = row_dict.get('last_name', '')
            name = f"{first_name} {last_name}".strip() if last_name else first_name
            time_slot = f"{row_dict.get('from_time', 'N/A')} - {row_dict.get('to_time', 'N/A')}"
            output.append(
                f"| {name} | {row_dict.get('specialization', 'Not Assigned')} | {row_dict.get('hospital_name', 'Not Assigned')} | {row_dict.get('from_date', 'N/A')} | {time_slot} | {row_dict.get('slot_id', 'N/A')} |"
            )
        return "\n".join(output)
    except mysql.connector.Error as e:
        logging.error(f"checkavailability error: {str(e)}")
        return f"Error executing query: {str(e)}"
    except Exception as e:
        logging.error(f"checkavailability unexpected error: {str(e)}")
        return f"Unexpected error: {str(e)}"

@tool(name="bookappointment", description="Book an appointment for a doctor with a specific slot.")
def bookappointment(sql_query):
    try:
        # Clean model-generated query to remove unnecessary backslashes
        sql_query = re.sub(r"\\(['\"])", r"\1", sql_query)
        logging.debug(f"Cleaned query: {sql_query}")
        # Only escape single quotes in LIKE clauses or specific fields
        sql_query = re.sub(r"(LIKE\s*'%[^']*?)'([^']*?%')", r"\1''\2", sql_query)
        logging.debug(f"Escaped LIKE clauses: {sql_query}")
        logging.debug(f"Executing bookappointment query: {sql_query}")
        conn = mysql.connector.connect(
            host=os.getenv("MYSQL_HOST"),
            user=os.getenv("MYSQL_USER"),
            password=os.getenv("MYSQL_PASSWORD"),
            database=os.getenv("MYSQL_DATABASE")
        )
        cursor = conn.cursor()
        # Extract conditions from INSERT query to validate slot availability
        match = re.search(r"FROM\s+.*?\s+WHERE\s+(.+?);", sql_query, re.IGNORECASE | re.DOTALL)
        if not match:
            conn.close()
            return "Error: Invalid query format for slot validation."
        where_clause = match.group(1)
        select_query = (
            f"SELECT 1 FROM account_app_user u "
            f"JOIN doctor_doctor d ON u.id = d.user_id "
            f"JOIN doctor_doctorschedule ds ON d.id = ds.doctor_id "
            f"JOIN doctor_doctorschedule_slots dss ON ds.id = dss.doctorschedule_id "
            f"JOIN doctor_slot s ON dss.slot_id = s.id "
            f"WHERE {where_clause} "
            f"AND NOT EXISTS (SELECT 1 FROM doctor_appointment a "
            f"WHERE a.doctor_id = d.id AND a.date = ds.from_date AND a.slot_id = s.id)"
        )
        cursor.execute(select_query)
        if not cursor.fetchall():
            conn.close()
            return "Error: Slot not available or invalid data."
        cursor.execute(sql_query)
        conn.commit()
        conn.close()
        return "Appointment booked successfully."
    except mysql.connector.IntegrityError:
        logging.error("bookappointment error: Slot already booked or invalid data")
        return "Error: Slot already booked or invalid data."
    except mysql.connector.Error as e:
        logging.error(f"bookappointment error: {str(e)}")
        return f"Error executing query: {str(e)}"
    except Exception as e:
        logging.error(f"bookappointment unexpected error: {str(e)}")
        return f"Unexpected error: {str(e)}"

@tool(name="list_hospitals", description="Fetch the list of hospital names.")
def list_hospitals(sql_query):
    try:
        # Clean model-generated query to remove unnecessary backslashes
        sql_query = re.sub(r"\\(['\"])", r"\1", sql_query)
        logging.debug(f"Cleaned query: {sql_query}")
        # Only escape single quotes in LIKE clauses
        sql_query = re.sub(r"(LIKE\s*'%[^']*?)'([^']*?%')", r"\1''\2", sql_query)
        logging.debug(f"Escaped LIKE clauses: {sql_query}")
        logging.debug(f"Executing list_hospitals query: {sql_query}")
        conn = mysql.connector.connect(
            host=os.getenv("MYSQL_HOST"),
            user=os.getenv("MYSQL_USER"),
            password=os.getenv("MYSQL_PASSWORD"),
            database=os.getenv("MYSQL_DATABASE")
        )
        cursor = conn.cursor()
        cursor.execute(sql_query)
        results = cursor.fetchall()
        conn.close()
        if not results:
            return "No hospitals found."
        output = ["| Hospital Name |"]
        output.append("|---------------|")
        output.extend([f"| {row[0]} |" for row in results])
        return "\n".join(output)
    except mysql.connector.Error as e:
        logging.error(f"list_hospitals error: {str(e)}")
        return f"Error executing query: {str(e)}"
    except Exception as e:
        logging.error(f"list_hospitals unexpected error: {str(e)}")
        return f"Unexpected error: {str(e)}"

@tool(name="getdoctorswithfees", description="Fetch doctors with their specialization and consultation fees.")
def getdoctorswithfees(sql_query):
    try:
        # Clean model-generated query to remove unnecessary backslashes
        sql_query = re.sub(r"\\(['\"])", r"\1", sql_query)
        logging.debug(f"Cleaned query: {sql_query}")
        # Only escape single quotes in LIKE clauses
        sql_query = re.sub(r"(LIKE\s*'%[^']*?)'([^']*?%')", r"\1''\2", sql_query)
        logging.debug(f"Escaped LIKE clauses: {sql_query}")
        logging.debug(f"Executing getdoctorswithfees query: {sql_query}")
        conn = mysql.connector.connect(
            host=os.getenv("MYSQL_HOST"),
            user=os.getenv("MYSQL_USER"),
            password=os.getenv("MYSQL_PASSWORD"),
            database=os.getenv("MYSQL_DATABASE")
        )
        cursor = conn.cursor()
        cursor.execute(sql_query)
        results = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description]
        conn.close()
        if not results:
            return "No results found."
        output = ["| Name | Specialization | Hospital | Fees |"]
        output.append("|------|----------------|----------|------|")
        for row in results:
            row_dict = {columns[i]: row[i] for i in range(len(columns))}
            first_name = row_dict.get('first_name', 'N/A')
            last_name = row_dict.get('last_name', '')
            name = f"{first_name} {last_name}".strip() if last_name else first_name
            output.append(
                f"| {name} | {row_dict.get('specialization', 'Not Assigned')} | {row_dict.get('hospital_name', 'Not Assigned')} | {row_dict.get('fees', 'N/A')} |"
            )
        return "\n".join(output)
    except mysql.connector.Error as e:
        logging.error(f"getdoctorswithfees error: {str(e)}")
        return f"Error executing query: {str(e)}"
    except Exception as e:
        logging.error(f"getdoctorswithfees unexpected error: {str(e)}")
        return f"Unexpected error: {str(e)}"

def main():
    # Check environment variables
    required_vars = [
        "MYSQL_HOST",
        "MYSQL_USER",
        "MYSQL_PASSWORD",
        "MYSQL_DATABASE",
        "GEMINI_API_KEY",
        "GOOGLE_APPLICATION_CREDENTIALS"
    ]
    missing_vars = [var for var in required_vars if not os.getenv(var)]
    if missing_vars:
        print(f"❌ Missing environment variables: {', '.join(missing_vars)}")
        logging.error(f"Missing environment variables: {', '.join(missing_vars)}")
        return

    try:
        # Initialize Gemini model
        model = google.Gemini(
            id="gemini-1.5-flash",
            api_key=os.getenv("GEMINI_API_KEY"),
            vertexai=False,
            supports_native_structured_outputs=True
        )

        agent = Agent(
            name="Patient Support System",
            model=model,
            instructions=[
                "You are a patient support system that helps users with queries.",
                "For queries about listing doctors (e.g., by specialization or hospital), generate a SQL query and call the getdoctors tool with the query as the sql_query argument. Ensure the SQL query ends with a semicolon. Return the tool's output as-is in markdown.",
                "For queries requesting doctor consultation fees, generate a SQL query and call the getdoctorswithfees tool with the query as the sql_query argument. Ensure the SQL query ends with a semicolon. Return the tool's output as-is in markdown.",
                "For queries about listing hospitals (e.g., 'list hospitals' or 'show the list of hospital'), generate a SQL query and call the list_hospitals tool with the query as the sql_query argument. Ensure the SQL query ends with a semicolon. Return the tool's output as-is in markdown.",
                "For queries about checking doctor availability (e.g., by date, specialization, or hospital), generate a SQL query and call the checkavailability tool with the query as the sql_query argument. Ensure the SQL query ends with a semicolon. Return the tool's output as-is in markdown.",
                "For queries about booking an appointment, generate a SQL query and call the bookappointment tool with the query as the sql_query argument. Ensure the SQL query ends with a semicolon. Return the tool's output as-is in markdown.",
                "Use joins to combine relevant tables: account_app_user (for first_name, last_name, is_doctor), doctor_doctor (for doctor details, specialization, and fees), hospital_hospital (for hospital name), doctor_doctorschedule (for schedule), doctor_doctorschedule_slots (for slot links), doctor_slot (for slot times), and doctor_appointment (for booked appointments).",
                "When writing SQL queries involving text fields (e.g., specialization, hospital_name), use LOWER(column_name) LIKE '%value%' for case-insensitive matching, as specialization is stored as a JSON-like string (e.g., '[\"Pediatrics\"]'). Use single quotes in COALESCE (e.g., 'Not Assigned') and do not escape them unless the value contains single quotes (e.g., 'Hanibal''s' for 'Hanibal's'). In LIKE clauses, escape single quotes by doubling them (e.g., LOWER(h.name) LIKE '%hanibal''s%').",
                "For specialization queries like 'general medicine', ALWAYS use LOWER(d.specialization) LIKE '%general%' to match both 'general' and 'General Medicine' in the JSON-like string. Do NOT use 'general medicine' in the LIKE clause.",
                "For hospital names with single quotes (e.g., 'Hanibal''s Welness Clinic'), ensure the query uses proper MySQL escaping in the LIKE clause, such as LOWER(h.name) LIKE '%hanibal''s welness clinic%'.",
                "For doctor queries, ALWAYS include COALESCE(d.specialization, 'Not Assigned') AS specialization and COALESCE(h.name, 'Not Assigned') AS hospital_name in the SELECT clause, and use LEFT JOIN hospital_hospital h ON d.hospital_connected_id = h.id.",
                "For availability queries, ensure slots are not already booked by checking against doctor_appointment for the same doctor_id, schedule_id, slot_id, and date using a NOT EXISTS clause.",
                "For booking queries, insert into doctor_appointment with doctor_id, patient_id (default to 1 if not provided), schedule_id, slot_id, date, and set status='confirmed', service_status='active', is_reminder=0, is_readed_by_dr=0, is_over_booking=0, queue_added=0, is_free_period=0, is_direct_booking=1, created_at=NOW(). Ensure the slot is available by checking doctor_appointment before inserting using a NOT EXISTS clause.",
                "For doctor-related queries without fees, you MUST call the getdoctors tool with the generated SQL query as the sql_query argument in a structured tool call (e.g., {'name': 'getdoctors', 'arguments': {'sql_query': '<query>'}}). For queries including fees, use the getdoctorswithfees tool. For hospital list queries, use the list_hospitals tool (e.g., {'name': 'list_hospitals', 'arguments': {'sql_query': 'SELECT name FROM hospital_hospital;'}}). Return only the tool's output in markdown.",
                "For conversational responses (e.g., greetings, general knowledge, math), provide a concise text response without markdown.",
                "Do not include explanations, SQL queries, or additional text beyond the tool output or conversational response.",
                "Relevant schema details:",
                "- account_app_user: id (int, PK), first_name (varchar), last_name (varchar), is_doctor (tinyint)",
                "- doctor_doctor: id (int, PK), user_id (int, UNIQUE, FK to account_app_user.id), hospital_connected_id (int, FK to hospital_hospital.id), specialization (longtext, JSON-like string e.g., '[\"Pediatrics\"]'), fees (int, consultation fees), experience (varchar, optional)",
                "- hospital_hospital: id (int, PK), name (varchar, hospital name)",
                "- doctor_doctorschedule: id (int, PK), doctor_id (int, FK to doctor_doctor.id), from_date (date), to_date (date), is_online (tinyint), frequency (varchar), days (varchar), created_at (datetime)",
                "- doctor_doctorschedule_slots: id (int, PK), doctorschedule_id (int, FK to doctor_doctorschedule.id), slot_id (int, FK to doctor_slot.id)",
                "- doctor_slot: id (int, PK), from_time (time), to_time (time), token (smallint), overbooking_count (smallint)",
                "- doctor_appointment: id (int, PK), doctor_id (int, FK to doctor_doctor.id), patient_id (int), schedule_id (int, FK to doctor_doctorschedule.id), slot_id (int, FK to doctor_slot.id), date (date), status (varchar), service_status (varchar), is_reminder (tinyint), is_readed_by_dr (tinyint), is_over_booking (tinyint), queue_added (tinyint), is_free_period (tinyint), is_direct_booking (tinyint), created_at (datetime)",
                "Example tool call for listing doctors at a hospital with single quotes:",
                "- {'name': 'getdoctors', 'arguments': {'sql_query': 'SELECT u.first_name, u.last_name, COALESCE(d.specialization, 'Not Assigned') AS specialization, COALESCE(h.name, 'Not Assigned') AS hospital_name FROM account_app_user u JOIN doctor_doctor d ON u.id = d.user_id LEFT JOIN hospital_hospital h ON d.hospital_connected_id = h.id WHERE u.is_doctor = 1 AND LOWER(h.name) LIKE '%hanibal''s welness clinic%';'}}",
                "Example tool call for listing doctors with fees:",
                "- {'name': 'getdoctorswithfees', 'arguments': {'sql_query': 'SELECT u.first_name, u.last_name, COALESCE(d.specialization, 'Not Assigned') AS specialization, COALESCE(h.name, 'Not Assigned') AS hospital_name, COALESCE(d.fees, 0) AS fees FROM account_app_user u JOIN doctor_doctor d ON u.id = d.user_id LEFT JOIN hospital_hospital h ON d.hospital_connected_id = h.id WHERE u.is_doctor = 1 AND LOWER(h.name) = 'ravio medimall';'}}",
                "Example tool call for listing hospitals:",
                "- {'name': 'list_hospitals', 'arguments': {'sql_query': 'SELECT name FROM hospital_hospital;'}}",
                "Example tool call for checking availability:",
                "- {'name': 'checkavailability', 'arguments': {'sql_query': 'SELECT u.first_name, u.last_name, COALESCE(d.specialization, 'Not Assigned') AS specialization, COALESCE(h.name, 'Not Assigned') AS hospital_name, ds.from_date, s.from_time, s.to_time, s.id AS slot_id FROM account_app_user u JOIN doctor_doctor d ON u.id = d.user_id LEFT JOIN hospital_hospital h ON d.hospital_connected_id = h.id JOIN doctor_doctorschedule ds ON d.id = ds.doctor_id JOIN doctor_doctorschedule_slots dss ON ds.id = dss.doctorschedule_id JOIN doctor_slot s ON dss.slot_id = s.id WHERE u.is_doctor = 1 AND LOWER(d.specialization) LIKE '%pediatrics%' AND ds.from_date = '2025-07-15' AND NOT EXISTS (SELECT 1 FROM doctor_appointment a WHERE a.doctor_id = d.id AND a.date = ds.from_date AND a.slot_id = s.id);'}}",
                "Example tool call for booking an appointment:",
                "- {'name': 'bookappointment', 'arguments': {'sql_query': 'INSERT INTO doctor_appointment (doctor_id, patient_id, schedule_id, slot_id, date, status, service_status, is_reminder, is_readed_by_dr, is_over_booking, queue_added, is_free_period, is_direct_booking, created_at) SELECT d.id, 1, ds.id, s.id, '2025-07-15', 'confirmed', 'active', 0, 0, 0, 0, 0, 1, NOW() FROM account_app_user u JOIN doctor_doctor d ON u.id = d.user_id JOIN doctor_doctorschedule ds ON d.id = ds.doctor_id JOIN doctor_doctorschedule_slots dss ON ds.id = dss.doctorschedule_id JOIN doctor_slot s ON dss.slot_id = s.id WHERE u.is_doctor = 1 AND LOWER(CONCAT(u.first_name, ' ', u.last_name)) = 'john doe' AND ds.from_date = '2025-07-15' AND s.id = 999 AND NOT EXISTS (SELECT 1 FROM doctor_appointment a WHERE a.doctor_id = d.id AND a.date = ds.from_date AND a.slot_id = s.id);'}}",
                "Example tool call for general medicine:",
                "- {'name': 'getdoctors', 'arguments': {'sql_query': 'SELECT u.first_name, u.last_name, COALESCE(d.specialization, 'Not Assigned') AS specialization, COALESCE(h.name, 'Not Assigned') AS hospital_name FROM account_app_user u JOIN doctor_doctor d ON u.id = d.user_id LEFT JOIN hospital_hospital h ON d.hospital_connected_id = h.id WHERE u.is_doctor = 1 AND LOWER(d.specialization) LIKE '%general%';'}}"
            ],
            tools=[getdoctors, checkavailability, bookappointment, list_hospitals, getdoctorswithfees],
            markdown=True,
            add_history_to_messages=True,
            debug_mode=True
        )

        print("Welcome to the DoctorBot! Type or Speak your question.\nType '1' for voice, '2' for text, 'exit' to quit.")
        history = []

        max_retries = 5
        retry_delay = 3  # seconds

        while True:
            choice = input("Choose input method (1=Voice, 2=Text): ").strip()
            if choice.lower() in ["exit", "quit"]:
                print("Goodbye!")
                logging.info("Program terminated by user.")
                break
            elif choice == "1":
                user_input = speech_to_text()
                if not user_input:
                    print("❌ Could not process voice input.")
                    logging.warning("Failed to process voice input.")
                    continue
            elif choice == "2":
                user_input = input("You: ").strip()
            else:
                print("⚠️ Invalid option. Choose 1 or 2.")
                logging.warning(f"Invalid input method: {choice}")
                continue

            if user_input.lower() == "history":
                print("\nConversation History:")
                for i, (q, r) in enumerate(history):
                    print(f"{i+1}. You: {q}\n   Bot: {r}")
                logging.info("Displayed conversation history.")
                continue

            prompt = f"Process this query: {user_input}"
            print(f"📤 Sending prompt to agent: {prompt[:100]}...")
            logging.info(f"Sending prompt: {prompt}")
            for attempt in range(max_retries):
                try:
                    response = agent.run(prompt)
                    if hasattr(response, 'content'):
                        output = response.content
                        if response.tools and response.tools[0].result:
                            output = response.tools[0].result
                        elif "Error executing query" in output:
                            sql_match = re.search(r'```sql\n(.*?)\n```', output, re.DOTALL)
                            if sql_match and "getdoctors" in output.lower():
                                sql_query = sql_match.group(1).strip()
                                output = getdoctors(sql_query)
                        print(f"```\n{output}\n```")
                        logging.info(f"Response: {output}")
                        history.append((user_input, output))
                        break
                    else:
                        print("❌ Invalid response format")
                        logging.error("Invalid response format from agent.")
                        history.append((user_input, "Error: Invalid response format"))
                        break
                except Exception as e:
                    if "503" in str(e) and attempt < max_retries - 1:
                        print(f"⚠️ API error (503), retrying in {retry_delay} seconds... (Attempt {attempt + 1}/{max_retries})")
                        logging.warning(f"API 503 error, retrying (Attempt {attempt + 1}/{max_retries})")
                        time.sleep(retry_delay)
                        continue
                    print(f"❌ Agent error: {str(e)}")
                    logging.error(f"Agent error: {str(e)}")
                    history.append((user_input, f"Error: {str(e)}"))
                    break

    except Exception as e:
        print(f"❌ Error: {str(e)}")
        print("Full traceback:")
        traceback.print_exc()
        logging.error(f"Main program error: {str(e)}\n{traceback.format_exc()}")

if __name__ == "__main__":
    main()