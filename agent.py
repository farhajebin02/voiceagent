import os
import mysql.connector
from mysql.connector import Error
from datetime import datetime, timedelta
from agno.agent import Agent
from agno.models.groq import Groq
from agno.tools import tool
from dotenv import load_dotenv
import traceback
import json
import re
from groq import RateLimitError
from speech_to_text import speech_to_text
import logging
from dateutil.parser import parse

# Setup logging
logging.basicConfig(level=logging.DEBUG, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

load_dotenv()

def connect_to_db():
    try:
        conn = mysql.connector.connect(
            host=os.getenv("MYSQL_HOST", "localhost"),
            user=os.getenv("MYSQL_USER"),
            password=os.getenv("MYSQL_PASSWORD"),
            database=os.getenv("MYSQL_DATABASE", "hospital_db")
        )
        if conn.is_connected():
            logger.info("Connected to hospital_db")
            return conn
        logger.error("Connection failed")
        return None
    except Error as e:
        logger.error(f"Error connecting to MySQL: {e}")
        return None

@tool(name="getdoctors", description="Fetch doctors based on specialization or experience.")
def getdoctors(sql_query):
    logger.debug(f"Executing getdoctors with query: {sql_query}")
    try:
        conn = connect_to_db()
        if not conn:
            return "❌ Database connection failed."
        cursor = conn.cursor(dictionary=True)
        if "FROM doctor_doctor" in sql_query and "u.username" not in sql_query:
            sql_query = sql_query.replace("FROM doctor_doctor", "FROM doctor_doctor d JOIN account_app_user u ON d.user_id = u.id")
            sql_query = sql_query.replace("name", "u.username")
            sql_query = sql_query.replace("department", "specialization")
        if "specialization" in sql_query.lower() and "LOWER(" not in sql_query:
            sql_query = sql_query.replace("d.specialization LIKE ", "LOWER(d.specialization) LIKE ")
            sql_query = sql_query.replace("specialization LIKE ", "LOWER(d.specialization) LIKE ")
            sql_query = sql_query.replace("'", "%'")
        cursor.execute(sql_query)
        results = cursor.fetchall()
        cursor.close()
        conn.close()
        if not results:
            logger.info("No doctors found")
            return "No results found."
        output = []
        for row in results:
            specialization = row.get('specialization', 'N/A')
            if specialization.startswith('["') and specialization.endswith('"]'):
                specialization = specialization[2:-2]
            experience = row.get('experience', 'Unknown') or 'Unknown'
            output.append(f"Name: {row.get('username', 'N/A')}, Specialization: {specialization}, Experience: {experience} years")
        logger.info(f"Found {len(results)} doctors")
        return "\n".join(output)
    except mysql.connector.Error as e:
        logger.error(f"Database error: {str(e)}. Query: {sql_query}")
        return f"Database error: {str(e)}. Query: {sql_query}"
    except Exception as e:
        logger.error(f"Unexpected error executing query: {str(e)}")
        return f"Unexpected error executing query: {str(e)}"

@tool(name="check_availability", description="Check doctors available on a given date with their time slots.")
def check_availability(date=None):
    logger.debug(f"Executing check_availability for date: {date}")
    try:
        if not date:
            date = (datetime.now() + timedelta(days=1)).strftime('%Y-%m-%d')
        conn = connect_to_db()
        if not conn:
            return "❌ Database connection failed."
        cursor = conn.cursor(dictionary=True)
        query = """
        SELECT u.username, d.specialization, d.experience, s.from_time,
               s.overbooking_count, COUNT(a.id) as booking_count
        FROM doctor_doctor d
        JOIN account_app_user u ON d.user_id = u.id
        JOIN doctor_doctorschedule ds ON d.id = ds.doctor_id
        JOIN doctor_doctorschedule_slots dss ON ds.id = dss.doctorschedule_id
        JOIN doctor_slot s ON dss.slot_id = s.id
        LEFT JOIN doctor_appointment a ON s.id = a.slot_id AND a.date = %s AND a.status IN ('booked', 'scheduled')
        WHERE ds.from_date <= %s AND ds.to_date >= %s AND ds.is_deleted = 0 AND ds.in_action = 1
        GROUP BY d.id, u.username, d.specialization, d.experience, s.id, s.from_time, s.overbooking_count
        HAVING booking_count <= s.overbooking_count OR s.overbooking_count IS NULL
        ORDER BY u.username, s.from_time
        """
        cursor.execute(query, (date, date, date))
        results = cursor.fetchall()
        cursor.close()
        conn.close()
        if not results:
            logger.info(f"No doctors available on {date}")
            return f"No doctors available on {date}."
        output = []
        current_doctor = None
        for row in results:
            doctor_name = row['username']
            specialization = row.get('specialization', 'N/A')
            if specialization.startswith('["') and specialization.endswith('"]'):
                specialization = specialization[2:-2]
            if doctor_name != current_doctor:
                experience = row.get('experience', 'Unknown') or 'Unknown'
                output.append(f"Name: {doctor_name}, Specialization: {specialization}, Experience: {experience} years")
                output.append("Available slots:")
                current_doctor = doctor_name
            output.append(f"- {row['from_time']}")
        logger.info(f"Found {len(results)} available slots on {date}")
        return "\n".join(output)
    except mysql.connector.Error as e:
        logger.error(f"Database error: {str(e)}. Query: {query}")
        return f"Database error: {str(e)}"
    except Exception as e:
        logger.error(f"Unexpected error checking availability: {str(e)}")
        return f"Unexpected error checking availability: {str(e)}"

@tool(name="book_appointment", description="Book an appointment with a doctor for a specific date and time slot.")
def book_appointment(doctor_name, date, time_slot, patient_id=1):
    logger.debug(f"Booking appointment for {doctor_name} on {date} at {time_slot} with patient_id {patient_id}")
    try:
        time_slot = parse_time(time_slot)
        conn = connect_to_db()
        if not conn:
            return "❌ Database connection failed."
        cursor = conn.cursor(dictionary=True)
        # Validate patient_id
        cursor.execute("SELECT id FROM account_app_user WHERE id = %s AND pat_type IS NOT NULL", (patient_id,))
        if not cursor.fetchone():
            conn.close()
            logger.warning(f"Invalid patient ID: {patient_id}")
            return f"Invalid patient ID: {patient_id}"
        # Check doctor and slot availability
        query = """
        SELECT d.id, s.id, ds.id, s.overbooking_count, COUNT(a.id) as booking_count
        FROM doctor_doctor d
        JOIN account_app_user u ON d.user_id = u.id
        JOIN doctor_doctorschedule ds ON d.id = ds.doctor_id
        JOIN doctor_doctorschedule_slots dss ON ds.id = dss.doctorschedule_id
        JOIN doctor_slot s ON dss.slot_id = s.id
        LEFT JOIN doctor_appointment a ON s.id = a.slot_id AND a.date = %s AND a.status IN ('booked', 'scheduled')
        WHERE LOWER(u.username) = LOWER(%s) AND ds.from_date <= %s AND ds.to_date >= %s 
        AND ds.is_deleted = 0 AND ds.in_action = 1 AND s.from_time = %s
        GROUP BY d.id, s.id, ds.id, s.overbooking_count
        HAVING booking_count <= s.overbooking_count OR s.overbooking_count IS NULL
        """
        cursor.execute(query, (date, doctor_name, date, date, time_slot))
        result = cursor.fetchone()
        if not result:
            conn.close()
            logger.warning(f"No available slot for {doctor_name} at {time_slot} on {date}")
            return f"No available slot for {doctor_name} at {time_slot} on {date}."
        doctor_id, slot_id, schedule_id, _, _ = result
        # Book appointment
        insert_query = """
        INSERT INTO doctor_appointment (doctor_id, date, slot_id, status, patient_id, schedule_id, 
        is_reminder, is_readed_by_dr, is_over_booking, is_direct_booking, queue_added, service_status, created_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
        """
        cursor.execute(insert_query, (doctor_id, date, slot_id, 'scheduled', patient_id, schedule_id, 0, 0, 0, 1, 0, 'pending'))
        conn.commit()
        conn.close()
        logger.info(f"Appointment booked with {doctor_name} on {date} at {time_slot}")
        return f"Appointment booked with {doctor_name} on {date} at {time_slot}."
    except mysql.connector.Error as e:
        logger.error(f"Database error: {str(e)}. Query: {query}")
        return f"Database error: {str(e)}"
    except Exception as e:
        logger.error(f"Unexpected error booking appointment: {str(e)}")
        return f"Unexpected error booking appointment: {str(e)}"

def parse_time(time_str):
    try:
        return parse(time_str).strftime("%H:%M:%S")
    except:
        return time_str

def main():
    if not os.getenv("GROQ_API_KEY"):
        print("❌ GROQ_API_KEY environment variable not set.")
        logger.error("GROQ_API_KEY not set")
        return

    try:
        # Map tool names to functions for direct execution
        tool_map = {
            "getdoctors": getdoctors,
            "check_availability": check_availability,
            "book_appointment": book_appointment
        }
        agent = Agent(
            name="Patient Support System",
            model=Groq(id="llama-3.3-70b-versatile"),
            instructions=[
                "You are a patient support system that helps users with queries related to doctors in the hospital_db database.",
                "For queries about listing doctors (e.g., 'list pediatrics doctors'), generate a SQL query to select u.username, d.specialization, d.experience from doctor_doctor d JOIN account_app_user u ON d.user_id = u.id, using LOWER(d.specialization) LIKE '%value%' for specialization (e.g., '%pediatrics%'), and return '<function=getdoctors, {\"sql_query\": \"SELECT ...\"} </function>'.",
                "If the query is about doctor availability for a specific date (e.g., 'list doctors available tomorrow' or 'check availability for dr1@falcon on 2025-07-12'), call the check_availability tool with the date (default to tomorrow if not specified, in 'YYYY-MM-DD' format). Return '<function=check_availability, {\"date\": \"YYYY-MM-DD\"} </function>'.",
                "If the query is to book an appointment (e.g., 'book appointment with dr1@falcon on 2025-07-12 at 10:00 AM'), prompt for a patient ID, then call the book_appointment tool with the doctor's username, date (YYYY-MM-DD), time slot (HH:MM:SS), and patient_id (default to 1). Return '<function=book_appointment, {\"doctor_name\": \"dr1@falcon\", \"date\": \"2025-07-12\", \"time_slot\": \"10:00:00\", \"patient_id\": \"1\"} </function>'.",
                "If the query is not related to doctors, availability, or booking, provide a concise conversational response.",
                "When writing SQL queries, use LOWER(d.specialization) LIKE '%value%' for specialization to handle JSON-like strings (e.g., '[\"pediatrics\"]'). Replace 'department' with 'specialization'. Join with account_app_user for username. Enclose the query in single quotes.",
                "Return tool calls as '<function=name, {\"key\": \"value\"} </function>'. For conversational responses, return only the text response.",
                "Schemas: "
                "CREATE TABLE doctor_doctor (id INTEGER PRIMARY KEY AUTO_INCREMENT, specialization LONGTEXT, experience LONGTEXT, hospital_connected_id INTEGER, user_id INTEGER, FOREIGN KEY (hospital_connected_id) REFERENCES hospital_hospital(id), FOREIGN KEY (user_id) REFERENCES account_app_user(id)); "
                "CREATE TABLE account_app_user (id INTEGER PRIMARY KEY AUTO_INCREMENT, username VARCHAR(245), first_name VARCHAR(100), last_name VARCHAR(100), pat_type VARCHAR(50), is_doctor TINYINT(1)); "
                "CREATE TABLE patient_patient (id INTEGER PRIMARY KEY AUTO_INCREMENT, user_id INTEGER, FOREIGN KEY (user_id) REFERENCES account_app_user(id)); "
                "CREATE TABLE doctor_doctorschedule (id INTEGER PRIMARY KEY AUTO_INCREMENT, doctor_id INTEGER, from_date DATE, to_date DATE, is_deleted TINYINT(1), in_action TINYINT(1), FOREIGN KEY (doctor_id) REFERENCES doctor_doctor(id)); "
                "CREATE TABLE doctor_slot (id INTEGER PRIMARY KEY AUTO_INCREMENT, from_time TIME, to_time TIME, overbooking_count SMALLINT); "
                "CREATE TABLE doctor_doctorschedule_slots (id INTEGER PRIMARY KEY AUTO_INCREMENT, doctorschedule_id INTEGER, slot_id INTEGER, FOREIGN KEY (doctorschedule_id) REFERENCES doctor_doctorschedule(id), FOREIGN KEY (slot_id) REFERENCES doctor_slot(id)); "
                "CREATE TABLE doctor_appointment (id INTEGER PRIMARY KEY AUTO_INCREMENT, doctor_id INTEGER, date DATE, slot_id INTEGER, status VARCHAR(16), patient_id INTEGER, schedule_id INTEGER, is_reminder TINYINT(1), is_readed_by_dr TINYINT(1), is_over_booking TINYINT(1), is_direct_booking TINYINT(1), queue_added TINYINT(1), service_status VARCHAR(10), created_at DATETIME, FOREIGN KEY (doctor_id) REFERENCES doctor_doctor(id), FOREIGN KEY (patient_id) REFERENCES patient_patient(id), FOREIGN KEY (slot_id) REFERENCES doctor_slot(id), FOREIGN KEY (schedule_id) REFERENCES doctor_doctorschedule(id));"
            ],
            tools=[getdoctors, check_availability, book_appointment],
            markdown=True,
            add_history_to_messages=True,
            debug_mode=True
        )
        logger.info("Agent initialized successfully")

        print("Welcome to the DoctorBot! Type or Speak your question.\nType '1' for voice, '2' for text, 'exit' to quit.")
        history = []

        while True:
            choice = input("Choose input method (1=Voice, 2=Text): ").strip()
            if choice.lower() in ["exit", "quit"]:
                print("Goodbye!")
                logger.info("Exiting DoctorBot")
                break
            elif choice == "1":
                user_input = speech_to_text()
                if not user_input:
                    print("❌ Could not process voice input.")
                    logger.warning("Failed to process voice input")
                    continue
                logger.info(f"Transcribed voice input: {user_input}")
                print(f"Transcribed: {user_input}")
            elif choice == "2":
                user_input = input("You: ").strip()
            else:
                print("⚠️ Invalid option. Choose 1 or 2.")
                logger.warning(f"Invalid input method: {choice}")
                continue

            if user_input.lower() == "history":
                print("\nConversation History:")
                for i, (q, r) in enumerate(history):
                    print(f"{i+1}. You: {q}\n   Bot: {r}")
                logger.info("Displayed conversation history")
                continue

            patient_id = "1"
            if "book appointment" in user_input.lower():
                patient_id = input("Enter patient ID (press Enter for default ID 1): ").strip() or "1"
                prompt = f"Process this query: {user_input} with patient_id={patient_id}"
            else:
                prompt = f"Process this query: {user_input}"

            try:
                logger.debug(f"Sending prompt to agent: {prompt}")
                response = agent.run(prompt)
                if response is None or not hasattr(response, 'content'):
                    print("❌ No valid response from agent.")
                    logger.error("No valid response from agent")
                    continue
                result = response.content.strip()
                logger.debug(f"Raw model response: {result}")
                if result.startswith("<function="):
                    try:
                        match = re.match(r"<function=([^,]+),\s*(\{.*?\})\s*</function>", result, re.DOTALL)
                        if not match:
                            logger.error(f"Failed regex match on: {result}")
                            raise ValueError("Invalid tool call format")
                        tool_name, args_str = match.groups()
                        args = json.loads(args_str)
                        logger.debug(f"Tool call: {tool_name} with args: {args}")
                        # Execute tool directly using tool_map
                        if tool_name in tool_map:
                            result = tool_map[tool_name](**args)
                        else:
                            result = f"Unknown tool: {tool_name}"
                            logger.warning(f"Unknown tool: {tool_name}")
                    except json.JSONDecodeError as e:
                        result = f"Error parsing tool call JSON: {str(e)}. Raw response: {result}"
                        logger.error(result)
                    except ValueError as e:
                        result = f"Error processing tool call: {str(e)}. Raw response: {result}"
                        logger.error(result)
                    except Exception as e:
                        result = f"Unexpected error in tool call: {str(e)}. Raw response: {result}"
                        logger.error(result)
                if not result:
                    print("❌ Empty response content.")
                    logger.error("Empty response content")
                    continue
                print(f"Bot: {result}")
                logger.info(f"Response sent to user: {result}")
                history.append((user_input, result))
            except RateLimitError:
                print("❌ Rate limit exceeded. Please wait a few minutes and try again, or check your plan at https://console.groq.com/settings/billing.")
                logger.error("Rate limit exceeded")
                continue
            except Exception as e:
                print(f"❌ Error: {str(e)}")
                print("Full traceback:")
                traceback.print_exc()
                logger.error(f"Unexpected error: {str(e)}", exc_info=True)
                continue

    except Exception as e:
        print(f"❌ Error: {str(e)}")
        print("Full traceback:")
        traceback.print_exc()
        logger.error(f"Agent initialization failed: {str(e)}", exc_info=True)

if __name__ == "__main__":
    main()