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

        
