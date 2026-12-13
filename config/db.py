from pymongo import MongoClient
from dotenv import load_dotenv
import os

load_dotenv()


uri = os.getenv("MONGO_URI")

if not uri:
    raise ValueError("MongoDB URI is missing!")

client = MongoClient(uri)

try:
    client.admin.command('ping')
    print("MongoDB Connected Successfully 🚀")
except Exception as e:
    print("MongoDB Connection Failed ❌")
    print(e)

db = client["ai_career_assistant"]