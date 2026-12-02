from fastapi import FastAPI, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from dotenv import load_dotenv
import os
import requests
import psycopg2

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
BASE_URL = "https://smartspeak-backend-orit.onrender.com"

# Vapi credentials are configured in Render Environment Variables.
VAPI_API_KEY = os.getenv("VAPI_API_KEY")
VAPI_ASSISTANT_ID = os.getenv("VAPI_ASSISTANT_ID")
VAPI_PHONE_NUMBER_ID = os.getenv("VAPI_PHONE_NUMBER_ID")

app = FastAPI(title="SmartSpeak Backend", version="3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db_connection():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is missing")
    return psycopg2.connect(DATABASE_URL)


@app.get("/")
def root():
    return {
        "status": "SmartSpeak running",
        "version": "3.0",
        "voice_agent": "Vapi"
    }


@app.get("/health")
def health():
    return {"ok": True, "voice_provider": "vapi"}


@app.get("/reports")
def get_reports():
    conn = cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            SELECT id, name, topic, scheduled_time, created_at, status
            FROM scheduled_calls
            ORDER BY created_at DESC
        """)
        return [
            {
                "id": str(row[0]),
                "name": row[1],
                "topic": row[2],
                "scheduled_time": str(row[3]),
                "created_at": str(row[4]),
                "status": row[5],
            }
            for row in cur.fetchall()
        ]
    except Exception as e:
        return {"error": str(e)}
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


@app.get("/dashboard")
def dashboard(user_id: Optional[str] = None):
    conn = cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        if user_id:
            cur.execute("""
                SELECT id, name, topic, scheduled_time, created_at, status
                FROM scheduled_calls
                WHERE user_id = %s
                ORDER BY scheduled_time ASC
            """, (user_id,))
        else:
            cur.execute("""
                SELECT id, name, topic, scheduled_time, created_at, status
                FROM scheduled_calls
                ORDER BY scheduled_time ASC
            """)
        calls = [
            {
                "id": str(row[0]),
                "name": row[1],
                "topic": row[2],
                "scheduled_time": str(row[3]),
                "created_at": str(row[4]),
                "status": row[5],
            }
            for row in cur.fetchall()
        ]
        return {"upcoming_calls": calls}
    except Exception as e:
        return {"error": str(e)}
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


class ScheduleRequest(BaseModel):
    user_id: Optional[str] = None
    name: str
    phone: str
    topic: str
    scheduled_time: str
    duration: int = 10


@app.post("/schedule")
def schedule_call(request: ScheduleRequest):
    conn = cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO scheduled_calls
                (user_id, name, phone, topic, scheduled_time, duration, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, user_id, name, phone, topic,
                      scheduled_time, duration, status, created_at
        """, (
            request.user_id, request.name, request.phone, request.topic,
            request.scheduled_time, request.duration, "scheduled"
        ))
        row = cur.fetchone()
        conn.commit()
        return {
            "success": True,
            "id": str(row[0]),
            "user_id": row[1],
            "name": row[2],
            "phone": row[3],
            "topic": row[4],
            "scheduled_time": str(row[5]),
            "duration": row[6],
            "status": row[7],
            "created_at": str(row[8]),
        }
    except Exception as e:
        if conn:
            conn.rollback()
        return {"success": False, "error": str(e)}
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


@app.get("/scheduled-calls")
def get_scheduled_calls(user_id: Optional[str] = None):
    conn = cur = None
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        base_query = """
            SELECT id, user_id, name, phone, topic, scheduled_time,
                   duration, status, created_at
            FROM scheduled_calls
        """
        if user_id:
            cur.execute(base_query + """
                WHERE user_id = %s ORDER BY scheduled_time ASC
            """, (user_id,))
        else:
            cur.execute(base_query + " ORDER BY scheduled_time ASC")
        return [
            {
                "id": str(row[0]),
                "user_id": str(row[1]) if row[1] else None,
                "name": row[2],
                "phone": row[3],
                "topic": row[4],
                "scheduled_time": str(row[5]),
                "duration": row[6],
                "status": row[7],
                "created_at": str(row[8]),
            }
            for row in cur.fetchall()
        ]
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        if cur:
            cur.close()
        if conn:
            conn.close()


@app.post("/start-call")
def start_call(
    phone: str = Form(...),
    name: str = Form("Learner"),
    topic: str = Form("General Conversation"),
    duration: int = Form(10),
):
    """Start an immediate outbound practice call using the configured Vapi assistant."""

    if not phone.strip():
        return {"success": False, "error": "Phone number is required"}

    if not VAPI_API_KEY:
        return {"success": False, "error": "VAPI_API_KEY is missing in Render"}
    if not VAPI_ASSISTANT_ID or not VAPI_PHONE_NUMBER_ID:
        return {
            "success": False,
            "error": "VAPI_ASSISTANT_ID or VAPI_PHONE_NUMBER_ID is missing in Render"
        }

    # Vapi expects an E.164 destination, e.g. +919XXXXXXXXX.
    if not phone.strip().startswith("+"):
        return {
            "success": False,
            "error": "Enter the destination phone number with country code, e.g. +91XXXXXXXXXX"
        }

    payload = {
        "assistantId": VAPI_ASSISTANT_ID,
        "phoneNumberId": VAPI_PHONE_NUMBER_ID,
        "customer": {"number": phone.strip()},
        "assistantOverrides": {
            "firstMessage": (
                f"Hi {name}! Welcome to SmartSpeak. "
                f"Today let's practice speaking about {topic}. "
                "Let's have a friendly conversation."
            ),
            "variableValues": {
                "name": name,
                "topic": topic,
                "duration": duration,
            },
        },
    }

    try:
        response = requests.post(
            "https://api.vapi.ai/call",
            headers={
                "Authorization": f"Bearer {VAPI_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=30,
        )

        if not response.ok:
            # Return Vapi's useful error text, but never expose request headers.
            return {
                "success": False,
                "error": "Vapi rejected the call request",
                "status_code": response.status_code,
                "details": response.text[:1200],
            }

        call_data = response.json()
        return {
            "success": True,
            "call_id": call_data.get("id"),
            "call_status": call_data.get("status"),
            "phone": phone,
            "name": name,
            "topic": topic,
            "duration": duration,
        }
    except requests.RequestException as e:
        return {"success": False, "error": f"Vapi connection error: {str(e)}"}
    except ValueError:
        return {
            "success": False,
            "error": "Vapi returned a response that could not be parsed as JSON"
        }


@app.post("/process")
def process_audio(text: str = Form(...)):
    # Kept for compatibility with the existing frontend.
    return {
        "success": True,
        "message": "Legacy process endpoint",
        "text": text,
    }


@app.get("/test-gemini")
def test_gemini():
    # Gemini was used by the previous Twilio voice implementation.
    # Vapi now handles the live assistant conversation.
    return {
        "success": False,
        "message": "Live voice conversation is handled by Vapi now."
    }
