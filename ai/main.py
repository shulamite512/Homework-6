from fastapi import FastAPI
from pydantic import BaseModel
from pymongo import MongoClient
from datetime import datetime
import os
from bson import json_util
import json
from openai import OpenAI

app = FastAPI()
client = MongoClient("mongodb://localhost:27017/")
db = client.hw6 
print(" Connected to MongoDB:", client.list_database_names())

SHORT_TERM_N = 5

openai_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


class ChatRequest(BaseModel):
    user_id: str
    session_id: str | None = "default"
    message: str

@app.post("/api/chat")
def chat(req: ChatRequest):

    db.messages.insert_one({
        "user_id": req.user_id,
        "session_id": req.session_id,
        "role": "user",
        "content": req.message,
        "created_at": datetime.now()
    })

    short_msgs = list(
        db.messages.find({"session_id": req.session_id})
        .sort("created_at", -1)
        .limit(SHORT_TERM_N)
    )

    summary_doc = db.summaries.find_one(
        {"user_id": req.user_id, "scope": "user"},
        sort=[("created_at", -1)]
    )
    summary_text = summary_doc["text"] if summary_doc else ""

    messages_for_ai = [
        {"role": "system", "content": "You are a helpful assistant that remembers context."},
        {"role": "user", "content": f"Previous summary: {summary_text}"},
    ]
    for m in reversed(short_msgs):
        messages_for_ai.append({"role": m["role"], "content": m["content"]})
    messages_for_ai.append({"role": "user", "content": req.message})

    try:
        completion = openai_client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=messages_for_ai,
            max_tokens=150,
            temperature=0.7
        )
        reply = completion.choices[0].message.content
    except Exception as e:
        reply = f"Error calling OpenAI API: {e}"

    db.messages.insert_one({
        "user_id": req.user_id,
        "session_id": req.session_id,
        "role": "assistant",
        "content": reply,
        "created_at": datetime.now()
    })
    try:
        episode_prompt = (
            f"Extract 1-3 short key facts from this message for memory:\n\n"
            f"'{req.message}'\n\n"
            "Return them as a bullet list of short phrases."
        )
        episode_resp = openai_client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "You extract key facts."},
                {"role": "user", "content": episode_prompt}
            ],
            max_tokens=60,
            temperature=0.5
        )
        facts_text = episode_resp.choices[0].message.content.strip()
        facts = [f.strip("- ").strip() for f in facts_text.split("\n") if f.strip()]

        for fact in facts:
            db.episodes.insert_one({
                "user_id": req.user_id,
                "session_id": req.session_id,
                "fact": fact,
                "importance": 0.8,  # simplified (0–1 range)
                "embedding": [0.0, 0.0, 0.0],  # placeholder
                "created_at": datetime.now()
            })
        print(f" Inserted {len(facts)} episodic facts for {req.user_id}")
    except Exception as e:
        print(" Episode creation failed:", e)


    total_user_msgs = db.messages.count_documents({"user_id": req.user_id, "role": "user"})
    if total_user_msgs % 3 == 0:
        combined_text = " ".join([m["content"] for m in db.messages.find({"user_id": req.user_id})])
        sum_completion = openai_client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "Summarize the following conversation in a few sentences."},
                {"role": "user", "content": combined_text}
            ],
            max_tokens=100,
            temperature=0.5
        )
        summary_text = sum_completion.choices[0].message.content
        db.summaries.insert_one({
            "user_id": req.user_id,
            "session_id": req.session_id,
            "scope": "user",
            "text": summary_text,
            "created_at": datetime.now()
        })

    return {
        "reply": reply,
        "short_term_messages_used": len(short_msgs),
        "summary_used": summary_text
    }

@app.get("/api/memory/{user_id}")
def memory(user_id: str):
 
    msgs = list(
        db.messages.find({"user_id": user_id})
        .sort("created_at", -1)
        .limit(16)
    )

    session_summary = db.summaries.find_one(
        {"user_id": user_id, "scope": "session"},
        sort=[("created_at", -1)]
    )

    lifetime_summary = db.summaries.find_one(
        {"user_id": user_id, "scope": "user"},
        sort=[("created_at", -1)]
    )

    print(" messages found:", len(msgs))
    print(" session summary:", bool(session_summary))
    print(" lifetime summary:", bool(lifetime_summary))

    return json.loads(json_util.dumps({
        "messages": msgs,
        "latest_lifetime_summary": lifetime_summary
    }))

@app.get("/api/aggregate/{user_id}")
def aggregate(user_id: str):

    pipeline = [
        {"$match": {"user_id": user_id}},
        {"$group": {
            "_id": {
                "$dateToString": {"format": "%Y-%m-%d", "date": "$created_at"}
            },
            "count": {"$sum": 1}
        }},
        {"$sort": {"_id": 1}}
    ]
    daily_counts = list(db.messages.aggregate(pipeline))

    lifetime_summary = db.summaries.find_one(
        {"user_id": user_id, "scope": "user"},  
        sort=[("created_at", -1)]
    )

    session_summary = db.summaries.find_one(
        {"user_id": user_id, "scope": "session"},
        sort=[("created_at", -1)]
    )
    print(daily_counts)
    return json.loads(json_util.dumps({
        "daily_message_counts": daily_counts,
        "recent_summaries": {
            "lifetime_summary": lifetime_summary,
            "latest_session_summary": session_summary
        }
    }))

